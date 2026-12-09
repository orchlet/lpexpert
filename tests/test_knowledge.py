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
    Verdict,
    answered,
    applied,
    parsed,
    serve,
    who,
)
from lpexpert.store import Store

INDEX = "# The exploit knowledge\n\n1. [First](first.md): what it holds.\n"
SHOWN = "# What runs showed\n\nThe first paragraph.\n\n- An app cannot open `/dev/ashmem`.\n"
MINE = "kernel/d1_r2/what-runs-showed.md"
TIMINGS = "kernel/d1_r2/timings.md"
IMAGE, MACHINE = "phone-userdebug-1", "emulator/lpexpert"
DIFF = f"--- a/{MINE}\n+++ b/{MINE}\n@@ -5 +5 @@\n-- An app cannot open `/dev/ashmem`.\n+- An app can open `/dev/ashmem`.\n"


def a_diff(path: str, *lines: str) -> str:
    return f"--- a/{path}\n+++ b/{path}\n@@ -1,3 +1,3 @@\n" + "\n".join(lines) + "\n"


def hunks(diff: str) -> list[Hunk]:
    """The hunks of ``diff``, as one for a document of the knowledge."""
    return parsed(f"--- a/exploit/x.md\n+++ b/exploit/x.md\n{diff}")[1]


def said(reply: dict[str, object]) -> str:
    return str(cast(list[dict[str, Any]], reply["content"])[0]["text"])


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
        self.here = Path(temporary.name)
        self.root = self.here / "knowledge"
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
        after = self.knowledge.revise(before.hash, DIFF)
        self.assertEqual(after.text, SHOWN.replace("cannot open", "can open"))
        self.assertEqual((self.root / MINE).read_text(), after.text)
        self.assertEqual(
            (self.knowledge.read(MINE).hash, (self.root / MINE).stat().st_mode),
            (after.hash, 0o100644),
        )

    def test_a_revision_of_what_was_revised_first_is_refused_and_changes_nothing(self):
        before = self.knowledge.read(MINE)
        first = self.knowledge.revise(before.hash, DIFF)
        other = a_diff(MINE, " The first paragraph.", "+A line added later.")
        with self.assertRaisesRegex(Refused, "has changed since it was read"):
            self.knowledge.revise(before.hash, other)
        self.assertEqual((self.root / MINE).read_text(), first.text)
        # Read again, and the revision goes onto what was left.
        self.assertIn("A line added later.", self.knowledge.revise(first.hash, other).text)

    def test_new_makes_a_document_in_every_layer_and_is_refused_where_one_is(self):
        for path in (TIMINGS, f"android/{IMAGE}/policy.md", f"device/{MACHINE}/holds.md"):
            made = self.knowledge.revise(
                NEW, a_diff(path, "+# A subject", "+", "+What runs showed.")
            )
            self.assertEqual((made.path, made.text), (path, "# A subject\n\nWhat runs showed.\n"))
            self.assertEqual((self.root / path).read_text(), made.text)
        with self.assertRaisesRegex(Refused, "exists already"):
            self.knowledge.revise(NEW, a_diff(MINE, "+# Other"))
        with self.assertRaisesRegex(Refused, "send `new` as the hash"):
            self.knowledge.revise("0" * 64, a_diff("kernel/d1_r2/nothing.md", "+x"))

    def test_nothing_is_written_where_is_no_document_of_the_knowledge(self):
        for path in (
            "../outside.md",
            "/etc/passwd",
            "kernel/../exploit/x.md",
            "exploit/deeper/x.md",
            "exploit/x/y.md",
            "kernel/x.md",
            "android/x.md",
            "device/x.md",
            "kernel/d1_r2/Upper.md",
            "notes/x.md",
        ):
            with self.subTest(path=path), self.assertRaises(Refused):
                self.knowledge.revise(NEW, a_diff(path, "+x"))
        self.assertFalse((self.here / "outside.md").exists())
        self.knowledge.revise(NEW, a_diff("device/a-machine/inside.md", "+x"))
        self.assertTrue((self.root / "device/a-machine/inside.md").is_file())

    def test_a_document_through_a_link_is_refused(self):
        elsewhere = self.here / "elsewhere"
        elsewhere.mkdir()
        (self.root / "kernel" / "link").symlink_to(elsewhere, target_is_directory=True)
        with self.assertRaisesRegex(Refused, "through a link"):
            self.knowledge.revise(NEW, a_diff("kernel/link/x.md", "+x"))
        self.assertEqual(list(elsewhere.iterdir()), [])

    def test_a_diff_that_would_leave_a_document_empty_is_refused(self):
        before = self.knowledge.read(MINE)
        whole = a_diff(MINE, *("-" + line for line in SHOWN.splitlines()))
        with self.assertRaisesRegex(Refused, "leave the document empty"):
            self.knowledge.revise(before.hash, whole)
        self.assertEqual((self.root / MINE).read_text(), SHOWN)

    def test_a_document_that_names_a_cve_or_a_run_by_its_number_is_refused(self):
        for said_, named in (
            ("Run 7 parked for 98 ms.", "Run 7"),
            ("Shown by run 1 of the app, the first one.", "run 1"),
            ("The lock was held 197 to 424 ms (runs 7 to 27).", "runs 7 to 27"),
            ("The exploit was won in 3 of 4 runs on the emulator.", "3 of 4 runs"),
            ("The lock was held in 2 runs.", "2 runs"),
            ("Round 2 of the work showed it.", "Round 2"),
            ("The fix of CVE-2026-12345 leaves it open.", "CVE-2026-12345"),
        ):
            with self.subTest(said=said_), self.assertRaises(Refused) as caught:
                self.knowledge.revise(NEW, a_diff(TIMINGS, "+# Timings", "+", f"+{said_}"))
            self.assertIn(f'line 3 says "{named}"', str(caught.exception))
            self.assertFalse((self.root / TIMINGS).exists())

    def test_a_measurement_is_not_taken_for_a_number_of_the_work(self):
        made = self.knowledge.revise(
            NEW,
            a_diff(
                TIMINGS,
                "+# Timings",
                "+",
                "+A warning starts a service, which runs 2.1 s.",
                "+One thread runs 50 % of the time.",
            ),
        )
        self.assertIn("runs 2.1 s", made.text)
        with self.assertRaisesRegex(Refused, 'line 4 says "the 3rd run"'):
            self.knowledge.revise(
                made.hash,
                a_diff(
                    TIMINGS,
                    " # Timings",
                    " ",
                    " A warning starts a service, which runs 2.1 s.",
                    "-One thread runs 50 % of the time.",
                    "+One thread runs 50 % of the time, as in the 3rd run of the work.",
                ),
            )

    def test_a_way_made_under_exploit_gets_its_line_in_the_index(self):
        made = self.knowledge.revise(
            NEW,
            a_diff(
                "exploit/parking.md",
                "+# Parking",
                "+",
                "+A thread parks until the lock is let go.",
                "+",
                "+How it is brought to park.",
            ),
        )
        self.assertEqual(
            (self.root / EXPLOIT / "index.md").read_text(),
            INDEX + "2. [Parking](parking.md): A thread parks until the lock is let go.\n",
        )
        # A revision of a way changes no line of the index, nor does one of another layer.
        self.knowledge.revise(
            made.hash, a_diff("exploit/parking.md", " How it is brought to park.", "+And more.")
        )
        self.knowledge.revise(NEW, a_diff(TIMINGS, "+# Timings"))
        self.assertEqual((self.root / EXPLOIT / "index.md").read_text().count("\n"), 4)

    def test_remove_takes_a_document_out_with_its_line_of_the_index(self):
        self.knowledge.revise(NEW, a_diff("exploit/parking.md", "+# Parking", "+", "+A."))
        self.knowledge.remove("exploit/parking.md")
        self.assertEqual((self.root / EXPLOIT / "index.md").read_text(), INDEX)
        self.knowledge.revise(NEW, a_diff(TIMINGS, "+# Timings"))
        self.knowledge.remove(TIMINGS)
        self.assertFalse((self.root / TIMINGS).exists())
        self.assertEqual((self.root / MINE).read_text(), SHOWN)
        with self.assertRaisesRegex(Refused, "there is no document"):
            self.knowledge.remove(TIMINGS)
        with self.assertRaisesRegex(Refused, "not a document of the knowledge"):
            self.knowledge.remove("../outside.md")
        # The index itself stays.
        with self.assertRaisesRegex(Refused, "is the index of the exploit knowledge"):
            self.knowledge.remove("exploit/index.md")
        self.assertEqual((self.root / EXPLOIT / "index.md").read_text(), INDEX)

    def test_a_proposal_changes_nothing_and_keeps_what_it_was_made_from(self):
        before = self.knowledge.read(MINE)
        proposal = self.knowledge.proposal(before.hash, DIFF)
        self.assertEqual(
            (proposal.path, proposal.base, proposal.diff),
            (MINE, before.hash, DIFF),
        )
        self.assertEqual(proposal.text, SHOWN.replace("cannot open", "can open"))
        self.assertEqual((self.root / MINE).read_text(), SHOWN)
        with self.assertRaisesRegex(Refused, "has changed since it was read"):
            self.knowledge.proposal("0" * 64, DIFF)
        with self.assertRaisesRegex(Refused, "starting with `six`"):
            self.knowledge.proposal(before.hash, a_diff(MINE, "-six", "+7"))
        with self.assertRaisesRegex(Refused, "makes no document"):
            self.knowledge.proposal(NEW, a_diff(TIMINGS, "+# Timings"))
        self.assertFalse((self.root / TIMINGS).exists())

    def test_every_document_is_had_with_its_hash(self):
        self.assertEqual(
            self.knowledge.hashes(),
            {
                EXPLOIT.as_posix() + "/index.md": self.knowledge.read("exploit/index.md").hash,
                MINE: self.knowledge.read(MINE).hash,
            },
        )

    def test_what_an_agent_is_told_names_the_directories_of_its_case_and_the_other_releases(self):
        (self.root / "kernel" / "d1_r9").mkdir()
        (self.root / "kernel" / "d1_r9" / "other.md").write_text("# Other\n")
        said_ = self.knowledge.tell("d1_r2", IMAGE, MACHINE)
        self.assertIn("`knowledge/` in your working directory is a copy", said_)
        self.assertIn(
            "- `knowledge/kernel/d1_r2/` holds what running code showed about the GKI kernel"
            " of this release. It holds 1 document.",
            said_,
        )
        self.assertIn(f"`knowledge/android/{IMAGE}/` holds what running code showed", said_)
        self.assertIn("It holds nothing yet: no agent has written about it.", said_)
        self.assertIn(
            f"- `knowledge/device/{MACHINE}/` holds what running code showed about the machine",
            said_,
        )
        self.assertIn(
            "`knowledge/kernel/d1_r9/` holds what was learned on other releases of this branch",
            said_,
        )
        # A release of another branch is pointed at nothing.
        self.assertNotIn("other releases", self.knowledge.tell("d9_r1", IMAGE, MACHINE))

    def test_what_an_agent_is_told_names_no_release_that_holds_nothing(self):
        (self.root / "kernel" / "d1_r9").mkdir()
        self.assertNotIn("other releases", self.knowledge.tell("d1_r2", IMAGE, MACHINE))


def racing(root: str, hash: str) -> bool:
    """Revise as one of many processes that start together: whether this one got through."""
    try:
        Knowledge(Path(root)).revise(hash, DIFF)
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
        self.assertEqual(list(self.root.joinpath("kernel", "d1_r2").glob(".*")), [])


# What the case ran on, as lpexpert says it in the file naming every agent of the case.
SEEN = {"tag": "b1_r2", "image": "phone-userdebug-1", "device": "emulator/lpexpert"}
AGENT = {"role": "exploit agent", "cve_id": "CVE-2026-5", "branch": "b1", "round": 1, **SEEN}
EVALUATOR = {"role": "evaluator", "cve_id": "CVE-2026-5", "branch": "b1", "round": 1, **SEEN}
ANOTHER = {"role": "exploit agent", "cve_id": "CVE-2026-6", "branch": "b1", "round": 1, **SEEN}


class WithStore(WithKnowledge):
    def setUp(self):
        super().setUp()
        self.store = Store(self.here / "lpexpert.db")
        self.raw = self.store.raw
        self.author = self.here / "b1.json"
        self.author.write_text(json.dumps(AGENT))

    def call(self, name: str, review: bool = False, **arguments: object) -> dict[str, object]:
        reply = answered(
            "tools/call",
            {"name": name, "arguments": arguments},
            self.knowledge,
            self.raw,
            None if review else self.author,
        )
        assert reply is not None
        return reply


class RawTests(WithStore):
    def test_an_entry_is_had_by_its_case_alone_whichever_role_recorded_it(self):
        first = self.raw.record(
            who(self.author), "What an app reads", "Run 1 read `/proc`.", "android"
        )
        self.author.write_text(json.dumps(EVALUATOR))
        second = self.raw.record(who(self.author), "A way", "The idea in general.", "exploit")
        self.author.write_text(json.dumps(ANOTHER))
        third = self.raw.record(who(self.author), "Another CVE", "Run 1 of it.", "kernel")
        self.assertEqual(
            [entry.id for entry in self.raw.entries("CVE-2026-5", "b1")], [first, second]
        )
        self.assertEqual([entry.id for entry in self.raw.entries("CVE-2026-6", "b1")], [third])
        self.assertEqual(self.raw.entries("CVE-2026-5", "b2"), [])
        entry = self.raw.entry(first)
        self.assertEqual(
            (entry.author.role, entry.author.cve_id, entry.author.branch, entry.author.round),
            ("exploit agent", "CVE-2026-5", "b1", 1),
        )
        # What the case ran on is kept with who recorded it.
        self.assertEqual(
            (entry.author.tag, entry.author.image, entry.author.device),
            ("b1_r2", "phone-userdebug-1", "emulator/lpexpert"),
        )
        self.assertEqual(
            (entry.layer, entry.text, entry.state), ("android", "Run 1 read `/proc`.", "open")
        )
        with self.assertRaisesRegex(Refused, "there is no entry 99"):
            self.raw.entry(99)

    def test_an_amendment_keeps_who_made_it_and_what_it_changed(self):
        id = self.raw.record(
            who(self.author), "What an app reads", "Run 1 read `/proc`.", "android"
        )
        self.author.write_text(json.dumps(EVALUATOR))
        entry = self.raw.amend(id, "Run 1 read `/proc`; run 2 read `/sys`.", who(self.author))
        self.assertEqual(entry.text, "Run 1 read `/proc`; run 2 read `/sys`.")
        self.assertEqual((len(entry.changes), entry.changes[0].author.role), (1, "evaluator"))
        self.assertIn("-Run 1 read `/proc`.", entry.changes[0].diff)
        self.assertIn("+Run 1 read `/proc`; run 2 read `/sys`.", entry.changes[0].diff)
        self.assertEqual(str(entry), str(self.raw.entry(id)))
        self.author.write_text(json.dumps(ANOTHER))
        with self.assertRaisesRegex(Refused, "recorded for another CVE"):
            self.raw.amend(id, "Other.", who(self.author))

    def test_the_open_entries_of_a_case_are_queued_and_taken_oldest_first(self):
        for _ in range(2):
            self.raw.record(who(self.author), "One", "Text.", "kernel")
        self.author.write_text(json.dumps(ANOTHER))
        self.raw.record(who(self.author), "Other", "Text.", "kernel")
        self.assertEqual(self.raw.queue("CVE-2026-5", "b1"), 2)
        # Queued again, nothing more moves.
        self.assertEqual(self.raw.queue("CVE-2026-5", "b1"), 0)
        self.assertEqual([entry.state for entry in self.raw.entries("CVE-2026-6", "b1")], ["open"])
        self.assertEqual(len(self.raw.queued()), 2)

    def test_a_review_takes_the_text_of_what_it_made_something_of_and_keeps_the_rest(self):
        kept = self.raw.record(who(self.author), "Kept", "Run 1 showed it.", "kernel")
        dropped = self.raw.record(who(self.author), "Dropped", "Run 2 showed nothing.", "device")
        proposal = self.knowledge.proposal(self.knowledge.read(MINE).hash, DIFF)
        self.raw.record(who(self.author), "A proposal", proposal.text, None, proposal)
        self.raw.queue("CVE-2026-5", "b1")
        taken = [entry.id for entry in self.raw.queued()]
        review = self.raw.begin("review", taken)
        self.assertIsNone(self.raw.session())
        self.raw.end(
            review,
            "review-1",
            {
                kept: Verdict("written", [MINE], ""),
                dropped: Verdict("dropped", (), "The runs do not show it."),
            },
        )
        written, refused, unmade = (self.raw.entry(id) for id in taken)
        self.assertEqual(
            (written.state, written.outcome, written.documents, written.review, written.text),
            ("reviewed", "written", (MINE,), review, None),
        )
        self.assertEqual((refused.outcome, refused.note), ("dropped", "The runs do not show it."))
        # An entry the review said nothing of keeps its text and waits for the next pass.
        self.assertEqual((unmade.state, unmade.text), ("queued", proposal.text))
        self.assertEqual([entry.id for entry in self.raw.queued()], [unmade.id])
        self.assertEqual(self.raw.session(), "review-1")
        with self.assertRaisesRegex(Refused, "was reviewed already"):
            self.raw.amend(kept, "Again.", who(self.author))

    def test_the_documents_written_are_known_with_the_entries_that_went_into_them(self):
        idea = self.raw.record(who(self.author), "A way", "The idea.", "exploit")
        fact = self.raw.record(who(self.author), "A fact", "A measurement.", "kernel")
        self.raw.queue("CVE-2026-5", "b1")
        first = self.raw.begin("review", [idea, fact])
        self.raw.end(
            first,
            "review-1",
            {
                idea: Verdict("written", ["exploit/parking.md", MINE]),
                fact: Verdict("written", [MINE]),
            },
        )
        look = self.raw.begin("look", ["exploit/parking.md", MINE])
        self.raw.end(look, "review-1", {})
        self.assertEqual(self.raw.last_look(), look)
        self.assertEqual(self.raw.changed(0), ["exploit/parking.md", MINE])
        self.assertEqual([entry.id for _, entry in self.raw.written(0)], [idea, idea, fact])
        self.assertEqual(self.raw.changed(look), [])
        self.assertEqual(self.raw.documents("CVE-2026-5", "b1"), ("exploit/parking.md",))
        self.assertEqual(self.raw.documents("CVE-2026-6", "b1"), ())

    def test_a_pass_that_never_ended_is_no_look_and_its_entries_wait(self):
        entry = self.raw.record(who(self.author), "A fact", "A measurement.", "kernel")
        self.raw.queue("CVE-2026-5", "b1")
        self.raw.begin("look", [MINE])
        self.raw.begin("review", [entry])
        self.assertEqual((self.raw.last_look(), self.raw.session()), (0, None))
        self.assertEqual([found.id for found in self.raw.queued()], [entry])


class ServerTests(WithStore):
    def test_the_server_tells_what_an_agent_at_work_may_do_and_what_the_review_may(self):
        started = answered(
            "initialize", {"protocolVersion": "2026-01-01"}, self.knowledge, self.raw, self.author
        )
        assert started is not None
        self.assertEqual(
            (started["protocolVersion"], started["serverInfo"]),
            ("2026-01-01", {"name": "knowledge", "version": "2"}),
        )
        listed = answered("tools/list", {}, self.knowledge, self.raw, self.author)
        assert listed is not None
        self.assertEqual(
            [tool["name"] for tool in listed["tools"]],
            ["read", "record", "revise", "entries", "entry", "amend"],
        )
        of_review = answered("tools/list", {}, self.knowledge, self.raw, None)
        assert of_review is not None
        self.assertEqual(
            [tool["name"] for tool in of_review["tools"]], ["read", "revise", "remove", "entry"]
        )
        self.assertIsNone(answered("resources/list", {}, self.knowledge, self.raw, self.author))

    def test_an_agent_at_work_reads_records_proposes_and_amends_and_writes_no_document(self):
        read = self.call("read", path=MINE)
        self.assertEqual(read["isError"], False)
        hash = said(read).split("\n")[0].removeprefix("hash: ")
        self.assertIn(SHOWN, said(read))
        recorded = self.call(
            "record", subject="What an app reads", text="Run 1 read `/proc`.", layer="android"
        )
        self.assertEqual((recorded["isError"], said(recorded)), (False, "Entry 1 is recorded."))
        proposed = self.call("revise", hash=hash, diff=DIFF)
        self.assertEqual(proposed["isError"], False)
        self.assertIn(f"Entry 2 records the proposal on `{MINE}`", said(proposed))
        self.assertEqual((self.root / MINE).read_text(), SHOWN)
        self.assertEqual(
            (
                self.raw.entry(2).path,
                self.raw.entry(2).base,
                self.raw.entry(2).diff,
                self.raw.entry(2).layer,
            ),
            (MINE, hash, DIFF, "kernel"),
        )
        # Once the review changed the document, the hash the agent read is stale.
        self.call("revise", hash=hash, diff=DIFF, review=True)
        stale = self.call("revise", hash=hash, diff=DIFF)
        self.assertEqual(stale["isError"], True)
        self.assertIn("has changed since it was read", said(stale))
        now = self.knowledge.read(MINE).hash
        lost = self.call("revise", hash=now, diff=a_diff(MINE, "-six", "+7"))
        self.assertEqual(lost["isError"], True)
        self.assertIn("its lines are not in the document", said(lost))
        made = self.call("revise", hash=NEW, diff=a_diff(TIMINGS, "+# Timings"))
        self.assertEqual(made["isError"], True)
        self.assertIn("makes no document", said(made))
        wrong = self.call("record", subject="S", text="T", layer="notes")
        self.assertEqual(wrong["isError"], True)
        self.assertIn("the layer is one of", said(wrong))
        self.assertEqual(self.raw.entries("CVE-2026-5", "b1")[-1].id, 2)
        listed = self.call("entries")
        self.assertEqual(
            said(listed).splitlines()[0],
            "Entry 1, open: the exploit agent of CVE-2026-5 on b1, round 1, taken for `android`:"
            " What an app reads.",
        )
        self.assertIn("a proposal on `kernel/d1_r2/what-runs-showed.md`", said(listed))
        self.assertIn("the diff:", said(self.call("entry", id=2)))
        amended = self.call("amend", id=1, text="Run 1 and run 2 read `/proc`.")
        self.assertEqual(amended["isError"], False)
        self.assertIn("amended by the exploit agent", said(self.call("entry", id=1)))
        self.author.write_text(json.dumps(ANOTHER))
        # The entry of another CVE is not this agent's to read, nor to amend.
        other = self.call("entry", id=1)
        self.assertEqual(other["isError"], True)
        self.assertIn("recorded for another CVE", said(other))
        self.assertEqual(self.call("amend", id=1, text="Other.")["isError"], True)
        lacking = self.call("revise", hash=hash)
        self.assertIn("the call has no `diff`", said(lacking))

    def test_an_agent_whose_author_is_not_said_in_full_records_nothing(self):
        bare = {key: value for key, value in AGENT.items() if key not in SEEN}
        for unnamed in ("{}", json.dumps(bare), json.dumps({**AGENT, "tag": ""})):
            with self.subTest(author=unnamed):
                self.author.write_text(unnamed)
                refused = self.call("record", subject="S", text="T", layer="kernel")
                self.assertEqual(refused["isError"], True)
                self.assertIn("has not said whose entry is recorded here", said(refused))
        self.assertEqual(self.raw.entries("CVE-2026-5", "b1"), [])

    def test_the_review_writes_the_knowledge_through_its_tools(self):
        read = self.call("read", path=MINE, review=True)
        hash = said(read).split("\n")[0].removeprefix("hash: ")
        revised = self.call("revise", hash=hash, diff=DIFF, review=True)
        self.assertEqual(
            (revised["isError"], (self.root / MINE).read_text()),
            (False, SHOWN.replace("cannot open", "can open")),
        )
        made = self.call(
            "revise",
            hash=NEW,
            diff=a_diff("exploit/parking.md", "+# Parking", "+", "+A."),
            review=True,
        )
        self.assertEqual(made["isError"], False)
        self.assertIn("2. [Parking](parking.md)", (self.root / EXPLOIT / "index.md").read_text())
        refused = self.call("revise", hash=NEW, diff=a_diff(TIMINGS, "+Run 7 parked."), review=True)
        self.assertEqual((refused["isError"], (self.root / TIMINGS).exists()), (True, False))
        removed = self.call("remove", path="exploit/parking.md", review=True)
        self.assertEqual(
            (removed["isError"], (self.root / EXPLOIT / "index.md").read_text()), (False, INDEX)
        )
        entry = self.raw.record(who(self.author), "A fact", "A measurement.", "kernel")
        shown = self.call("entry", id=entry, review=True)
        self.assertEqual(shown["isError"], False)
        # The review is told where what the entry saw belongs.
        self.assertIn(
            "seen on: the kernel of release `b1_r2`, the image `phone-userdebug-1`, the machine"
            " `emulator/lpexpert`; its places: `kernel/b1_r2/`, `android/phone-userdebug-1/` and"
            " `device/emulator/lpexpert/`",
            said(shown),
        )
        self.assertEqual(
            self.call("record", subject="S", text="T", layer="kernel", review=True)["isError"], True
        )
        self.assertEqual(self.call("amend", id=entry, text="T", review=True)["isError"], True)

    def test_on_two_streams_the_server_speaks_json_rpc_and_leaves_notifications_alone(self):
        requests: list[dict[str, Any]] = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "no/such/method"},
        ]
        out = io.StringIO()
        incoming = io.StringIO("".join(json.dumps(request) + "\n" for request in requests))
        serve(incoming, out, self.knowledge, self.raw, self.author)
        replies = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual([reply["id"] for reply in replies], [1, 2, 3])
        self.assertEqual(replies[2]["error"]["code"], -32601)


if __name__ == "__main__":
    unittest.main()
