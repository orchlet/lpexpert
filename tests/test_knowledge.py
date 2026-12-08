import io
import json
import multiprocessing
import tempfile
import unittest
from pathlib import Path
from typing import Any, cast

from lpexpert.knowledge import (
    EXPLOIT,
    NEW,
    Hunk,
    Refused,
    Knowledge,
    answered,
    applied,
    parsed,
    serve,
)

INDEX = "# The exploit knowledge\n\n1. [First](first.md): what it holds.\n"
SHOWN = "# What runs showed\n\nThe first paragraph.\n\n- An app cannot open `/dev/ashmem`.\n"
MINE = "devices/d1_r2/what-runs-showed.md"
MAY = ("devices/d1_r2",)
DIFF = f"--- a/{MINE}\n+++ b/{MINE}\n@@ -5 +5 @@\n-- An app cannot open `/dev/ashmem`.\n+- An app can open `/dev/ashmem`.\n"


def a_diff(path: str, *lines: str) -> str:
    return f"--- a/{path}\n+++ b/{path}\n@@ -1,3 +1,3 @@\n" + "\n".join(lines) + "\n"


def hunks(diff: str) -> list[Hunk]:
    """The hunks of ``diff``, as one for a document of the knowledge."""
    return parsed(f"--- a/exploit/x.md\n+++ b/exploit/x.md\n{diff}")[1]


class DiffTests(unittest.TestCase):
    """A diff is applied by its lines, wherever in the document they lie."""

    TEXT = "one\ntwo\nthree\nfour\nfive\n"

    def test_a_hunk_is_found_by_its_lines_and_not_by_the_numbers_of_its_header(self):
        diff = "@@ -900,3 +1,3 @@\n two\n-three\n+THREE\n four\n"
        self.assertEqual(applied(self.TEXT, hunks(diff)), "one\ntwo\nTHREE\nfour\nfive\n")

    def test_hunks_are_applied_in_their_order_each_after_the_one_before(self):
        diff = "@@ -1 +1 @@\n-one\n+ONE\n@@ -5 +5 @@\n-five\n+FIVE\n"
        self.assertEqual(applied(self.TEXT, hunks(diff)), "ONE\ntwo\nthree\nfour\nFIVE\n")

    def test_the_diff_names_the_document_it_is_for(self):
        head = (
            "diff --git a/exploit/x.md b/exploit/x.md\nindex 1..2\n"
            "--- a/exploit/x.md\n+++ b/exploit/x.md\n"
        )
        self.assertEqual(parsed(head + "@@ -1 +1 @@\n-a\n+b\n")[0], "exploit/x.md")
        with self.assertRaisesRegex(Refused, "names no document"):
            parsed("@@ -1 +1 @@\n-a\n+b\n")
        with self.assertRaisesRegex(Refused, "names two documents"):
            parsed("--- a/exploit/x.md\n+++ b/exploit/y.md\n@@ -1 +1 @@\n")
        with self.assertRaisesRegex(Refused, "belongs to no hunk"):
            parsed("--- a/exploit/x.md\n+++ b/exploit/x.md\nI changed this.\n@@ -1 +1 @@")

    def test_lines_that_are_there_more_than_once_need_the_diff_to_say_where(self):
        text = "a\nb\na\nb\na\n"
        with self.assertRaisesRegex(Refused, "3 times"):
            applied(text, hunks("@@ the letter a @@\n-a\n+A\n"))
        self.assertEqual(applied(text, hunks("@@ -3 +3 @@\n-a\n+A\n")), "a\nb\nA\nb\na\n")

    def test_lines_that_are_not_there_are_refused(self):
        with self.assertRaisesRegex(Refused, "starting with `six`"):
            applied(self.TEXT, hunks("@@ -1 +1 @@\n-six\n+7\n"))
        with self.assertRaisesRegex(Refused, "only adds lines"):
            applied(self.TEXT, hunks("@@ -1 +1 @@\n+zero\n"))
        made = hunks("@@ -0,0 +1,2 @@\n+# New\n+Text.\n")
        self.assertEqual(applied("", made), "# New\nText.\n")

    def test_an_empty_line_of_a_diff_is_an_empty_line_kept_and_a_trailing_one_is_nothing(self):
        kept = hunks("@@ -1,3 +1,4 @@\n one\n \n+added\n two\n\n\n")
        self.assertEqual(applied("one\n\ntwo\n", kept), "one\n\nadded\ntwo\n")


class WithKnowledge(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name) / "knowledge"
        (self.root / EXPLOIT).mkdir(parents=True)
        (self.root / EXPLOIT / "index.md").write_text(INDEX)
        (self.root / MINE).parent.mkdir(parents=True)
        (self.root / MINE).write_text(SHOWN)
        self.knowledge = Knowledge(self.root)


class KnowledgeTests(WithKnowledge):
    def test_a_document_is_read_as_it_is_with_the_hash_of_its_content(self):
        read = self.knowledge.read(MINE)
        self.assertEqual((read.path, read.text), (MINE, SHOWN))
        self.assertEqual(len(read.hash), 64)
        with self.assertRaisesRegex(Refused, "there is no document `exploit/none.md`"):
            self.knowledge.read("exploit/none.md")

    def test_a_revision_with_the_hash_of_the_document_is_applied_and_gives_the_new_hash(self):
        before = self.knowledge.read(MINE)
        after = self.knowledge.revise(before.hash, DIFF, *MAY)
        self.assertEqual(after.text, SHOWN.replace("cannot open", "can open"))
        self.assertEqual((self.root / MINE).read_text(), after.text)
        self.assertEqual(
            (self.knowledge.read(MINE).hash, (self.root / MINE).stat().st_mode),
            (after.hash, 0o100644),
        )

    def test_a_revision_of_what_another_revised_first_is_refused_and_changes_nothing(self):
        before = self.knowledge.read(MINE)
        first = self.knowledge.revise(before.hash, DIFF, *MAY)
        other = a_diff(MINE, " The first paragraph.", "+A line another agent adds.")
        with self.assertRaisesRegex(Refused, "has changed since it was read"):
            self.knowledge.revise(before.hash, other, *MAY)
        self.assertEqual((self.root / MINE).read_text(), first.text)
        # Read again, and the revision goes onto what the other left.
        self.assertIn(
            "+A line another agent adds.".replace("+A", "A"),
            self.knowledge.revise(first.hash, other, *MAY).text,
        )

    def test_new_makes_a_document_and_is_refused_where_one_is(self):
        made = self.knowledge.revise(
            NEW,
            a_diff("devices/d1_r2/timings.md", "+# Timings", "+", "+A run costs seconds."),
            *MAY,
        )
        self.assertEqual(made.text, "# Timings\n\nA run costs seconds.\n")
        self.assertEqual((self.root / made.path).read_text(), made.text)
        with self.assertRaisesRegex(Refused, "exists already"):
            self.knowledge.revise(NEW, a_diff(MINE, "+# Other"), *MAY)
        with self.assertRaisesRegex(Refused, "send `new` as the hash"):
            self.knowledge.revise("0" * 64, a_diff("devices/d1_r2/nothing.md", "+x"), *MAY)

    def test_nothing_is_written_outside_what_the_agent_may_write(self):
        for path in (
            "exploit/first.md",
            "devices/d9_r1/other.md",
            "../outside.md",
            "/etc/passwd",
            "devices/../exploit/x.md",
            "exploit/deeper/x.md",
            "devices/d1_r2/Upper.md",
        ):
            with self.subTest(path=path), self.assertRaises(Refused):
                self.knowledge.revise(NEW, a_diff(path, "+x"), *MAY)
        self.assertFalse((self.root.parent / "outside.md").exists())
        self.knowledge.revise(NEW, a_diff("devices/d1_r2/inside.md", "+x"), *MAY)
        self.assertTrue((self.root / "devices/d1_r2/inside.md").is_file())

    def test_a_document_through_a_link_is_refused(self):
        elsewhere = self.root.parent / "elsewhere"
        elsewhere.mkdir()
        (self.root / "devices" / "link").symlink_to(elsewhere, target_is_directory=True)
        with self.assertRaisesRegex(Refused, "through a link"):
            self.knowledge.revise(NEW, a_diff("devices/link/x.md", "+x"), "devices/link")
        self.assertEqual(list(elsewhere.iterdir()), [])

    def test_a_diff_that_would_leave_a_document_empty_is_refused(self):
        before = self.knowledge.read(MINE)
        whole = a_diff(MINE, *("-" + line for line in SHOWN.splitlines()))
        with self.assertRaisesRegex(Refused, "leave the document empty"):
            self.knowledge.revise(before.hash, whole, *MAY)
        self.assertEqual((self.root / MINE).read_text(), SHOWN)

    def test_a_document_that_names_a_cve_or_a_run_by_its_number_is_refused(self):
        path = "devices/d1_r2/timings.md"
        for said, named in (
            ("Run 7 parked for 98 ms.", "Run 7"),
            ("Shown by run 1 of the app, the first one.", "run 1"),
            ("The lock was held 197 to 424 ms (runs 7 to 27).", "runs 7 to 27"),
            ("The exploit was won in 3 of 4 runs on the emulator.", "3 of 4 runs"),
            ("The lock was held in 2 runs.", "2 runs"),
            ("Round 2 of the work showed it.", "Round 2"),
            ("The fix of CVE-2026-12345 leaves it open.", "CVE-2026-12345"),
        ):
            with self.subTest(said=said), self.assertRaises(Refused) as caught:
                self.knowledge.revise(NEW, a_diff(path, "+# Timings", "+", f"+{said}"), *MAY)
            self.assertIn(f'line 3 says "{named}"', str(caught.exception))
            self.assertIn("names no CVE and no run or round by its number", str(caught.exception))
            self.assertFalse((self.root / path).exists())

    def test_a_measurement_is_not_taken_for_a_number_of_the_work(self):
        path = "devices/d1_r2/timings.md"
        made = self.knowledge.revise(
            NEW,
            a_diff(
                path,
                "+# Timings",
                "+",
                "+A warning starts a service, which runs 2.1 s.",
                "+One thread runs 50 % of the time.",
            ),
            *MAY,
        )
        self.assertIn("runs 2.1 s", made.text)
        self.assertIn("runs 50 %", made.text)
        with self.assertRaisesRegex(Refused, 'line 4 says "the 3rd run"'):
            self.knowledge.revise(
                made.hash,
                a_diff(
                    path,
                    " # Timings",
                    " ",
                    " A warning starts a service, which runs 2.1 s.",
                    "-One thread runs 50 % of the time.",
                    "+One thread runs 50 % of the time, as in the 3rd run of the work.",
                ),
                *MAY,
            )

    def test_what_is_true_whatever_ran_stays_admissible(self):
        made = self.knowledge.revise(
            NEW,
            a_diff(
                "devices/d1_r2/timings.md",
                "+# Timings",
                "+",
                "+A thread that execs parks for 100 to 420 ms while three passes of mprotect",
                "+hold the write lock. A run costs seconds, and a round of the race is won in",
                "+one attempt in two. Every run starts from the same snapshot.",
            ),
            *MAY,
        )
        self.assertIn("parks for 100 to 420 ms", made.text)
        idea = self.root.parent / "parking.md"
        idea.write_text(
            "# Parking\n\nA thread parks until the lock is let go.\n\nRun 12 got there.\n"
        )
        with self.assertRaisesRegex(Refused, 'line 5 says "Run 12"'):
            self.knowledge.publish(idea)
        self.assertEqual((self.root / EXPLOIT / "index.md").read_text(), INDEX)

    def test_what_an_agent_is_told_of_the_knowledge_names_this_device_and_the_others(self):
        said = self.knowledge.tell("d1_r2")
        self.assertIn("`knowledge/devices/d1_r2/` holds what running code showed", said)
        self.assertNotIn("also holds", said)
        fresh = self.knowledge.tell("d9_r9")
        self.assertIn("`knowledge/devices/d9_r9/` holds nothing yet", fresh)
        self.assertIn("what was learned on `d1_r2`", fresh)
        self.assertEqual(self.knowledge.device("d9_r9"), "devices/d9_r9")


def racing(root: str, hash: str) -> bool:
    """Revise as one of many processes that start together: whether this one got through."""
    try:
        Knowledge(Path(root)).revise(hash, DIFF, *MAY)
    except Refused:
        return False
    return True


class RaceTests(WithKnowledge):
    def test_of_many_processes_revising_one_document_at_once_exactly_one_is_applied(self):
        hash = self.knowledge.read(MINE).hash
        context = multiprocessing.get_context("fork")
        with context.Pool(12) as pool:
            results = pool.starmap(racing, [(str(self.root), hash)] * 24)
        self.assertEqual(sum(results), 1)
        self.assertEqual((self.root / MINE).read_text(), SHOWN.replace("cannot open", "can open"))
        self.assertEqual(list(self.root.joinpath("devices", "d1_r2").glob(".*")), [])


class ServerTests(WithKnowledge):
    def call(self, name: str, **arguments: str) -> dict[str, object]:
        reply = answered("tools/call", {"name": name, "arguments": arguments}, self.knowledge, *MAY)
        assert reply is not None
        return reply

    def text(self, reply: dict[str, object]) -> str:
        content = cast(list[dict[str, Any]], reply["content"])
        return str(content[0]["text"])

    def test_the_server_answers_the_handshake_and_lists_its_two_tools(self):
        started = answered("initialize", {"protocolVersion": "2026-01-01"}, self.knowledge, *MAY)
        assert started is not None
        self.assertEqual(
            (started["protocolVersion"], started["serverInfo"]),
            ("2026-01-01", {"name": "knowledge", "version": "1"}),
        )
        listed = answered("tools/list", {}, self.knowledge, *MAY)
        assert listed is not None
        self.assertEqual([tool["name"] for tool in listed["tools"]], ["read", "revise"])
        self.assertIsNone(answered("resources/list", {}, self.knowledge, *MAY))

    def test_a_tool_answers_what_was_refused_for_the_agent_to_act_on(self):
        read = self.call("read", path=MINE)
        self.assertEqual(read["isError"], False)
        hash = self.text(read).split("\n")[0].removeprefix("hash: ")
        self.assertIn(SHOWN, self.text(read))
        revised = self.call("revise", hash=hash, diff=DIFF)
        self.assertEqual(revised["isError"], False)
        stale = self.call("revise", hash=hash, diff=DIFF)
        self.assertEqual(stale["isError"], True)
        self.assertIn("has changed since it was read", self.text(stale))
        refused = self.call("revise", hash=NEW, diff=a_diff("exploit/first.md", "+x"))
        self.assertEqual(refused["isError"], True)
        self.assertIn("not where this agent may write", self.text(refused))
        lacking = self.call("revise", hash=NEW)
        self.assertIn("the call has no `diff`", self.text(lacking))

    def test_on_two_streams_the_server_speaks_json_rpc_and_leaves_notifications_alone(self):
        requests: list[dict[str, Any]] = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "no/such/method"},
        ]
        out = io.StringIO()
        incoming = io.StringIO("".join(json.dumps(request) + "\n" for request in requests))
        serve(incoming, out, self.knowledge, *MAY)
        replies = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual([reply["id"] for reply in replies], [1, 2, 3])
        self.assertEqual(replies[2]["error"]["code"], -32601)


if __name__ == "__main__":
    unittest.main()
