import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from lpexpert.store import (
    AFFECTED,
    NOT_AFFECTED,
    UNCERTAIN,
    Announcement,
    Evidence,
    Exploit,
    Fix,
    Judgment,
    LpeFindings,
    LpeRecord,
    Release,
    Status,
    Store,
    Triage,
    VerdictRecord,
)


def announcement(cve_id: str, digest: str = "digest-1") -> Announcement:
    return Announcement(
        id=cve_id,
        rejected=False,
        title=f"title of {cve_id}",
        description="what happens",
        fixes=(Fix("6.1", "aaa", "6.1.90", "bbb"),),
        files=("drivers/a.c",),
        message_id=f"<{cve_id}@gregkh>",
        date="2026-11-01",
        digest=digest,
    )


def triage(status: Status, note: str = "") -> Triage:
    reason = "fixed" if status == NOT_AFFECTED else None
    return Triage(
        status,
        reason,
        "high",
        f"{status} on the branch{note}",
        [Evidence("commit", "bbb", f"the fix{note}")],
    )


def verdict(cve_id: str, branch: str, status: Status, digest: str = "digest-1") -> VerdictRecord:
    affected = status == AFFECTED
    return VerdictRecord(
        cve_id=cve_id,
        branch=branch,
        triage=triage(status),
        revision="branch-r1",
        last_affected="branch-r1" if affected else None,
        fixed="branch-r2" if status == NOT_AFFECTED else None,
        decided_by="git",
        cve_digest=digest,
        session_id=None,
        created_at="2026-12-01T10:00:00+00:00",
    )


class StoreTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.store = Store(Path(directory.name) / "lpexpert.db")

    def test_a_file_written_under_another_schema_is_refused(self):
        self.store.sync_set("schema", "0")
        with self.assertRaisesRegex(RuntimeError, "schema version 0"):
            Store(self.store.path)

    def test_the_latest_announcement_of_a_cve_wins(self):
        first = announcement("CVE-2026-0001")
        second = replace(first, rejected=True, digest="digest-2")
        self.store.save_announcements([first, second])
        stored = self.store.announcement("CVE-2026-0001")
        self.assertEqual(stored, second)

    def test_a_verdict_holds_until_the_cve_record_changes(self):
        cve, other = announcement("CVE-2026-0001"), announcement("CVE-2026-0002")
        self.store.save_announcements([cve, other])
        record = verdict(cve.id, "branch-a", NOT_AFFECTED)
        also = verdict(other.id, "branch-a", AFFECTED)
        self.store.save_verdict(record)
        self.store.save_verdict(also)
        self.assertEqual(self.store.verdict(cve.id, "branch-a"), record)
        self.assertEqual(self.store.verdicts("branch-a"), {cve.id: record, other.id: also})
        self.assertEqual(self.store.verdicts("branch-b"), {})
        self.assertEqual(self.store.pending("branch-a"), [])
        self.assertEqual(self.store.pending("branch-b"), [cve, other])
        changed = announcement(cve.id, digest="digest-2")
        self.store.save_announcements([changed])
        self.assertEqual(self.store.verdict(cve.id, "branch-a"), None)
        self.assertEqual(self.store.verdicts("branch-a"), {other.id: also})
        self.assertEqual(self.store.pending("branch-a"), [changed])

    def test_a_judgment_belongs_to_one_release_and_falls_with_the_record_it_was_made_from(self):
        cve = announcement("CVE-2026-0001")
        self.store.save_announcements([cve])
        first = Judgment(cve.id, "branch-a", "branch-r1", triage(AFFECTED), cve.digest, "s", "t")
        second = Judgment(
            cve.id, "branch-a", "branch-r2", triage(NOT_AFFECTED), cve.digest, "s", "t"
        )
        self.store.save_judgment(first)
        self.store.save_judgment(second)
        self.assertEqual(
            self.store.judgments("branch-a"),
            {(cve.id, "branch-r1"): first, (cve.id, "branch-r2"): second},
        )
        self.store.save_judgment(replace(second, triage=triage(UNCERTAIN)))
        self.assertEqual(
            self.store.judgments("branch-a")[(cve.id, "branch-r2")].triage.status, "uncertain"
        )
        self.store.save_announcements([replace(cve, digest="digest-2")])
        self.assertEqual(self.store.judgments("branch-a"), {})

    def test_an_assessment_names_the_release_it_was_made_for(self):
        cve = announcement("CVE-2026-0001")
        self.store.save_announcements([cve])
        findings = LpeFindings("low", "hard to reach", "none", ["CFI"], [])
        first = LpeRecord(cve.id, "branch-a", "branch-r1", findings, None, "t1")
        self.store.save_lpe(first)
        self.assertEqual(self.store.lpes("branch-a"), {cve.id: first})
        self.assertEqual(self.store.lpe(cve.id, "branch-a"), first)
        self.assertEqual(self.store.lpe(cve.id, "branch-b"), None)
        moved = replace(first, revision="branch-r2")
        self.store.save_lpe(moved)
        self.assertEqual(self.store.lpes("branch-a"), {cve.id: moved})
        self.store.drop_lpe(cve.id, "branch-a")
        self.assertEqual(self.store.lpes("branch-a"), {})

    def test_an_affected_verdict_stays_open_until_it_has_an_assessment(self):
        first, second = announcement("CVE-2026-0001"), announcement("CVE-2026-0002", "digest-2")
        self.store.save_announcements([first, second])
        self.store.save_verdict(verdict(first.id, "branch-a", AFFECTED))
        self.store.save_verdict(verdict(second.id, "branch-a", UNCERTAIN))
        self.store.save_verdict(verdict(first.id, "branch-b", NOT_AFFECTED))
        self.assertEqual([cve.id for cve in self.store.unassessed("branch-a")], ["CVE-2026-0001"])
        self.store.save_lpe(
            LpeRecord(
                first.id,
                "branch-a",
                "branch-r1",
                LpeFindings("low", "hard to reach", "none", [], []),
                None,
                "t",
            )
        )
        self.assertEqual(self.store.unassessed("branch-a"), [])

    def test_a_cve_waits_for_an_exploit_until_one_was_tried_on_it(self):
        high, low = announcement("CVE-2026-0001"), announcement("CVE-2026-0002")
        self.store.save_announcements([high, low])
        for record in (high, low):
            self.store.save_verdict(verdict(record.id, "branch-a", AFFECTED))
        self.store.save_lpe(
            LpeRecord(
                high.id,
                "branch-a",
                "branch-r1",
                LpeFindings("high", "e", "none", [], []),
                None,
                "t",
            )
        )
        self.store.save_lpe(
            LpeRecord(
                low.id,
                "branch-a",
                "branch-r1",
                LpeFindings("low", "hard", "none", [], []),
                None,
                "t",
            )
        )
        self.assertEqual(self.store.awaiting_exploit("branch-a", ("high", "medium")), [high.id])
        self.assertEqual(
            self.store.awaiting_exploit("branch-a", ("low", "medium", "high")), [high.id, low.id]
        )
        tried = Exploit(
            high.id,
            "branch-a",
            "branch-r1",
            "failed",
            3,
            "none",
            3,
            "No way in.",
            "exploits/CVE-2026-1/branch-a/exploit",
            "exploits/CVE-2026-1/branch-a",
            (),
            "t",
        )
        self.store.save_exploit(tried)
        self.assertEqual(self.store.awaiting_exploit("branch-a", ("high", "medium")), [])
        self.assertEqual(self.store.exploits("branch-a"), {high.id: tried})
        self.assertEqual(self.store.exploits("branch-b"), {})
        proven = replace(
            tried, status="exploited", rounds=1, outcome="root", runs=5, ideas=("cross-cache.md",)
        )
        self.store.save_exploit(proven)
        self.assertEqual(self.store.exploits("branch-a"), {high.id: proven})
        # The same CVE tried on another kernel later: both are kept, the earlier first.
        later = replace(
            proven,
            branch="branch-b",
            revision="branch-b-r1",
            materials="exploits/CVE-2026-1/branch-b",
            created_at="u",
        )
        self.store.save_exploit(later)
        self.assertEqual(self.store.tried(high.id), [proven, later])
        self.assertEqual(self.store.tried(low.id), [])

    def test_rounds_are_counted_from_the_start_and_kept_as_they_come(self):
        cve = "CVE-2026-0001"
        started = self.store.start_round(cve, "branch-a", 1)
        self.assertEqual(
            (
                started.starts,
                started.closed,
                started.claimed,
                started.proved,
                started.runs,
                started.word,
            ),
            (1, False, None, None, 0, ""),
        )
        self.assertEqual(self.store.rounds(cve, "branch-a"), [started])
        done = replace(
            started,
            closed=True,
            claimed="root",
            proved="root",
            runs=4,
            word="It gets uid 0.",
            session_id="session-1",
            evaluated="success",
            verdict_note="Run 3 printed the root secret.",
        )
        self.store.save_round(done)
        self.store.start_round(cve, "branch-a", 2)
        # A round that starts over is counted, and what the earlier start left is forgotten.
        again = self.store.start_round(cve, "branch-a", 1)
        self.assertEqual(
            (again.starts, again.closed, again.claimed, again.runs), (2, False, None, 0)
        )
        self.assertEqual([round_.number for round_ in self.store.rounds(cve, "branch-a")], [1, 2])
        self.assertEqual(self.store.rounds(cve, "branch-b"), [])

    def test_releases_are_kept_per_branch_oldest_first_and_follow_the_list(self):
        second = Release("branch-a_r2", "2026-11-02", "a" * 40, 1002)
        tenth = Release("branch-a_r10", "2026-11-10", "b" * 40, 1010)
        eleventh = Release("branch-a_r11", "2026-11-11", "c" * 40, 1011)
        self.store.save_releases("branch-a", [tenth, second])
        self.assertEqual(self.store.releases("branch-a"), [second, tenth])
        self.store.save_releases("branch-a", [eleventh])
        self.assertEqual(self.store.releases("branch-a"), [eleventh])
        self.assertEqual(self.store.releases("branch-b"), [])

    def test_the_commits_that_name_a_commit_are_found_by_how_it_is_spelled(self):
        upstream = "aaaa111122223333" + "0" * 24
        rows = [(upstream, "b" * 40, True), (upstream, "c" * 40, False)]
        self.store.save_backports(rows)
        self.store.save_backports([("dddd0000", "e" * 40, True), rows[0]])
        self.assertEqual(self.store.namers("aaaa11112222"), rows)
        self.assertEqual(self.store.namers("ffff"), [])
        self.assertEqual(self.store.backports(), [*rows, ("dddd0000", "e" * 40, True)])
        self.store.save_announcements([announcement("CVE-2026-0001")])
        self.assertEqual(
            self.store.watched(),
            {"b" * 40, "c" * 40, "e" * 40, upstream, "aaa", "bbb"},
        )

    def test_the_report_lists_affected_and_uncertain_cves_with_the_lpe_result(self):
        first, second, third = (announcement(f"CVE-2026-{number:04d}") for number in (1, 2, 3))
        self.store.save_announcements([first, second, third])
        self.store.save_verdict(verdict(first.id, "branch-a", AFFECTED))
        self.store.save_verdict(verdict(first.id, "branch-b", AFFECTED))
        self.store.save_verdict(verdict(second.id, "branch-a", AFFECTED))
        self.store.save_verdict(verdict(third.id, "branch-a", NOT_AFFECTED))
        self.store.save_verdict(verdict(third.id, "branch-b", UNCERTAIN))
        self.store.save_lpe(
            LpeRecord(
                first.id,
                "branch-a",
                "branch-r1",
                LpeFindings("low", "hard to reach", "none", ["CFI"], []),
                None,
                "t",
            )
        )
        branches = ["branch-a", "branch-b"]

        def listed() -> list[tuple[str, str, Status, str | None, str | None, str | None]]:
            return [
                (
                    row.cve_id,
                    row.branch,
                    row.status,
                    row.potential,
                    row.last_affected,
                    row.fixed,
                )
                for row in self.store.attention(branches)
            ]

        self.assertEqual(
            listed(),
            [
                ("CVE-2026-0001", "branch-a", AFFECTED, "low", "branch-r1", None),
                ("CVE-2026-0001", "branch-b", AFFECTED, None, "branch-r1", None),
                ("CVE-2026-0002", "branch-a", AFFECTED, None, "branch-r1", None),
                ("CVE-2026-0003", "branch-b", UNCERTAIN, None, None, None),
            ],
        )
        self.assertEqual(
            self.store.counts(branches),
            {
                ("branch-a", AFFECTED): 2,
                ("branch-a", NOT_AFFECTED): 1,
                ("branch-b", AFFECTED): 1,
                ("branch-b", UNCERTAIN): 1,
            },
        )
        self.store.save_announcements([replace(first, rejected=True, digest="digest-9")])
        self.assertEqual([cve_id for cve_id, *_ in listed()], ["CVE-2026-0002", "CVE-2026-0003"])
        self.assertEqual(self.store.assigned(), 2)
