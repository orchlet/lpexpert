import json
import tempfile
import unittest
from dataclasses import asdict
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
    triage_prompt,
    prepare,
    run,
    series,
)
from lpexpert.kernel import KernelSettings, KernelTrees
from lpexpert.store import (
    AFFECTED,
    Announcement,
    Evidence,
    Fix,
    LpeFindings,
    LpeRecord,
    Reason,
    Status,
    Store,
    Triage,
    VerdictRecord,
)
from repos import ack_like, commit, release_lists, run as git_run

NOWHERE = "0" * 40
LATER = Fix("6.9", "d" * 40, "6.9.1", "e" * 40)
EVIDENCE = [Evidence("code", "a.c:1", "the bug")]
BUILT = [Evidence("config", "CONFIG_A", "y")]
LPE = json.dumps(asdict(LpeFindings("high", "An app can reach it.", "none", ["CFI"], EVIDENCE)))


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
    """Answers each CVE from a table; ``!`` in front of an answer raises instead."""

    def __init__(self, answers: dict[str, str]) -> None:
        self.answers = answers
        self.calls: list[tuple[str, str]] = []

    async def run_turn(
        self, request: AgentRequest, emit: Emit, cancellation: CancellationToken
    ) -> AgentReply:
        cve_id = next(
            line.partition(":")[0]
            for line in request.prompt.splitlines()
            if line.startswith("CVE-")
        )
        stage = "lpe" if request.task_id.endswith(":lpe") else "triage"
        self.calls.append((stage, cve_id))
        text = LPE if stage == "lpe" else self.answers[cve_id]
        if text.startswith("!"):
            raise RuntimeError(text[1:])
        return AgentReply(text, session_id=f"{stage}-{cve_id}")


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


class PrepareTests(HistoryCase):
    def setUp(self):
        super().setUp()
        fix, followup, root = (self.hashes[name] for name in ("fix", "followup", "root"))
        self.store.save_announcements(
            [
                cve("1", (Fix("5.15", NOWHERE, "6.1.5", fix),), ("a.c",)),
                cve(
                    "2",
                    (Fix("5.15", NOWHERE, "6.1.5", fix), Fix("5.15", NOWHERE, "6.1.5", followup)),
                    ("a.c",),
                ),
                cve("3", (Fix(None, None, "5.10.209", root),), ("a.c",)),
                cve("4", (LATER,), ("drivers/new/thing.c",)),
                cve("5", (LATER,), ("a.c",), "2026-11-03"),
                cve("6", (Fix("6.9", followup, "6.9.1", "e" * 40),), ("drivers/new/thing.c",)),
                cve("7", (), ("a.c",), "2026-11-02"),
            ]
        )

    def outcome(self, number: str, branch: str) -> tuple[Status, str, str]:
        verdict = self.store.verdict(f"CVE-2026-{number}", branch)
        assert verdict is not None, f"CVE-2026-{number} has no verdict on {branch}"
        assert verdict.triage.reason is not None
        return verdict.triage.status, verdict.triage.reason, verdict.decided_by

    def test_the_history_settles_whole_fixes_and_later_introductions_without_an_agent(self):
        self.assertEqual(self.ids(prepare(self.trees, "b1", self.store)), ["5", "7", "6"])
        self.assertEqual(self.ids(prepare(self.trees, "b2", self.store)), ["5", "7", "2", "6"])
        for branch, fixed in (("b1", "123"), ("b2", "13")):
            for number in fixed:
                with self.subTest(branch=branch, cve=number):
                    self.assertEqual(self.outcome(number, branch), ("not_affected", "fixed", "git"))
            self.assertEqual(self.outcome("4", branch), ("not_affected", "not_introduced", "git"))
            self.assertIsNone(self.store.verdict("CVE-2026-5", branch))
        backport = self.store.verdict("CVE-2026-1", "b2")
        assert backport is not None
        self.assertEqual(
            backport.triage.evidence,
            [Evidence("commit", self.hashes["backport"], "the fix of 6.1.5")],
        )

    def test_at_most_limit_cves_per_branch_go_to_the_agent(self):
        self.assertEqual(self.ids(prepare(self.trees, "b1", self.store, limit=1)), ["5"])
        self.assertEqual(self.ids(prepare(self.trees, "b1", self.store, limit=2)), ["5", "7"])

    def test_named_cves_alone_are_analyzed_whatever_verdict_they_have(self):
        first = prepare(self.trees, "b1", self.store)[0]
        self.assertEqual(first.cve.id, "CVE-2026-5")
        record = VerdictRecord(
            first.cve.id,
            "b1",
            Triage(AFFECTED, None, "high", "Here.", EVIDENCE + BUILT),
            "agent",
            first.cve.digest,
            "s",
            "t",
        )
        self.store.save_verdict(record)
        self.store.save_lpe(
            LpeRecord(
                first.cve.id,
                "b1",
                LpeFindings("high", "Reachable.", "none", [], EVIDENCE),
                "s",
                "t",
            )
        )
        self.assertEqual(self.ids(prepare(self.trees, "b1", self.store)), ["7", "6"])
        named = prepare(self.trees, "b1", self.store, ["CVE-2026-5", "CVE-2026-1"])
        self.assertEqual(self.ids(named), ["5"])

    def test_a_fix_that_lands_later_settles_an_affected_verdict(self):
        first = prepare(self.trees, "b1", self.store)[0]
        record = VerdictRecord(
            first.cve.id,
            "b1",
            Triage(AFFECTED, None, "high", "Here.", EVIDENCE + BUILT),
            "agent",
            first.cve.digest,
            "s",
            "t",
        )
        self.store.save_verdict(record)
        self.store.save_lpe(
            LpeRecord(
                first.cve.id,
                "b1",
                LpeFindings("high", "Reachable.", "none", [], EVIDENCE),
                "s",
                "t",
            )
        )
        commit(self.source, f"net: backport the fix\n\ncommit {'e' * 40} upstream.\n")
        self.trees.update()
        self.assertEqual(self.ids(prepare(self.trees, "b1", self.store, ["CVE-2026-5"])), [])
        self.assertEqual(self.outcome("5", "b1"), ("not_affected", "fixed", "git"))
        self.assertIsNone(self.store.lpe("CVE-2026-5", "b1"))


class InheritTests(HistoryCase):
    def setUp(self):
        super().setUp()
        self.store.save_announcements(
            [
                cve("1", (LATER,), ("a.c",)),
                cve("2", (LATER,), ("Makefile",)),
                cve("3", (LATER,), ("a.c",)),
                cve("4", (LATER,), ("a.c",)),
                cve("5", (LATER,), ("a.c",)),
            ]
        )

    def decided(self, number: str) -> tuple[Status, str, str | None]:
        verdict = self.store.verdict(f"CVE-2026-{number}", "b2")
        assert verdict is not None, f"CVE-2026-{number} on b2"
        return verdict.triage.status, verdict.decided_by, verdict.session_id

    def verdict_on_b1(self, number: str, evidence: list[Evidence]) -> None:
        record = self.store.announcement(f"CVE-2026-{number}")
        assert record is not None
        self.store.save_verdict(
            VerdictRecord(
                record.id,
                "b1",
                Triage(AFFECTED, None, "high", "Here.", evidence),
                "agent",
                record.digest,
                "session",
                "t",
            )
        )
        self.store.save_lpe(
            LpeRecord(
                record.id,
                "b1",
                LpeFindings("high", "Reachable.", "none", [], evidence),
                "session",
                "t",
            )
        )

    def test_a_verdict_holds_for_a_branch_with_the_same_code_and_cited_configuration(self):
        self.verdict_on_b1("1", EVIDENCE + BUILT)
        self.verdict_on_b1("2", EVIDENCE + BUILT)
        self.verdict_on_b1("3", [Evidence("commit", "abc", "the fix is not here"), *BUILT])
        self.verdict_on_b1("4", EVIDENCE + [Evidence("config", "CONFIG_D", "y")])
        self.verdict_on_b1("5", [Evidence("commit", "e" * 40, "the fix is not here"), *BUILT])
        self.assertEqual(self.ids(prepare(self.trees, "b2", self.store)), ["2", "3", "4"])
        verdict = self.store.verdict("CVE-2026-1", "b2")
        assert verdict is not None
        self.assertEqual(
            (verdict.triage.status, verdict.decided_by, verdict.session_id),
            ("affected", "agent on b1", "session"),
        )
        lpe = self.store.lpe("CVE-2026-1", "b2")
        assert lpe is not None
        self.assertEqual((lpe.findings.potential, lpe.session_id), ("high", "session"))
        self.assertEqual(self.decided("5"), ("affected", "agent on b1", "session"))
        for number in "234":
            with self.subTest(cve=number):
                self.assertIsNone(self.store.verdict(f"CVE-2026-{number}", "b2"))


class PromptTests(HistoryCase):
    def test_the_agent_is_told_what_is_known_already(self):
        fix, followup = self.hashes["fix"], self.hashes["followup"]
        citer = git_run(self.source, "rev-parse", "b2~1").strip()
        fixes = (Fix("5.15", NOWHERE, "6.1.5", fix), Fix("5.15", NOWHERE, "6.1.5", followup))
        self.store.save_announcements(
            [cve("2", fixes, ("a.c",)), cve("6", (LATER,), ("a.c",), "2026-11-05")]
        )
        newer, older = prepare(self.trees, "b2", self.store)
        self.assertEqual(newer.cve.id, "CVE-2026-6")
        prompt = triage_prompt(older)
        for text in (
            "CVE-2026-2: net: bug 2",
            "ACK branch b2, which is Linux 6.2",
            "arch/arm64/configs/gki_defconfig",
            "a.c: present",
            f"{fix}: in this branch as {self.hashes['backport']}",
            f"{followup}: not in this branch, but {citer} cites it",
        ):
            with self.subTest(text=text):
                self.assertIn(text, prompt)
        self.assertNotIn("later than this branch's", prompt)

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
        self.store.save_announcements([cve(number, (LATER,), ("a.c",)) for number in "5678"])

    def job(self, backend: AgentBackend, limit: int | None = None) -> Job:
        settings = AnalysisSettings(concurrency=2, attempts=1, timeout=30)
        return Job(
            analysis=settings,
            backend=lambda worktree: backend,
            runs=self.root / "runs",
            store=self.store,
            trees=self.trees,
            limit=limit,
        )

    def test_an_affected_verdict_without_an_assessment_gets_one_on_the_next_run(self):
        for number in ("5", "6"):
            record = self.store.announcement(f"CVE-2026-{number}")
            assert record is not None
            self.store.save_verdict(
                VerdictRecord(
                    record.id,
                    "b1",
                    Triage(AFFECTED, None, "high", "Here.", EVIDENCE + BUILT),
                    "agent",
                    record.digest,
                    "triage-session",
                    "t",
                )
            )
        agent = Scripted({f"CVE-2026-{number}": answer("uncertain") for number in "5678"})
        self.assertEqual(run(self.job(agent, limit=1)), 0)
        self.assertEqual(sorted(agent.calls), [("lpe", "CVE-2026-5"), ("triage", "CVE-2026-7")])
        for branch in ("b1", "b2"):
            lpe = self.store.lpe("CVE-2026-5", branch)
            assert lpe is not None
            self.assertEqual(lpe.session_id, "lpe-CVE-2026-5")
            self.assertIsNone(self.store.lpe("CVE-2026-6", branch))

        agent.calls.clear()
        self.assertEqual(run(self.job(agent, limit=1)), 0)
        self.assertEqual(sorted(agent.calls), [("lpe", "CVE-2026-6"), ("triage", "CVE-2026-8")])

    def decided(self, number: str, branch: str) -> tuple[Status, str, str | None]:
        verdict = self.store.verdict(f"CVE-2026-{number}", branch)
        assert verdict is not None, f"CVE-2026-{number} on {branch}"
        return verdict.triage.status, verdict.decided_by, verdict.session_id

    def test_agents_decide_the_rest_and_an_affected_branch_gets_an_lpe_assessment(self):
        agent = Scripted(
            {
                "CVE-2026-5": answer("affected"),
                "CVE-2026-6": f"```json\n{answer('not_affected', 'config_disabled')}\n```",
                "CVE-2026-7": "!the CLI died",
                "CVE-2026-8": answer("affected", "fixed"),
            }
        )
        self.assertEqual(run(self.job(agent)), 4)
        self.assertEqual(self.decided("5", "b1"), ("affected", "agent", "triage-CVE-2026-5"))
        lpe = self.store.lpe("CVE-2026-5", "b1")
        assert lpe is not None
        self.assertEqual((lpe.findings.potential, lpe.session_id), ("high", "lpe-CVE-2026-5"))
        self.assertEqual(self.decided("6", "b1"), ("not_affected", "agent", "triage-CVE-2026-6"))
        self.assertIsNone(self.store.lpe("CVE-2026-6", "b1"))
        for number in "78":
            for branch in ("b1", "b2"):
                self.assertIsNone(self.store.verdict(f"CVE-2026-{number}", branch))

        # The other branch has the same code and configuration, so it holds the same verdicts.
        self.assertEqual(self.decided("5", "b2"), ("affected", "agent on b1", "triage-CVE-2026-5"))
        self.assertEqual(
            self.decided("6", "b2"), ("not_affected", "agent on b1", "triage-CVE-2026-6")
        )
        self.assertEqual(agent.calls.count(("triage", "CVE-2026-5")), 1)

        agent.calls.clear()
        agent.answers["CVE-2026-7"] = answer("uncertain")
        agent.answers["CVE-2026-8"] = answer("not_affected", "other")
        self.assertEqual(run(self.job(agent)), 0)
        self.assertEqual(sorted(agent.calls), [("triage", "CVE-2026-7"), ("triage", "CVE-2026-8")])
        self.assertEqual(
            self.decided("8", "b2"), ("not_affected", "agent on b1", "triage-CVE-2026-8")
        )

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
