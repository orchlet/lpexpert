import asyncio
import json
import tempfile
import unittest
from dataclasses import asdict, replace
from pathlib import Path

from orchlet import AgentBackend
from orchlet.contracts import Emit
from orchlet.models import AgentReply, AgentRequest
from orchlet.runners import CancellationToken

from lpexpert.analysis import (
    AnalysisSettings,
    Job,
    Work,
    lpe_prompt,
    prepare,
    run,
    series,
    triage_prompt,
)
from lpexpert.kernel import KernelSettings, KernelTrees
from lpexpert.store import (
    AFFECTED,
    NOT_AFFECTED,
    UNCERTAIN,
    Announcement,
    Evidence,
    Fix,
    Judgment,
    LpeFindings,
    LpeRecord,
    Reason,
    Status,
    Store,
    Triage,
    VerdictRecord,
)
from repos import ack_like, release_lists, run as git_run

NOWHERE = "0" * 40
LATER = Fix("6.9", "d" * 40, "6.9.1", "e" * 40)
EVIDENCE = [Evidence("code", "a.c:1", "the bug")]
BUILT = [Evidence("config", "CONFIG_A", "y")]
FINDINGS = LpeFindings("high", "An app can reach it.", "none", ["CFI"], EVIDENCE)
LPE = json.dumps(asdict(FINDINGS))
# What the CLI prints for one turn, as its stream filter passes it on: its other events, then
# the result, each a line of its own.
STREAM = (
    '{"type":"system","subtype":"init"}\n'
    '{"type":"result","num_turns":1,"duration_ms":60000,'
    '"usage":{"input_tokens":1000000,"output_tokens":1000}}\n'
)


def cve(
    number: str, fixes: tuple[Fix, ...], files: tuple[str, ...], date: str = "2026-11-01"
) -> Announcement:
    name = f"CVE-2026-{number}"
    return Announcement(
        name,
        False,
        f"net: bug {number}",
        f"Fix bug {number}.",
        fixes,
        files,
        f"<{number}@lists.linux.dev>",
        date,
        number,
    )


def answer(status: Status, reason: Reason | None = None) -> str:
    evidence = EVIDENCE + BUILT if status == "affected" or reason == "config_disabled" else EVIDENCE
    return json.dumps(asdict(Triage(status, reason, "high", "The bug is here.", evidence)))


class Scripted(AgentBackend):
    """Answers each CVE from a table; ``!`` in front of an answer raises instead.

    A key is a CVE, ``<CVE>@<release>`` for one release of it, or ``lpe:<CVE>`` for its LPE
    assessment. Each call records the stage, the CVE, the release, and where the worktree stood.
    """

    def __init__(self, answers: dict[str, str], linger: float = 0) -> None:
        """``linger`` is how long an LPE assessment takes to answer, in seconds."""
        self.answers = answers
        self.linger = linger
        self.worktree: Path | None = None
        self.calls: list[tuple[str, str, str, str]] = []

    async def run_turn(
        self, request: AgentRequest, emit: Emit, cancellation: CancellationToken
    ) -> AgentReply:
        lines = request.prompt.splitlines()
        cve_id = next(line.partition(":")[0] for line in lines if line.startswith("CVE-"))
        kernel = next(line for line in lines if line.startswith("- ACK branch"))
        release = kernel.rsplit("its release ", 1)[1].partition(",")[0]
        stage = "lpe" if request.task_id.endswith(":lpe") else "triage"
        assert self.worktree is not None
        standing = git_run(self.worktree, "rev-parse", "HEAD").strip()
        self.calls.append((stage, cve_id, release, standing))
        if stage == "lpe":
            await asyncio.sleep(self.linger)
            text = self.answers.get(f"lpe:{cve_id}", LPE)
        else:
            text = self.answers.get(f"{cve_id}@{release}", self.answers.get(cve_id))
        if text is None:
            raise LookupError(f"no answer for {stage} {cve_id} at {release}")
        if text.startswith("!"):
            raise RuntimeError(text[1:])
        return AgentReply(text, STREAM, session_id=f"{stage}-{cve_id}")


class SeriesTests(unittest.TestCase):
    def test_every_spelling_of_a_version_maps_to_its_series(self):
        for version, expected in (
            ("6.12.38", (6, 12)),
            ("6.12-rc1", (6, 12)),
            ("6.12", (6, 12)),
            ("v6.9-rc1~118", (6, 9)),
            ("2.6.32.70", (2, 6)),
        ):
            with self.subTest(version=version):
                self.assertEqual(series(version), expected)


class HistoryCase(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / "upstream"
        self.hashes = ack_like(self.source)
        self.fix, self.followup, self.base = (
            self.hashes[name] for name in ("fix", "followup", "root")
        )
        self.backport = self.hashes["backport"]
        self.citer = git_run(self.source, "rev-parse", "b2~1").strip()
        self.store = Store(self.root / "lpexpert.db")
        settings = KernelSettings(
            url=str(self.source),
            releases=release_lists(self.root / "lists", self.source, "b1", "b2"),
            branches=("b1", "b2"),
        )
        self.trees = KernelTrees(self.root / "ack", settings, self.store)
        self.trees.update()

    def ids(self, work: list[Work]) -> list[str]:
        return [item.cve.id.removeprefix("CVE-2026-") for item in work]

    def item(self, work: list[Work], number: str) -> Work:
        return next(item for item in work if item.cve.id == f"CVE-2026-{number}")

    def verdict(self, number: str, branch: str) -> VerdictRecord:
        record = self.store.verdict(f"CVE-2026-{number}", branch)
        assert record is not None, f"CVE-2026-{number} has no verdict on {branch}"
        return record

    def judged(self, number: str, branch: str, release: str, triage: Triage) -> None:
        record = self.store.announcement(f"CVE-2026-{number}")
        assert record is not None
        self.store.save_judgment(
            Judgment(record.id, branch, release, triage, record.digest, f"session-{number}", "t")
        )

    def assessed(self, number: str, branch: str, release: str) -> None:
        record = self.store.announcement(f"CVE-2026-{number}")
        assert record is not None
        self.store.save_lpe(LpeRecord(record.id, branch, release, FINDINGS, f"lpe-{number}", "t"))

    def assessment(self, number: str, branch: str) -> LpeRecord | None:
        return self.store.lpe(f"CVE-2026-{number}", branch)


class PrepareTests(HistoryCase):
    def setUp(self):
        super().setUp()
        fix, followup, base = self.fix, self.followup, self.base
        self.store.save_announcements(
            [
                cve("1", (Fix("5.15", NOWHERE, "6.1.5", fix),), ("a.c",), "2026-11-02"),
                cve(
                    "2",
                    (Fix("5.15", NOWHERE, "6.1.5", fix), Fix("5.15", NOWHERE, "6.1.5", followup)),
                    ("a.c",),
                    "2026-11-03",
                ),
                cve("3", (Fix(None, None, "5.10.209", base),), ("a.c",)),
                cve("4", (LATER,), ("drivers/new/thing.c",)),
                cve("5", (LATER,), ("a.c",), "2026-11-05"),
                cve("6", (Fix("6.9", followup, "6.9.1", "e" * 40),), ("drivers/new/thing.c",)),
                cve("7", (), ("a.c",), "2026-11-04"),
                cve("8", (), ("Makefile",)),
            ]
        )

    def test_a_cve_is_judged_on_the_release_before_the_first_one_that_carries_the_fix(self):
        work = prepare(self.trees, "b1", self.store)
        self.assertEqual(self.ids(work), ["5", "7", "2", "1", "8"])
        first = self.item(work, "1")
        self.assertEqual(
            (first.revision.tag, first.fixed, first.version), ("b1_r1", "b1_r2", "6.1.5")
        )
        self.assertEqual(first.carriers, {})
        self.assertEqual(
            (first.lands, first.citations, first.absent, first.verdict),
            ({self.fix: "b1_r2"}, {}, (), None),
        )
        self.assertIn("CONFIG_D=y", first.config)
        half = self.item(work, "2")
        self.assertEqual((half.revision.tag, half.fixed), ("b1_r2", None))
        self.assertEqual((half.carriers, half.lands), ({self.fix: self.fix}, {}))
        self.assertIsNone(self.store.verdict("CVE-2026-1", "b1"))

    def test_a_fix_the_first_release_carries_settles_the_branch_as_never_affected(self):
        prepare(self.trees, "b1", self.store)
        verdict = self.verdict("3", "b1")
        self.assertEqual(
            (verdict.triage.status, verdict.triage.reason, verdict.decided_by),
            ("not_affected", "fixed", "git"),
        )
        self.assertEqual(
            (verdict.revision, verdict.last_affected, verdict.fixed),
            ("b1_r1", None, "b1_r1"),
        )
        self.assertEqual(
            verdict.triage.evidence, [Evidence("commit", self.base, "the fix of 5.10.209")]
        )
        self.assertIn("already carries the fix of 5.10.209", verdict.triage.summary)

    def test_a_bug_from_a_later_series_that_nothing_brings_is_settled_by_the_history(self):
        prepare(self.trees, "b1", self.store)
        for number in ("4", "6"):
            with self.subTest(cve=number):
                verdict = self.verdict(number, "b1")
                self.assertEqual(
                    (
                        verdict.triage.status,
                        verdict.triage.reason,
                        verdict.decided_by,
                        verdict.revision,
                        verdict.last_affected,
                    ),
                    ("not_affected", "not_introduced", "git", "b1_r2", None),
                )
                self.assertEqual([item.kind for item in verdict.triage.evidence], ["code"])

    def test_a_commit_that_cites_the_introducing_one_keeps_the_question_for_the_agent(self):
        work = prepare(self.trees, "b2", self.store)
        self.assertEqual(self.ids(work), ["5", "7", "2", "1", "6", "8"])
        cited = self.item(work, "6")
        self.assertEqual(
            (cited.revision.tag, cited.citations, cited.absent),
            ("b2_r2", {self.followup: self.citer}, ("drivers/new/thing.c",)),
        )
        self.assertIsNone(self.store.verdict("CVE-2026-6", "b2"))
        self.assertEqual(self.verdict("4", "b2").triage.reason, "not_introduced")
        first = self.item(work, "1")
        self.assertEqual((first.revision.tag, first.fixed), ("b2_r1", "b2_r2"))
        self.assertEqual((first.carriers, first.lands), ({}, {self.fix: "b2_r2"}))

    def test_at_most_limit_cves_per_branch_go_to_the_agent(self):
        self.assertEqual(self.ids(prepare(self.trees, "b1", self.store, limit=1)), ["5"])
        self.assertEqual(self.ids(prepare(self.trees, "b1", self.store, limit=3)), ["5", "7", "2"])
        self.assertEqual(prepare(self.trees, "b1", self.store, limit=0), [])

    def test_named_cves_alone_are_judged_afresh_whatever_was_decided_before(self):
        prepare(self.trees, "b1", self.store)
        self.judged("1", "b1", "b1_r1", Triage(AFFECTED, None, "high", "Here.", EVIDENCE + BUILT))
        named = prepare(self.trees, "b1", self.store, ["CVE-2026-4", "CVE-2026-1"])
        self.assertEqual(self.ids(named), ["1"])
        self.assertIsNone(self.item(named, "1").verdict)
        self.assertIsNone(self.store.verdict("CVE-2026-1", "b1"))

    def test_a_cve_whose_agents_ran_in_this_run_goes_on_without_counting_against_the_limit(self):
        prepare(self.trees, "b1", self.store, limit=1)
        self.assertEqual(
            self.ids(prepare(self.trees, "b1", self.store, limit=0, opened={"CVE-2026-1"})), ["1"]
        )


class JudgmentTests(HistoryCase):
    AFFECTED_HERE = Triage(AFFECTED, None, "high", "The bug is here.", EVIDENCE + BUILT)

    def setUp(self):
        super().setUp()
        self.store.save_announcements(
            [
                cve("1", (Fix("5.15", NOWHERE, "6.1.5", self.fix),), ("a.c",)),
                cve("5", (LATER,), ("a.c",)),
                cve("7", (), ("a.c",)),
                cve("8", (), ("Makefile",)),
            ]
        )

    def test_an_affected_judgment_names_the_last_affected_release_and_the_first_fixed_one(self):
        self.judged("1", "b1", "b1_r1", self.AFFECTED_HERE)
        work = prepare(self.trees, "b1", self.store)
        verdict = self.verdict("1", "b1")
        self.assertEqual(
            (verdict.triage, verdict.decided_by, verdict.session_id),
            (self.AFFECTED_HERE, "agent", "session-1"),
        )
        self.assertEqual(
            (verdict.revision, verdict.last_affected, verdict.fixed),
            ("b1_r1", "b1_r1", "b1_r2"),
        )
        item = self.item(work, "1")
        self.assertEqual((item.verdict, item.revision.tag), (self.AFFECTED_HERE, "b1_r1"))

    def test_a_judgment_that_a_release_is_not_affected_holds_for_older_code_that_is_the_same(
        self,
    ):
        self.judged(
            "8", "b1", "b1_r2", Triage(NOT_AFFECTED, "other", "high", "Never here.", EVIDENCE)
        )
        work = prepare(self.trees, "b1", self.store)
        self.assertNotIn("8", self.ids(work))
        verdict = self.verdict("8", "b1")
        self.assertEqual(
            (verdict.triage.status, verdict.revision, verdict.fixed),
            ("not_affected", "b1_r2", None),
        )

    def test_a_judgment_that_a_release_is_not_affected_sends_older_other_code_to_the_agent(self):
        self.judged(
            "7", "b1", "b1_r2", Triage(NOT_AFFECTED, "fixed", "high", "A fix is in.", EVIDENCE)
        )
        item = self.item(prepare(self.trees, "b1", self.store), "7")
        self.assertEqual((item.revision.tag, item.verdict), ("b1_r1", None))
        self.judged("7", "b1", "b1_r1", self.AFFECTED_HERE)
        work = prepare(self.trees, "b1", self.store)
        self.assertEqual(self.item(work, "7").verdict, self.AFFECTED_HERE)
        verdict = self.verdict("7", "b1")
        self.assertEqual(
            (verdict.triage.status, verdict.revision, verdict.last_affected, verdict.fixed),
            (AFFECTED, "b1_r1", "b1_r1", None),
        )

    def test_a_judgment_that_a_release_is_uncertain_stays_there(self):
        self.judged("5", "b1", "b1_r2", Triage(UNCERTAIN, None, "low", "Unclear.", EVIDENCE))
        self.assertNotIn("5", self.ids(prepare(self.trees, "b1", self.store)))
        verdict = self.verdict("5", "b1")
        self.assertEqual(
            (verdict.triage.status, verdict.revision, verdict.last_affected),
            (UNCERTAIN, "b1_r2", None),
        )

    def test_a_judgment_on_one_branch_holds_for_another_with_the_same_code_and_configuration(self):
        self.judged("1", "b1", "b1_r1", self.AFFECTED_HERE)
        self.assessed("1", "b1", "b1_r1")
        self.judged(
            "5",
            "b1",
            "b1_r2",
            replace(self.AFFECTED_HERE, evidence=EVIDENCE + [Evidence("config", "CONFIG_D", "y")]),
        )
        work = prepare(self.trees, "b2", self.store)
        self.assertNotIn("1", self.ids(work))
        self.assertIn("5", self.ids(work))
        verdict = self.verdict("1", "b2")
        self.assertEqual(
            (
                verdict.triage.status,
                verdict.decided_by,
                verdict.revision,
                verdict.last_affected,
                verdict.fixed,
            ),
            (AFFECTED, "agent on b1", "b2_r1", "b2_r1", "b2_r2"),
        )
        taken = self.assessment("1", "b2")
        self.assertEqual(
            (taken.findings, taken.revision, taken.session_id) if taken else None,
            (FINDINGS, "b2_r1", "lpe-1"),
        )

    def test_a_new_release_moves_a_verdict_that_no_fix_has_reached_yet(self):
        self.judged("7", "b1", "b1_r2", self.AFFECTED_HERE)
        self.assessed("7", "b1", "b1_r2")
        prepare(self.trees, "b1", self.store)
        git_run(self.source, "tag", "b1_r3")
        release_lists(self.root / "lists", self.source, "b1", "b2")
        self.trees.update()
        self.assertNotIn("7", self.ids(prepare(self.trees, "b1", self.store)))
        verdict = self.verdict("7", "b1")
        self.assertEqual(
            (verdict.triage.status, verdict.revision, verdict.last_affected, verdict.decided_by),
            (AFFECTED, "b1_r3", "b1_r3", "agent"),
        )
        moved = self.assessment("7", "b1")
        self.assertEqual((moved.findings, moved.revision) if moved else None, (FINDINGS, "b1_r3"))


class PromptTests(HistoryCase):
    def test_the_agent_is_told_what_is_known_already(self):
        fixes = (
            Fix("5.15", NOWHERE, "6.1.5", self.fix),
            Fix("5.15", NOWHERE, "6.1.5", self.followup),
        )
        self.store.save_announcements(
            [cve("2", fixes, ("a.c",)), cve("6", (LATER,), ("a.c",), "2026-11-05")]
        )
        prompt = triage_prompt(self.item(prepare(self.trees, "b2", self.store), "2"))
        for text in (
            "CVE-2026-2: net: bug 2",
            "ACK branch b2, at its release b2_r2, which is Linux 6.2",
            "arch/arm64/configs/gki_defconfig",
            "a.c: present",
            f"{self.fix}: in this release as {self.backport}",
            f"{self.followup}: not in this release, but {self.citer} cites it",
        ):
            with self.subTest(text=text):
                self.assertIn(text, prompt)
        self.assertNotIn("later than this branch's", prompt)

    def test_a_commit_that_lands_later_is_named_with_its_release(self):
        self.store.save_announcements(
            [cve("1", (Fix("5.15", NOWHERE, "6.1.5", self.fix),), ("a.c",))]
        )
        prompt = triage_prompt(prepare(self.trees, "b2", self.store)[0])
        self.assertIn(f"{self.fix}: not in this release; it lands in b2_r2", prompt)

    def test_a_bug_from_a_later_series_comes_with_a_note_on_backports(self):
        self.store.save_announcements([cve("6", (LATER,), ("a.c", "gone.c"))])
        prompt = triage_prompt(prepare(self.trees, "b2", self.store)[0])
        self.assertIn("  a.c: present\n  gone.c: absent", prompt)
        self.assertIn("later than this branch's", prompt)

    def test_both_agents_get_the_configuration_with_the_prompt(self):
        self.store.save_announcements([cve("6", (LATER,), ("a.c",))])
        work = prepare(self.trees, "b2", self.store)[0]
        self.assertIn("\nCONFIG_A=y\n", triage_prompt(work))
        verdict = Triage(AFFECTED, None, "high", "Buggy here.", EVIDENCE + BUILT)
        assessment = lpe_prompt(work, verdict)
        self.assertIn("\nCONFIG_A=y\n", assessment)
        self.assertIn("Buggy here.", assessment)


class RunTests(HistoryCase):
    def setUp(self):
        super().setUp()
        self.store.save_announcements(
            [cve(number, (LATER,), ("a.c",), f"2026-11-{9 - int(number):02d}") for number in "5678"]
        )

    def job(
        self,
        agent: Scripted,
        limit: int | None = None,
        timeout: int = 30,
        lpe_timeout: int = 30,
    ) -> Job:
        def backend(worktree: Path) -> AgentBackend:
            agent.worktree = worktree
            return agent

        return Job(
            analysis=AnalysisSettings(
                concurrency=2, attempts=1, timeout=timeout, lpe_timeout=lpe_timeout
            ),
            backend=backend,
            runs=self.root / "runs",
            store=self.store,
            trees=self.trees,
            limit=limit,
        )

    def stood_at_the_release(self, agent: Scripted) -> None:
        """Every call saw the worktree at the release it was asked about."""
        for stage, cve_id, release, standing in agent.calls:
            with self.subTest(call=(stage, cve_id, release)):
                self.assertEqual(
                    standing, git_run(self.source, "rev-parse", f"{release}^{{commit}}").strip()
                )

    def decided(self, number: str, branch: str) -> tuple[Status, str, str | None]:
        verdict = self.store.verdict(f"CVE-2026-{number}", branch)
        assert verdict is not None, f"CVE-2026-{number} on {branch}"
        return verdict.triage.status, verdict.decided_by, verdict.session_id

    def test_an_affected_verdict_without_an_assessment_gets_one_on_the_next_run(self):
        agent = Scripted(
            {
                "CVE-2026-5": answer("affected"),
                "lpe:CVE-2026-5": "!the CLI died",
                "CVE-2026-6": answer("affected"),
                "CVE-2026-7": answer("uncertain"),
                "CVE-2026-8": answer("not_affected", "other"),
            }
        )
        self.assertEqual(run(self.job(agent, limit=2)), 2)
        self.stood_at_the_release(agent)
        self.assertEqual(self.decided("5", "b1"), (AFFECTED, "agent", "triage-CVE-2026-5"))
        self.assertEqual(self.decided("7", "b2"), (UNCERTAIN, "agent", "triage-CVE-2026-7"))
        for branch, release in (("b1", "b1_r2"), ("b2", "b2_r2")):
            six = self.assessment("6", branch)
            self.assertEqual(
                (six.findings.potential, six.session_id, six.revision) if six else None,
                ("high", "lpe-CVE-2026-6", release),
            )
            self.assertIsNone(self.assessment("5", branch))

        agent.calls.clear()
        agent.answers["lpe:CVE-2026-5"] = LPE
        self.assertEqual(run(self.job(agent, limit=1)), 0)
        self.stood_at_the_release(agent)
        self.assertEqual(
            [call[:3] for call in agent.calls if call[1] == "CVE-2026-5"],
            [("lpe", "CVE-2026-5", "b1_r2")],
        )
        for branch, release in (("b1", "b1_r2"), ("b2", "b2_r2")):
            five = self.assessment("5", branch)
            self.assertEqual(
                (five.findings.potential, five.revision) if five else None, ("high", release)
            )

    def test_agents_decide_the_rest_and_an_affected_release_gets_an_lpe_assessment(self):
        agent = Scripted(
            {
                "CVE-2026-5": answer("affected"),
                "CVE-2026-6": f"```json\n{answer('not_affected', 'config_disabled')}\n```",
                "CVE-2026-7": "!the CLI died",
                "CVE-2026-8": answer("affected", "fixed"),
            }
        )
        self.assertEqual(run(self.job(agent)), 4)
        self.stood_at_the_release(agent)
        self.assertEqual(self.decided("5", "b1"), (AFFECTED, "agent", "triage-CVE-2026-5"))
        five = self.assessment("5", "b1")
        self.assertEqual(
            (five.findings.potential, five.session_id, five.revision) if five else None,
            ("high", "lpe-CVE-2026-5", "b1_r2"),
        )
        self.assertEqual(self.decided("6", "b1"), ("not_affected", "agent", "triage-CVE-2026-6"))
        self.assertIsNone(self.assessment("6", "b1"))
        for number in "78":
            for branch in ("b1", "b2"):
                self.assertIsNone(self.store.verdict(f"CVE-2026-{number}", branch))

        # The other branch has the same code and configuration, so the judgments hold there.
        self.assertEqual(self.decided("5", "b2"), (AFFECTED, "agent on b1", "triage-CVE-2026-5"))
        self.assertEqual(
            self.decided("6", "b2"), ("not_affected", "agent on b1", "triage-CVE-2026-6")
        )
        asked = [cve_id for stage, cve_id, _, _ in agent.calls if stage == "triage"]
        self.assertEqual(asked.count("CVE-2026-5"), 1)
        decided = {"CVE-2026-5", "CVE-2026-6"}
        self.assertEqual(
            {
                standing
                for stage, cve_id, _, standing in agent.calls
                if stage == "triage" and cve_id in decided
            },
            {self.base, self.fix},
        )

        agent.calls.clear()
        agent.answers["CVE-2026-7"] = answer("uncertain")
        agent.answers["CVE-2026-8"] = answer("not_affected", "other")
        self.assertEqual(run(self.job(agent)), 0)
        self.assertEqual(
            sorted((stage, cve_id, release) for stage, cve_id, release, _ in agent.calls),
            [
                ("triage", "CVE-2026-7", "b1_r2"),
                ("triage", "CVE-2026-8", "b1_r1"),
                ("triage", "CVE-2026-8", "b1_r2"),
            ],
        )
        self.assertEqual(self.decided("7", "b1"), (UNCERTAIN, "agent", "triage-CVE-2026-7"))
        self.assertEqual(self.decided("7", "b2"), (UNCERTAIN, "agent on b1", "triage-CVE-2026-7"))
        self.assertEqual(
            self.decided("8", "b2"), ("not_affected", "agent on b1", "triage-CVE-2026-8")
        )

    def test_what_the_agents_of_a_branch_spent_is_said_once_the_branch_is_done(self):
        agent = Scripted(
            {
                "CVE-2026-5": answer("affected"),
                "CVE-2026-6": answer("not_affected", "config_disabled"),
                "CVE-2026-7": answer("not_affected", "other"),
                "CVE-2026-8": answer("uncertain"),
            }
        )
        with self.assertLogs("lpexpert.analysis", level="INFO") as logged:
            self.assertEqual(run(self.job(agent)), 0)
        # Every call was made on the first branch: the second has the same code, so it shares.
        calls = len(agent.calls)
        self.assertGreater(calls, 1)
        spent = f"{calls} agent calls, {calls} turns, {calls} minutes"
        self.assertIn(
            f"INFO:lpexpert.analysis:b1: {spent}, {calls}.0M tokens in, {calls}k tokens out",
            logged.output,
        )

    def test_an_lpe_assessment_is_given_more_time_than_a_triage(self):
        agent = Scripted({"CVE-2026-5": answer("affected")}, linger=2)
        self.assertEqual(run(self.job(agent, timeout=1, lpe_timeout=30)), 6)
        five = self.assessment("5", "b1")
        self.assertEqual(five.findings.potential if five else None, "high")

    def test_an_answer_that_breaks_the_rules_is_refused(self):
        bare = json.dumps(asdict(Triage("affected", None, "high", "Here.", EVIDENCE)))
        agent = Scripted(
            {
                "CVE-2026-5": bare,
                "CVE-2026-6": answer("affected", "fixed"),
                "CVE-2026-7": "The branch looks affected.",
                "CVE-2026-8": json.dumps({"status": "maybe", "summary": "Hmm."}),
            }
        )
        self.assertEqual(run(self.job(agent)), 8)
        for number in "5678":
            for branch in ("b1", "b2"):
                with self.subTest(cve=number, branch=branch):
                    self.assertIsNone(self.store.verdict(f"CVE-2026-{number}", branch))


if __name__ == "__main__":
    unittest.main()
