"""Claude Code as an agent backend: the headless CLI runs the agent inside ``cwd``."""

import json
import subprocess
import sys
import uuid
from dataclasses import replace
from os import PathLike
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Literal, cast

from orchlet.backends import CommandBackend
from orchlet.contracts import AgentBackend, Emit
from orchlet.errors import BackendError, ConfigurationError
from orchlet.models import AgentReply, AgentRequest
from orchlet.runners import CancellationToken
from pydantic import BaseModel, ConfigDict, StrictBool

from .knowledge import AT_WORK, OF_REVIEW

type PermissionMode = Literal[
    "acceptEdits", "auto", "bypassPermissions", "manual", "dontAsk", "plan"
]

# Bash writes nothing outside the working directories and has no network. It does not stop a
# command from writing inside them: `git log --output=<file>` does, and relies on nothing.
# The CLI also keeps a memory of its own, one for all worktrees of a repository: what one
# agent notes there, the next one starts from.
# Of the rest of the host the sandbox shows the working directory's chain of directories and
# `/tmp`, read-only, where whatever else runs there leaves its files: a probe found the notes
# of a CVE's earlier rounds in it. A working directory under `/tmp` stays whole.
SANDBOX = json.dumps(
    {
        "sandbox": {"enabled": True, "filesystem": {"denyRead": ["/tmp"]}},
        "permissions": {"blockReadsOutsideWorkingDirectories": True},
        "autoMemoryEnabled": False,
    }
)

# Prefix rules cannot see a command's options, so only commands without a writing or
# executing one belong here. `git log`, `git show`, and `git diff` are needed for history
# and rely on the sandbox to stop `--output=<file>`; `git grep` is out because
# `--open-files-in-pager=<cmd>` runs <cmd>.
_GIT = (
    "git blame",
    "git branch -a --contains",
    "git branch -r --contains",
    "git branch --contains",
    "git describe",
    "git diff",
    "git log",
    "git ls-files",
    "git ls-tree",
    "git merge-base",
    "git rev-list",
    "git rev-parse",
    "git show",
    "git tag --contains",
)


class McpServer(BaseModel):
    """An MCP server the CLI starts for the agent: a program it runs, and talks to over the
    program's streams."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    command: str
    args: tuple[str, ...] = ()


class ClaudeSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    model: str | None = None
    tools: tuple[str, ...] = ("Read", "Grep", "Glob", "Bash")
    permission_mode: PermissionMode = "dontAsk"
    allowed_tools: tuple[str, ...] = tuple(f"Bash({git}:*)" for git in _GIT)
    sandbox: StrictBool = True
    transcripts: StrictBool = False
    extra_args: tuple[str, ...] = ()
    mcp: tuple[McpServer, ...] = ()
    # Directories the sandbox lets nothing be written to, whatever else it allows.
    readonly: tuple[Path, ...] = ()


# The CLI's own tools for the web. They are refused unless a rule lets them through.
WEB = ("WebSearch", "WebFetch")


def _named(tools: Sequence[dict[str, Any]]) -> tuple[str, ...]:
    """The tools of the knowledge server, as the CLI names an MCP tool: of the server, then of it."""
    return tuple(f"mcp__knowledge__{tool['name']}" for tool in tools)


def searching(settings: ClaudeSettings) -> ClaudeSettings:
    """The settings of an agent that may also search the web and read what it finds."""
    return settings.model_copy(
        update={
            "tools": (*settings.tools, *(tool for tool in WEB if tool not in settings.tools)),
            "allowed_tools": (
                *settings.allowed_tools,
                *(tool for tool in WEB if tool not in settings.allowed_tools),
            ),
        }
    )


def without_shell(settings: ClaudeSettings) -> ClaudeSettings:
    """The settings of an agent that has no shell: it reads with the file tools and writes
    only where its rules say. The sandbox lets a few commands through without a rule, among
    them a shell redirect, so with a shell an agent could write where its rules do not let
    the file tools write."""
    return settings.model_copy(
        update={
            "tools": tuple(tool for tool in settings.tools if tool != "Bash"),
            "allowed_tools": tuple(
                rule for rule in settings.allowed_tools if not rule.startswith("Bash(")
            ),
        }
    )


def writing(settings: ClaudeSettings, *directories: Path) -> ClaudeSettings:
    """The settings of an agent that also edits files, but only under ``directories``.

    The file tools are not sandboxed, so an unscoped rule lets an agent write anywhere its
    user can. It runs nothing of its own, and its sessions are kept because the next turn
    resumes them.
    """
    within = tuple(
        f"{tool}(//{directory.as_posix().lstrip('/')}/**)"
        for directory in directories
        for tool in ("Write", "Edit")
    )
    return settings.model_copy(
        update={
            "tools": (*settings.tools, "Write", "Edit"),
            "allowed_tools": (*settings.allowed_tools, *within),
            "transcripts": True,
        }
    )


def _sandbox(readonly: tuple[Path, ...]) -> str:
    """The settings of the sandbox, with ``readonly`` denied to every write."""
    settings: dict[str, Any] = json.loads(SANDBOX)
    if readonly:
        settings["sandbox"]["filesystem"]["denyWrite"] = [str(path) for path in readonly]
    return json.dumps(settings)


def unrestricted(settings: ClaudeSettings) -> ClaudeSettings:
    """The settings of an agent whose shell refuses nothing inside the sandbox, as the user
    asked of the agent that writes an exploit: every program is its own. The sandbox stays
    what it is: no network, and of the host nothing read or written outside the working
    directories but what is lent, `/tmp` included in what is not read."""
    return settings.model_copy(update={"allowed_tools": (*settings.allowed_tools, "Bash")})


def lent(settings: ClaudeSettings, directory: Path) -> ClaudeSettings:
    """The settings of an agent that may also read ``directory``, a directory of the host's:
    the sandbox is given it, and nothing is written there."""
    return settings.model_copy(
        update={
            "extra_args": (*settings.extra_args, "--add-dir", str(directory)),
            "readonly": (*settings.readonly, directory),
        }
    )


def _served(settings: ClaudeSettings, store: Path, *whose: str) -> ClaudeSettings:
    """The settings of an agent with lpexpert's MCP server ``knowledge``, started as the
    module's own file, in isolated mode: it starts in the agent's working directory, where the
    agent may have put a module of its own, and it needs nothing of the package. ``whose`` says
    whose server it is: ``--author`` with the file naming the agent, or ``--review``."""
    args = (
        "-I",
        str(Path(__file__).with_name("knowledge.py")),
        "--store",
        str(store),
        *whose,
    )
    server = McpServer(name="knowledge", command=sys.executable, args=args)
    return settings.model_copy(update={"mcp": (*settings.mcp, server)})


def recording(settings: ClaudeSettings, store: Path, author: Path) -> ClaudeSettings:
    """The settings of an agent at work: it reads the project's knowledge as it is, records
    entries of the raw knowledge, and proposes changes to documents, with the tools of the
    server ``knowledge``; ``author`` is the file saying whose entries they are."""
    return _served(settings, store, "--author", str(author)).model_copy(
        update={"allowed_tools": (*settings.allowed_tools, *_named(AT_WORK))}
    )


def curating(settings: ClaudeSettings, store: Path) -> ClaudeSettings:
    """The settings of the review, which alone writes the knowledge, through the same server."""
    return _served(settings, store, "--review").model_copy(
        update={"allowed_tools": (*settings.allowed_tools, *_named(OF_REVIEW))}
    )


# The filter the CLI's stream is poured through, so the attempt's stdout.log carries a turn's
# events as they happen without the CLI's per-token thinking frames.
STREAM_FILTER = Path(__file__).with_name("stream.py")


class ClaudeBackend(AgentBackend):
    """Headless Claude Code CLI; the agent works with its built-in tools inside ``cwd``."""

    supports_resume = True

    def __init__(
        self,
        settings: ClaudeSettings = ClaudeSettings(),
        *,
        executable: str = "claude",
        cwd: str | PathLike[str] | None = None,
    ) -> None:
        self.settings = settings
        self.executable = executable
        self.cwd = cwd
        if settings.sandbox:
            self._require_sandbox()

    def _require_sandbox(self) -> None:
        # The CLI accepts settings it cannot honour, so ask what is effectively enabled.
        probe = subprocess.run(
            [
                self.executable,
                "--setting-sources",
                "user",
                "--settings",
                SANDBOX,
                "sandbox",
                "status",
            ],
            cwd=self.cwd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            check=False,
        )
        try:
            status: Any = json.loads(probe.stdout)
        except ValueError:
            status = None
        effective = cast(dict[str, Any], status) if isinstance(status, dict) else {}
        if (
            probe.returncode == 0
            and effective.get("enabled") is True
            and effective.get("unavailableReason") is None
        ):
            return
        reason = (
            effective.get("unavailableReason")
            or probe.stderr.strip()
            or f"exit code {probe.returncode}"
        )
        raise ConfigurationError(f"Claude sandbox is not effective: {reason}")

    def command(self, session_id: str, *, resume: bool) -> list[str]:
        settings = self.settings
        session = ["--resume", session_id] if resume else ["--session-id", session_id]
        command = [
            self.executable,
            "-p",
            # Extra arguments come first: a positional one would be swallowed by the
            # variadic --tools and --allowedTools lists below.
            *settings.extra_args,
            "--output-format",
            "stream-json",
            # The stream lands in the attempt's stdout.log as it happens, so a turn in
            # flight can be watched; only the closing result line is read back.
            "--verbose",
            "--permission-prompts",
            "none",
            "--permission-mode",
            settings.permission_mode,
            "--setting-sources",
            "user",
            "--strict-mcp-config",
        ]
        if settings.mcp:
            command += [
                "--mcp-config",
                json.dumps(
                    {
                        "mcpServers": {
                            server.name: {
                                "type": "stdio",
                                "command": server.command,
                                "args": list(server.args),
                            }
                            for server in settings.mcp
                        }
                    }
                ),
            ]
        command += [
            "--tools",
            ",".join(settings.tools),
        ]
        if settings.model:
            command += ["--model", settings.model]
        if settings.allowed_tools:
            command += ["--allowedTools", *settings.allowed_tools]
        if settings.sandbox:
            command += ["--settings", _sandbox(settings.readonly)]
        if not settings.transcripts:
            # Each session's transcript is about half a megabyte; keep them only on request.
            command.append("--no-session-persistence")
        return [sys.executable, "-I", str(STREAM_FILTER), *command, *session]

    async def run_turn(
        self, request: AgentRequest, emit: Emit, cancellation: CancellationToken
    ) -> AgentReply:
        session_id = request.session_id or str(uuid.uuid4())
        transport = CommandBackend(
            self.command(session_id, resume=request.session_id is not None), cwd=self.cwd
        )
        try:
            # The session travels in argv, so the transport must not see it as one.
            reply = await transport.run_turn(replace(request, session_id=None), emit, cancellation)
        except BackendError as failure:
            code, stdout, stderr = failure.exit_code, failure.stdout, failure.stderr
        else:
            code, stdout, stderr = reply.exit_code, reply.stdout, reply.stderr
        assert code is not None
        return _decode(stdout, stderr, code, session_id, emit)


def session_of(launch: Path) -> str | None:
    """The session a turn's command started or went on with, for a turn that was killed before
    it could say: orchlet writes the command down before it runs it."""
    written: Any = json.loads(launch.read_text())
    command: list[Any] = written.get("command") or []
    for flag in ("--session-id", "--resume"):
        if flag in command:
            return command[command.index(flag) + 1]
    return None


def _final_result(stdout: str) -> dict[str, Any]:
    """The CLI's closing result event, the last line of its stream, or an empty mapping when
    it printed none."""
    for line in reversed(stdout.splitlines()):
        try:
            event: Any = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict):
            result = cast(dict[str, Any], event)
            if result.get("type") == "result":
                return result
    return {}


def _decode(stdout: str, stderr: str, exit_code: int, session_id: str, emit: Emit) -> AgentReply:
    result = _final_result(stdout)
    for denial in cast(list[dict[str, Any]], result.get("permission_denials") or []):
        emit(
            "permission_denied",
            {"tool_name": denial.get("tool_name"), "tool_input": denial.get("tool_input")},
        )
    raw = result.get("result")
    text: str | None = raw if isinstance(raw, str) else None
    if exit_code or result.get("is_error") or text is None:
        raise BackendError(
            f"claude turn failed (exit {exit_code}): {text or stderr.strip() or 'no result'}",
            stdout=stdout,
            stderr=stderr,
            exit_code=exit_code,
            raw_text=text,
            session_id=session_id,
        )
    return AgentReply(text, stdout, stderr, session_id, exit_code)
