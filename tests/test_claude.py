import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
import uuid
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from orchlet.errors import BackendError, ConfigurationError
from orchlet.models import AgentRequest
from orchlet.runners import CancellationToken

from lpexpert import claude
from lpexpert.store import Store
from lpexpert.claude import (
    SANDBOX,
    STREAM_FILTER,
    ClaudeBackend,
    ClaudeSettings,
    curating,
    lent,
    recording,
    searching,
    unrestricted,
    without_shell,
    writing,
)

HEALTHY = json.dumps({"enabled": True, "unavailableReason": None})


def no_events(kind: str, data: Mapping[str, Any]) -> None:
    pass


def fake_claude(directory: Path) -> str:
    """A stand-in for the CLI that logs every call and answers from canned files."""
    executable = directory / "claude"
    executable.write_text(
        f"#!{sys.executable}\n"
        "import json, sys\n"
        "from pathlib import Path\n"
        f"root = Path({str(directory)!r})\n"
        "with (root / 'calls.jsonl').open('a') as log:\n"
        "    log.write(json.dumps([sys.argv, sys.stdin.read()]) + '\\n')\n"
        "name = 'status.json' if 'status' in sys.argv else 'result.json'\n"
        "answer = json.loads((root / name).read_text())\n"
        "sys.stdout.write(answer['stdout'])\n"
        "sys.exit(answer['exit'])\n"
    )
    executable.chmod(0o755)
    return str(executable)


def option(argv: list[str], flag: str) -> str:
    assert flag in argv, argv
    return argv[argv.index(flag) + 1]


class ClaudeBackendTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.executable = fake_claude(self.root)
        self.answer("status.json", HEALTHY)

    def answer(self, name: str, stdout: str, exit_code: int = 0) -> None:
        canned = {"stdout": stdout, "exit": exit_code}
        (self.root / name).write_text(json.dumps(canned))

    def calls(self) -> list[tuple[list[str], str]]:
        log = self.root / "calls.jsonl"
        calls = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
        return [(argv, stdin) for argv, stdin in calls]

    async def test_prompt_is_piped_in_and_the_final_text_is_returned(self):
        self.answer(
            "result.json",
            json.dumps({"type": "result", "result": '{"answer": 42}', "permission_denials": []}),
        )
        reply = await ClaudeBackend(executable=self.executable).run_turn(
            AgentRequest("Rate it", "task", 1), no_events, CancellationToken()
        )
        argv, prompt = self.calls()[-1]
        self.assertEqual(prompt, "Rate it")
        self.assertEqual(argv[:2], [self.executable, "-p"])
        self.assertEqual(option(argv, "--output-format"), "stream-json")
        self.assertIn("--verbose", argv)
        self.assertEqual(option(argv, "--permission-prompts"), "none")
        self.assertEqual(option(argv, "--permission-mode"), "dontAsk")
        self.assertEqual(option(argv, "--tools"), "Read,Grep,Glob,Bash")
        self.assertIn("Bash(git log:*)", argv)
        self.assertIn("--no-session-persistence", argv)
        assert reply.session_id is not None
        self.assertEqual(option(argv, "--session-id"), reply.session_id)
        self.assertEqual(uuid.UUID(reply.session_id).version, 4)
        self.assertEqual((reply.text, reply.exit_code), ('{"answer": 42}', 0))

    async def test_the_closing_line_of_a_stream_is_the_answer(self):
        self.answer(
            "result.json",
            "\n".join(
                [
                    json.dumps({"type": "system", "subtype": "init", "session_id": "s"}),
                    json.dumps({"type": "assistant", "message": {"content": []}}),
                    json.dumps({"type": "result", "subtype": "success", "result": "done"}),
                ]
            ),
        )
        reply = await ClaudeBackend(executable=self.executable).run_turn(
            AgentRequest("Go", "task", 1), no_events, CancellationToken()
        )
        self.assertEqual((reply.text, reply.exit_code), ("done", 0))

    def test_the_stream_filter_drops_the_per_token_frames(self):
        init = json.dumps({"type": "system", "subtype": "init", "session_id": "s"})
        tokens = json.dumps({"type": "system", "subtype": "thinking_tokens", "estimated_tokens": 1})
        assistant = json.dumps({"type": "assistant", "message": {"content": []}})
        closing = json.dumps({"type": "result", "subtype": "success", "result": "done"})
        self.answer(
            "result.json", "\n".join([init, tokens, assistant, "not an event", closing]) + "\n"
        )
        done = subprocess.run(
            [sys.executable, "-I", str(STREAM_FILTER), self.executable],
            input="",
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertEqual(done.stdout, "\n".join([init, assistant, "not an event", closing]) + "\n")

    async def test_an_existing_session_is_resumed(self):
        self.answer("result.json", json.dumps({"type": "result", "result": "ok"}))
        reply = await ClaudeBackend(executable=self.executable).run_turn(
            AgentRequest("And now?", "task", 2, "earlier-session"),
            no_events,
            CancellationToken(),
        )
        argv = self.calls()[-1][0]
        self.assertEqual(option(argv, "--resume"), "earlier-session")
        self.assertNotIn("--session-id", argv)
        self.assertEqual((reply.text, reply.session_id), ("ok", "earlier-session"))

    def test_settings_shape_the_command(self):
        settings = ClaudeSettings(
            model="opus",
            tools=("Read",),
            permission_mode="plan",
            allowed_tools=("Bash(git log:*)", "WebFetch(domain:lore.kernel.org)"),
            transcripts=True,
            extra_args=("--bare", "--add-dir", "/data"),
        )
        command = ClaudeBackend(settings, executable=self.executable).command(
            "session", resume=False
        )
        self.assertNotIn("--no-session-persistence", command)
        self.assertEqual(command[5:9], ["--bare", "--add-dir", "/data", "--output-format"])
        self.assertEqual(option(command, "--permission-mode"), "plan")
        self.assertEqual(option(command, "--tools"), "Read")
        self.assertEqual(option(command, "--model"), "opus")
        allowed = command[command.index("--allowedTools") + 1 :]
        self.assertEqual(allowed[:2], ["Bash(git log:*)", "WebFetch(domain:lore.kernel.org)"])
        self.assertEqual(option(command, "--settings"), SANDBOX)
        self.assertEqual(command[-2:], ["--session-id", "session"])

    def test_the_agent_that_writes_may_write_only_in_the_directories_it_is_given(self):
        directory = self.root / "ack" / "b1"
        settings = writing(ClaudeSettings(), directory / "exploit", directory / "notes")
        command = ClaudeBackend(settings, executable=self.executable).command("s", resume=False)
        self.assertEqual(option(command, "--tools"), "Read,Grep,Glob,Bash,Write,Edit")
        allowed = command[command.index("--allowedTools") + 1 :]
        for given in (directory / "exploit", directory / "notes"):
            within = f"//{given.as_posix().lstrip('/')}/**"
            self.assertIn(f"Write({within})", allowed)
            self.assertIn(f"Edit({within})", allowed)
        self.assertNotIn("Write", allowed)
        self.assertNotIn("Edit", allowed)
        self.assertNotIn("--no-session-persistence", command)
        self.assertFalse(ClaudeSettings().transcripts)

    def test_an_agent_that_may_search_the_web_gets_the_tools_and_the_rule_that_lets_them(self):
        settings = searching(searching(ClaudeSettings()))
        command = ClaudeBackend(settings, executable=self.executable).command("s", resume=False)
        self.assertEqual(option(command, "--tools"), "Read,Grep,Glob,Bash,WebSearch,WebFetch")
        allowed = command[command.index("--allowedTools") + 1 :]
        # Without a rule the CLI refuses a search in the mode that never asks.
        self.assertEqual(allowed.count("WebSearch"), 1)
        self.assertEqual(allowed.count("WebFetch"), 1)
        self.assertIn("Bash(git log:*)", allowed)

    def test_an_agent_without_a_shell_has_no_tool_and_no_rule_for_one(self):
        settings = without_shell(writing(ClaudeSettings(), self.root / "notes"))
        command = ClaudeBackend(settings, executable=self.executable).command("s", resume=False)
        self.assertEqual(option(command, "--tools"), "Read,Grep,Glob,Write,Edit")
        allowed = command[command.index("--allowedTools") + 1 :]
        self.assertFalse(any(rule.startswith("Bash(") for rule in allowed), allowed)
        self.assertTrue(any(rule.startswith("Edit(") for rule in allowed), allowed)

    def test_an_agent_at_work_and_the_review_get_lpexpert_s_server_and_their_tools(self):
        store, author = Path("/data/lpexpert.db"), Path("/data/review/b1.json")
        settings = recording(ClaudeSettings(), store, author)
        command = ClaudeBackend(settings, executable=self.executable).command("s", resume=False)
        servers = json.loads(option(command, "--mcp-config"))["mcpServers"]
        served = [str(Path(claude.__file__).with_name("knowledge.py")), "--store", str(store)]
        self.assertEqual(
            servers,
            {
                "knowledge": {
                    "type": "stdio",
                    "command": sys.executable,
                    "args": ["-I", *served, "--author", str(author)],
                }
            },
        )
        allowed = command[command.index("--allowedTools") + 1 :]
        self.assertEqual(
            [rule for rule in allowed if rule.startswith("mcp__knowledge__")],
            [
                "mcp__knowledge__read",
                "mcp__knowledge__record",
                "mcp__knowledge__revise",
                "mcp__knowledge__entries",
                "mcp__knowledge__entry",
                "mcp__knowledge__amend",
            ],
        )
        # The review writes the knowledge, and reads what was recorded.
        review = ClaudeBackend(
            curating(ClaudeSettings(), store), executable=self.executable
        ).command("s", resume=False)
        self.assertEqual(
            json.loads(option(review, "--mcp-config"))["mcpServers"]["knowledge"]["args"],
            ["-I", *served, "--review"],
        )
        self.assertEqual(
            [
                rule
                for rule in review[review.index("--allowedTools") + 1 :]
                if rule.startswith("mcp__knowledge__")
            ],
            [
                "mcp__knowledge__read",
                "mcp__knowledge__revise",
                "mcp__knowledge__remove",
                "mcp__knowledge__entry",
            ],
        )
        plain = ClaudeBackend(ClaudeSettings(), executable=self.executable)
        self.assertNotIn("--mcp-config", plain.command("s", resume=False))

    def test_the_server_of_the_command_answers_over_its_streams(self):
        """The command is what the CLI runs; the server is asked as the CLI asks it, from the
        directory the agent works in."""
        store = Store(self.root / "lpexpert.db")
        author = self.root / "b1.json"
        author.write_text(
            json.dumps(
                {
                    "role": "evaluator",
                    "cve_id": "CVE-2026-5",
                    "branch": "b1",
                    "round": 1,
                    "tag": "b1_r2",
                    "image": "phone-userdebug-1",
                    "device": "emulator/lpexpert",
                }
            )
        )
        settings = recording(ClaudeSettings(), store.path, author)
        backend = ClaudeBackend(settings, executable=self.executable)
        server = json.loads(option(backend.command("s", resume=False), "--mcp-config"))[
            "mcpServers"
        ]["knowledge"]
        requests = [
            {
                "jsonrpc": "2.0",
                "id": 0,
                "method": "initialize",
                "params": {"protocolVersion": "2025-06-18"},
            },
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": "read", "arguments": {"path": "exploit/index.md"}},
            },
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "record",
                    "arguments": {
                        "subject": "What an app reads",
                        "text": "Run 1 read `/proc/self/status`.",
                        "layer": "android",
                    },
                },
            },
            {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "entries"}},
        ]
        run = subprocess.run(
            [server["command"], *server["args"]],
            input="".join(json.dumps(request) + "\n" for request in requests),
            text=True,
            capture_output=True,
            cwd=self.root,
            timeout=120,
            check=False,
        )
        replies = [json.loads(line) for line in run.stdout.splitlines()]
        self.assertEqual([reply["id"] for reply in replies], [0, 1, 2, 3, 4])
        self.assertEqual(
            [tool["name"] for tool in replies[1]["result"]["tools"]],
            ["read", "record", "revise", "entries", "entry", "amend"],
        )
        read = replies[2]["result"]["content"][0]["text"]
        self.assertTrue(read.startswith("hash: "), read[:80])
        self.assertIn("# The exploit knowledge", read)
        self.assertEqual(replies[3]["result"]["content"][0]["text"], "Entry 1 is recorded.")
        self.assertIn(
            "Entry 1, open: the evaluator of CVE-2026-5 on b1, round 1",
            replies[4]["result"]["content"][0]["text"],
        )
        self.assertEqual(
            [entry.author.role for entry in store.raw.entries("CVE-2026-5", "b1")], ["evaluator"]
        )

    def test_an_agent_whose_shell_is_free_gets_the_bare_rule_and_keeps_the_sandbox(self):
        settings = lent(unrestricted(ClaudeSettings()), Path("/host/toolchain"))
        command = ClaudeBackend(settings, executable=self.executable).command("s", resume=False)
        self.assertIn("Bash", command[command.index("--allowedTools") + 1 :])
        self.assertEqual(command[command.index("--add-dir") + 1], "/host/toolchain")
        self.assertEqual(
            json.loads(option(command, "--settings"))["sandbox"],
            {
                "enabled": True,
                "filesystem": {"denyRead": ["/tmp"], "denyWrite": ["/host/toolchain"]},
            },
        )
        # With nothing lent, the sandbox is the one every agent has, and no shell is free.
        plain = ClaudeBackend(ClaudeSettings(), executable=self.executable)
        allowed = plain.command("s", resume=False)[
            plain.command("s", resume=False).index("--allowedTools") + 1 :
        ]
        self.assertNotIn("Bash", allowed)
        self.assertEqual(option(plain.command("s", resume=False), "--settings"), SANDBOX)

    def test_the_sandbox_is_confirmed_before_any_turn(self):
        ClaudeBackend(executable=self.executable)
        self.assertEqual(
            self.calls(),
            [
                (
                    [
                        self.executable,
                        "--setting-sources",
                        "user",
                        "--settings",
                        SANDBOX,
                        "sandbox",
                        "status",
                    ],
                    "",
                )
            ],
        )

    def test_the_sandbox_check_never_waits_for_the_callers_stdin(self):
        # A caller may hand over an open pipe; reading it to the end would never return.
        reader, writer = os.pipe()
        saved = os.dup(0)
        os.dup2(reader, 0)
        built: list[ClaudeBackend] = []
        thread = threading.Thread(
            target=lambda: built.append(ClaudeBackend(executable=self.executable)),
            daemon=True,
        )
        try:
            thread.start()
            thread.join(5)
        finally:
            os.dup2(saved, 0)
            for descriptor in (saved, reader, writer):
                os.close(descriptor)
        self.assertFalse(thread.is_alive(), "the sandbox check is stuck on stdin")
        self.assertEqual(len(built), 1)

    def test_an_ineffective_sandbox_stops_the_backend_with_the_cli_reason(self):
        status = {"enabled": False, "unavailableReason": "socat not installed"}
        self.answer("status.json", json.dumps(status))
        with self.assertRaisesRegex(ConfigurationError, "socat not installed"):
            ClaudeBackend(executable=self.executable)

    def test_anything_but_an_enabled_sandbox_stops_the_backend(self):
        for answer in (json.dumps({"enabled": False}), "not json", ""):
            with self.subTest(answer=answer):
                self.answer("status.json", answer)
                with self.assertRaisesRegex(ConfigurationError, "not effective"):
                    ClaudeBackend(executable=self.executable)

    def test_without_the_sandbox_nothing_is_checked_or_passed(self):
        backend = ClaudeBackend(ClaudeSettings(sandbox=False), executable=self.executable)
        self.assertEqual(self.calls(), [])
        self.assertNotIn("--settings", backend.command("session", resume=False))

    async def test_a_failed_turn_keeps_the_cli_diagnostics(self):
        denial = {"tool_name": "Bash", "tool_input": {"command": "make"}}
        self.answer(
            "result.json",
            json.dumps(
                {
                    "type": "result",
                    "subtype": "success",
                    "is_error": True,
                    "result": "API Error: Connection refused",
                    "permission_denials": [denial],
                }
            ),
            exit_code=1,
        )
        events: list[tuple[str, Mapping[str, Any]]] = []

        def emit(kind: str, data: Mapping[str, Any]) -> None:
            events.append((kind, data))

        with self.assertRaises(BackendError) as caught:
            await ClaudeBackend(executable=self.executable).run_turn(
                AgentRequest("Go", "task", 1, "session-a"), emit, CancellationToken()
            )
        failure = caught.exception
        self.assertIn("API Error: Connection refused", str(failure))
        self.assertEqual(
            (failure.exit_code, failure.raw_text, failure.session_id),
            (1, "API Error: Connection refused", "session-a"),
        )
        self.assertIn('"is_error": true', failure.stdout)
        self.assertEqual(events, [("permission_denied", denial)])

    async def test_output_without_a_result_is_a_failed_turn(self):
        self.answer("result.json", "Not JSON\n")
        with self.assertRaises(BackendError) as caught:
            await ClaudeBackend(executable=self.executable).run_turn(
                AgentRequest("Go", "task", 1), no_events, CancellationToken()
            )
        failure = caught.exception
        self.assertEqual((failure.exit_code, failure.stdout), (0, "Not JSON\n"))
        self.assertIn("no result", str(failure))
