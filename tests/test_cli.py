import contextlib
import io
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from lpexpert import cli
from lpexpert.daemon import DONE, FAILED, LIFE, RUNNING, Lock
from lpexpert.cli import main
from lpexpert.config import load_config
from lpexpert.store import (
    AFFECTED,
    Announcement,
    Evidence,
    Exploit,
    LpeFindings,
    Judgment,
    LpeRecord,
    Potential,
    Store,
    Triage,
    VerdictRecord,
)

CODE = Evidence("code", "net/a.c:12", "the missing check")
BUILT = Evidence("config", "CONFIG_NET", "y")
AFFECTED_HERE = Triage(AFFECTED, None, "high", "The branch has the bug.", [CODE, BUILT])


class _Fetched:
    """An image that needs no network: it says which build it is when it is described."""

    def __init__(self, home: Path, build: int) -> None:
        self.home = home / str(build)
        self.build = build
        self.prepared = False

    def prepare(self) -> None:
        self.prepared = True

    def describe(self) -> str:
        return f"Android of {self.build}"

    def __str__(self) -> str:
        return f"Cuttlefish build {self.build}"


def output(*argv: str) -> str:
    captured = io.StringIO()
    with contextlib.redirect_stdout(captured):
        assert main(list(argv)) == 0
    return captured.getvalue()


class CliTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        (self.root / "lpexpert.toml").write_text('[kernel]\nbranches = ["b1", "b2"]\n')
        self.store = Store(self.root / "data" / "lpexpert.db")
        self.announcements = [
            Announcement(
                "CVE-2026-1",
                False,
                "net: a bug",
                "Fix a bug [with brackets].",
                (),
                ("net/a.c",),
                "<1@lists.linux.dev>",
                "2026-11-01",
                "digest-1",
            ),
            Announcement(
                "CVE-2026-2",
                False,
                "net: another bug",
                "Fix another.",
                (),
                ("net/b.c",),
                "<2@lists.linux.dev>",
                "2026-10-01",
                "digest-2",
            ),
        ]
        self.store.save_announcements(self.announcements)
        self.config = str(self.root / "lpexpert.toml")

    def verdict(
        self, cve: str, branch: str, triage: Triage, by: str = "agent", last: str = "r3"
    ) -> None:
        affected = triage.status == AFFECTED
        self.store.save_verdict(
            VerdictRecord(
                cve,
                branch,
                triage,
                last if affected else "r5",
                last if affected else None,
                "r4" if affected or triage.reason == "fixed" else None,
                by,
                f"digest-{cve[-1]}",
                "session-1",
                "t",
            )
        )

    def assessment(self, cve: str, branch: str, potential: Potential) -> None:
        findings = LpeFindings(potential, "An app can reach it.", "none", ["CFI"], [CODE])
        self.store.save_lpe(LpeRecord(cve, branch, "r3", findings, "session-2", "t"))

    def line_of(self, text: str, cve: str) -> str:
        """The one line of a report that carries a CVE."""
        self.assertEqual(text.count(cve), 1)
        return next(line for line in text.splitlines() if cve in line)

    def test_report_shows_each_cve_once_with_what_each_branch_says(self):
        self.verdict(
            "CVE-2026-1",
            "b1",
            replace(AFFECTED_HERE, summary="Same bug [with brackets]. The evidence follows."),
        )
        self.assessment("CVE-2026-1", "b1", "low")
        self.verdict("CVE-2026-1", "b2", AFFECTED_HERE, last="r12")
        self.assessment("CVE-2026-1", "b2", "high")
        self.verdict("CVE-2026-2", "b1", replace(AFFECTED_HERE, summary="Off it is. More."))
        self.verdict("CVE-2026-2", "b2", Triage("not_affected", "fixed", "high", "Off.", [CODE]))
        third = replace(self.announcements[0], id="CVE-2026-3", digest="digest-3")
        self.store.save_announcements([third])
        self.verdict("CVE-2026-3", "b1", Triage("uncertain", None, "low", "Unclear.", [CODE]))
        text = output("-c", self.config, "report")
        self.assertIn("b1: 2 affected (1 low, 1 not assessed), 1 uncertain", text)
        self.assertIn("b2: 1 affected (1 high)", text)
        first = self.line_of(text, "CVE-2026-1")
        self.assertIn("low ≤ r3", first)
        self.assertIn("high ≤ r12", first)
        self.assertIn("Same bug [with brackets].", first)
        self.assertNotIn("The evidence follows.", first)
        second = self.line_of(text, "CVE-2026-2")
        self.assertIn("not assessed ≤ r3", second)
        self.assertIn("fixed in r4", second)
        self.assertIn("Off it is.", second)
        self.assertNotIn("More.", second)
        self.assertIn("uncertain", self.line_of(text, "CVE-2026-3"))
        self.assertLess(text.index("CVE-2026-1"), text.index("CVE-2026-2"))
        self.assertLess(text.index("CVE-2026-2"), text.index("CVE-2026-3"))

    def test_report_breaks_a_long_branch_name_to_keep_its_column_narrow(self):
        name = "android16-6.12-2025-09"
        Path(self.config).write_text(f'[kernel]\nbranches = ["{name}"]\n')
        self.verdict("CVE-2026-1", name, AFFECTED_HERE)
        header, following = output("-c", self.config, "report").splitlines()[1:3]
        self.assertIn("android16-", header)
        self.assertIn("6.12-2025-09", following)

    def test_report_can_narrow_the_cves_and_print_them_as_json(self):
        self.verdict("CVE-2026-1", "b1", AFFECTED_HERE)
        self.assessment("CVE-2026-1", "b1", "high")
        self.verdict("CVE-2026-1", "b2", AFFECTED_HERE, last="r12")
        self.verdict("CVE-2026-2", "b1", AFFECTED_HERE)
        rows = json.loads(output("-c", self.config, "report", "--json", "--branch", "b2"))
        self.assertEqual(
            [
                (
                    row["cve_id"],
                    row["branch"],
                    row["status"],
                    row["potential"],
                    row["last_affected"],
                    row["fixed"],
                )
                for row in rows
            ],
            [("CVE-2026-1", "b2", "affected", None, "r12", "r4")],
        )
        # A CVE assessed at the potential named stays with every row it has.
        rows = json.loads(output("-c", self.config, "report", "--json", "--potential", "high"))
        self.assertEqual(
            [(row["cve_id"], row["branch"], row["potential"]) for row in rows],
            [("CVE-2026-1", "b1", "high"), ("CVE-2026-1", "b2", None)],
        )
        text = output("-c", self.config, "report", "--limit", "1")
        self.assertIn("CVE-2026-1", text)
        self.assertNotIn("CVE-2026-2", text)
        self.assertIn("1 more; raise --limit to see them", text)

    def test_how_an_exploit_came_out_shows_in_the_report_and_its_rounds_in_show(self):
        self.verdict("CVE-2026-1", "b1", AFFECTED_HERE)
        self.assessment("CVE-2026-1", "b1", "high")
        materials = "/data/exploits/CVE-2026-1/b1"
        record = Exploit(
            "CVE-2026-1",
            "b1",
            "r3",
            "exploited",
            2,
            "root",
            7,
            "Run 4 printed the root secret.",
            f"{materials}/exploit",
            materials,
            ("cross-cache.md",),
            "t",
        )
        self.store.save_exploit(record)
        first = self.store.start_round("CVE-2026-1", "b1", 1)
        self.store.save_round(
            replace(
                first,
                closed=True,
                claimed="escaped",
                proved="none",
                runs=3,
                word="I am out.",
                reflected="again",
                reflection_note="Try the stale-pointer path.",
            )
        )
        second = self.store.start_round("CVE-2026-1", "b1", 2)
        self.store.start_round("CVE-2026-1", "b1", 2)
        self.store.save_round(
            replace(
                second,
                starts=2,
                closed=True,
                claimed="root",
                proved="root",
                runs=4,
                word="It gets uid 0.",
                evaluated="success",
                verdict_note="Run 4 printed the root secret.",
            )
        )
        text = output("-c", self.config, "report")
        self.assertIn("high ≤ r3, exploit exploited", self.line_of(text, "CVE-2026-1"))
        rows = json.loads(output("-c", self.config, "report", "--json"))
        self.assertEqual(rows[0]["exploit"], "exploited")
        self.assertNotIn("outcome", rows[0])
        # The console wraps its lines; what it says does not depend on where.
        shown = " ".join(output("-c", self.config, "show", "CVE-2026-1").split())
        for expected in (
            "Exploit on r3: exploited after 2 rounds and 7 runs; at best a run proved root."
            " Run 4 printed the root secret.",
            "Round 1: the agent claimed escaped; no run proved a secret, in 3 runs;"
            " the reflection says another round is worth it: Try the stale-pointer path.",
            "Round 2: the agent claimed root (started 2 times); a run proved root, in 4 runs;"
            " the evaluator believes the success: Run 4 printed the root secret.",
            f"Materials: {materials}",
            "Ways added to the exploit knowledge: cross-cache.md",
        ):
            with self.subTest(expected=expected):
                self.assertIn(expected, shown)
        self.assertNotIn("Exploit", shown.split(" b2 ")[1])
        # What was proved is said in words that read right for each of the three outcomes.
        self.store.save_exploit(replace(record, status="failed", outcome="none", runs=3, ideas=()))
        shown = " ".join(output("-c", self.config, "show", "CVE-2026-1").split())
        self.assertIn("failed after 2 rounds and 3 runs; no run proved a secret.", shown)
        self.assertNotIn("Ideas added", shown)
        self.store.save_exploit(replace(record, status="failed", runs=0))
        shown = " ".join(output("-c", self.config, "show", "CVE-2026-1").split())
        self.assertIn("failed after 2 rounds and 0 runs; nothing was run.", shown)

    def test_only_the_agents_that_work_on_an_exploit_may_search_the_web(self):
        config = load_config(self.config)
        worktree = self.root
        # Before the first turn the backend asks the CLI whether the sandbox is effective.
        built = cli.backend(config)
        notes = worktree / "notes"
        with patch("lpexpert.claude.ClaudeBackend._require_sandbox"):
            analysis = built(worktree).settings
            writer = built(worktree, worktree / "exploit", notes, web=True).settings
            reviewer = built(worktree, notes, shell=False, web=True).settings
        self.assertEqual(analysis.tools, ("Read", "Grep", "Glob", "Bash"))
        self.assertEqual(
            writer.tools, ("Read", "Grep", "Glob", "Bash", "Write", "Edit", "WebSearch", "WebFetch")
        )
        self.assertEqual(
            reviewer.tools, ("Read", "Grep", "Glob", "Write", "Edit", "WebSearch", "WebFetch")
        )
        self.assertFalse(any(rule.startswith("Bash(") for rule in reviewer.allowed_tools))
        self.assertTrue(any(rule.startswith("Bash(") for rule in writer.allowed_tools))

    def test_an_image_is_fetched_for_the_builds_named_or_for_those_of_the_branches(self):
        made: list[_Fetched] = []

        class Fetched(_Fetched):
            def __init__(self, home: Path, build: int) -> None:
                super().__init__(home, build)
                made.append(self)

        with patch.object(cli, "Image", Fetched):
            said = output("-c", self.config, "image")
        self.assertEqual([image.build for image in made], [15581820, 17087704])
        self.assertTrue(all(image.prepared for image in made))
        self.assertIn(
            "Cuttlefish build 17087704: Android of 17087704\n"
            f"  In {self.root / 'data' / 'android' / 'cuttlefish' / '17087704'}"
            " for android17-6.18-2026-09.",
            said,
        )
        made.clear()
        with patch.object(cli, "Image", Fetched):
            said = output("-c", self.config, "image", "99", "15581820", "99")
        self.assertEqual([image.build for image in made], [99, 15581820])
        # A build of no branch is named without one, and each build once.
        self.assertIn(f"  In {self.root / 'data' / 'android' / 'cuttlefish' / '99'}.\n", said)
        self.assertNotIn("17087704", said)

    def test_show_prints_each_verdict_with_its_grounds_and_assessment(self):
        self.verdict("CVE-2026-1", "b1", AFFECTED_HERE)
        self.assessment("CVE-2026-1", "b1", "high")
        self.store.save_judgment(
            Judgment("CVE-2026-1", "b1", "r3", AFFECTED_HERE, "digest-1", "session-1", "t")
        )
        self.verdict("CVE-2026-1", "b2", AFFECTED_HERE, by="agent on b1")
        self.verdict("CVE-2026-2", "b1", Triage("not_affected", "fixed", "high", "Fixed.", [CODE]))
        text = output("-c", self.config, "show", "CVE-2026-1")
        self.assertIn("CVE-2026-1: net: a bug", text)
        self.assertIn("Affected files: net/a.c", text)
        self.assertIn("Fix a bug [with brackets].", text)
        self.assertIn("\nb1\n  affected: high confidence, by agent on t", text)
        self.assertIn("  Made on r3, the last affected release; the first fixed one is r4.", text)
        self.assertIn("  Judged on r3: The branch has the bug.", text)
        self.assertIn("  The branch has the bug.", text)
        self.assertIn("  - net/a.c:12: the missing check", text)
        self.assertIn("  - CONFIG_NET: y", text)
        self.assertIn("  Session session-1", text)
        self.assertIn("  LPE potential high, assessed on r3: An app can reach it.", text)
        self.assertIn("  Preconditions: none", text)
        self.assertIn("  - Mitigation: CFI", text)
        self.assertIn("\nb2\n  affected: high confidence, by agent on b1 on t", text)
        self.assertNotIn("LPE potential", text.split("\nb2\n")[1])
        self.assertNotIn("Judged on", text.split("\nb2\n")[1])
        text = output("-c", self.config, "show", "CVE-2026-2", "--branch", "b2")
        self.assertIn("b2\n  No verdict yet.", text)
        self.assertNotIn("b1", text)


class HandingInTests(unittest.TestCase):
    """The commands that hand work to the daemon's queue and deal with the tasks in it. No
    daemon is started here: what a command would ask of it is stood in for."""

    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.config = str(self.root / "lpexpert.toml")
        Path(self.config).write_text(f'data_dir = "{self.root}"\n[kernel]\nbranches = ["b1"]\n')
        self.store = Store(self.root / "lpexpert.db")
        # Where the daemon keeps its files, as a daemon that ran leaves it.
        self.where = self.root / "daemon"
        self.where.mkdir()

    def test_a_command_that_hands_out_work_puts_a_task_in_the_queue_and_follows_it(self):
        with patch("lpexpert.daemon.follow", return_value=0) as followed:
            self.assertEqual(
                main(["-c", self.config, "exploit", "--cve", "CVE-2026-5", "--limit", "3"]), 0
            )
        task = self.store.tasks.task(1)
        self.assertEqual(
            (task.stage, task.cves, task.limit, task.verbose),
            ("exploit", ("CVE-2026-5",), 3, False),
        )
        # Followed by its id, with a daemon seen to where the daemon keeps its files.
        _, id, where, see_to = followed.call_args.args
        self.assertEqual((id, where), (1, self.where))
        with (
            patch("lpexpert.daemon.detached", return_value="a daemon to be") as detached,
            patch("lpexpert.daemon.ensure") as ensured,
        ):
            see_to()
        detached.assert_called_once_with(self.where, Path(self.config).resolve())
        ensured.assert_called_once_with(self.where, "a daemon to be")
        # Handed in again while it is unfinished, the same task is followed and no other made.
        with (
            patch("lpexpert.daemon.follow", return_value=130) as followed,
            contextlib.redirect_stderr(io.StringIO()) as said,
        ):
            code = main(["-c", self.config, "-v", "exploit", "--limit", "3", "--cve", "CVE-2026-5"])
        self.assertEqual(code, 130)
        self.assertEqual(said.getvalue(), "Handed in already, as task 1.\n")
        self.assertEqual(followed.call_args.args[1], 1)
        self.assertEqual(len(self.store.tasks.unfinished()), 1)

    def test_what_a_command_hands_in_by_its_stage_and_its_cves(self):
        with patch("lpexpert.daemon.follow", return_value=0):
            self.assertEqual(main(["-c", self.config, "analyze", "--limit", "2"]), 0)
            self.assertEqual(main(["-c", self.config]), 0)
            self.assertEqual(
                main(["-c", self.config, "analyze", "--cve", "CVE-2026-5", "--cve", "CVE-2026-6"]),
                0,
            )
        self.assertEqual(
            [(task.stage, task.cves, task.limit) for task in self.store.tasks.unfinished()],
            [
                ("analyze", (), 2),
                ("analyze", (), None),
                ("analyze", ("CVE-2026-5", "CVE-2026-6"), None),
            ],
        )

    def test_the_process_of_a_task_ends_it_by_what_its_work_came_to(self):
        for failed, code, state, note in (
            (0, 0, DONE, None),
            (2, 1, FAILED, "2 attempts failed; run again to retry them"),
        ):
            with self.subTest(failed=failed):
                task, _ = self.store.tasks.hand_in(
                    "exploit", ["CVE-2026-5"], None, True, Path(self.config)
                )
                self.store.tasks.take()
                with (
                    patch("lpexpert.cli.worked", return_value=failed),
                    contextlib.redirect_stderr(io.StringIO()) as said,
                ):
                    self.assertEqual(main(["-c", self.config, "task", str(task.id)]), code)
                ended = self.store.tasks.task(task.id)
                self.assertEqual((ended.state, ended.code, ended.note), (state, code, note))
                self.assertEqual(said.getvalue(), "" if not failed else f"{note}\n")
        # Interrupted, the process says nothing of the task: the daemon says whether it was stopped.
        task, _ = self.store.tasks.hand_in("analyze", [], None, False, Path(self.config))
        self.store.tasks.take()
        with patch("lpexpert.cli.worked", side_effect=KeyboardInterrupt):
            self.assertEqual(main(["-c", self.config, "task", str(task.id)]), 130)
        self.assertEqual(self.store.tasks.task(task.id).state, RUNNING)

    def test_the_process_of_a_task_that_does_not_run_is_refused(self):
        self.store.tasks.hand_in("exploit", [], None, False, Path(self.config))
        with self.assertRaisesRegex(AssertionError, "task 1 is waiting, not running"):
            main(["-c", self.config, "task", "1"])

    def test_tasks_are_stopped_by_their_ids_or_all_together(self):
        for cve in ("CVE-2026-5", "CVE-2026-6", "CVE-2026-7"):
            self.store.tasks.hand_in("exploit", [cve], None, False, Path(self.config))
        # The oldest runs. Its process has no daemon to interrupt it.
        taken = self.store.tasks.take()
        assert taken is not None and taken.id == 1
        self.assertEqual(
            self.tasks_stopped("1"),
            "Task 1, the exploit of CVE-2026-5, is stopped. Its process was started by a daemon"
            " that died since: it goes on until it ends, and nothing interrupts it.\n",
        )
        self.assertEqual(
            self.tasks_stopped("1"), "Task 1, the exploit of CVE-2026-5, ended already: stopped.\n"
        )
        self.assertEqual(
            self.tasks_stopped(),
            "Task 2, the exploit of CVE-2026-6, is stopped.\n"
            "Task 3, the exploit of CVE-2026-7, is stopped.\n",
        )
        self.assertEqual(self.store.tasks.unfinished(), [])
        with contextlib.redirect_stderr(io.StringIO()) as said:
            self.assertEqual(main(["-c", self.config, "stop", "9"]), 1)
        self.assertEqual(said.getvalue(), "lpexpert: there is no task 9\n")

    def tasks_stopped(self, *ids: str) -> str:
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            self.assertEqual(main(["-c", self.config, "stop", *ids]), 0)
        return said.getvalue()

    def test_tasks_are_listed_with_whether_a_daemon_runs(self):
        self.store.tasks.hand_in("analyze", [], 2, False, Path(self.config))
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            self.assertEqual(main(["-c", self.config, "tasks"]), 0)
        listed = " ".join(said.getvalue().split())
        self.assertIn("No daemon runs.", listed)
        self.assertIn("1 waiting the analysis of what is open", listed)
        with Lock(self.where / LIFE):
            said = io.StringIO()
            with contextlib.redirect_stdout(said):
                self.assertEqual(main(["-c", self.config, "tasks"]), 0)
        self.assertIn("A daemon runs.", said.getvalue())


if __name__ == "__main__":
    unittest.main()
