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
    Fix,
    LpeFindings,
    LpeRecord,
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


def verdict(cve_id: str, branch: str, status: Status, digest: str = "digest-1") -> VerdictRecord:
    reason = "fixed" if status == NOT_AFFECTED else None
    return VerdictRecord(
        cve_id=cve_id,
        branch=branch,
        triage=Triage(
            status, reason, "high", f"{status} on {branch}", [Evidence("commit", "bbb", "the fix")]
        ),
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
        cve = announcement("CVE-2026-0001")
        self.store.save_announcements([cve])
        self.store.save_verdict(verdict(cve.id, "branch-a", NOT_AFFECTED))
        self.assertEqual(self.store.pending("branch-a"), [])
        self.assertEqual(self.store.pending("branch-b"), [cve])
        changed = announcement(cve.id, digest="digest-2")
        self.store.save_announcements([changed])
        self.assertEqual(self.store.pending("branch-a"), [changed])
        self.assertEqual(self.store.unsettled("branch-a"), [])

    def test_affected_and_uncertain_verdicts_stay_open_to_new_commits(self):
        self.store.save_announcements(
            [announcement("CVE-2026-0001"), announcement("CVE-2026-0002")]
        )
        self.store.save_verdict(verdict("CVE-2026-0001", "branch-a", AFFECTED))
        self.store.save_verdict(verdict("CVE-2026-0002", "branch-a", UNCERTAIN))
        self.store.save_verdict(verdict("CVE-2026-0002", "branch-b", NOT_AFFECTED))
        self.assertEqual(
            [cve.id for cve in self.store.unsettled("branch-a")], ["CVE-2026-0001", "CVE-2026-0002"]
        )
        self.assertEqual(self.store.unsettled("branch-b"), [])
        self.assertEqual(len(self.store.pending("branch-a")), 0)

    def test_a_new_verdict_drops_the_lpe_assessment_of_the_old_one(self):
        cve = announcement("CVE-2026-0001")
        self.store.save_announcements([cve])
        self.store.save_verdict(verdict(cve.id, "branch-a", AFFECTED))
        self.store.save_lpe(
            LpeRecord(
                cve.id, "branch-a", LpeFindings("low", "hard to reach", "none", [], []), None, "t1"
            )
        )
        self.assertEqual([row.potential for row in self.store.attention(["branch-a"])], ["low"])
        self.store.save_verdict(verdict(cve.id, "branch-a", AFFECTED))
        self.assertEqual([row.potential for row in self.store.attention(["branch-a"])], [None])

    def test_an_affected_verdict_stays_open_until_it_has_an_assessment(self):
        first, second = announcement("CVE-2026-0001"), announcement("CVE-2026-0002", "digest-2")
        self.store.save_announcements([first, second])
        self.store.save_verdict(verdict(first.id, "branch-a", AFFECTED))
        self.store.save_verdict(verdict(second.id, "branch-a", UNCERTAIN))
        self.store.save_verdict(verdict(first.id, "branch-b", NOT_AFFECTED))
        self.assertEqual([cve.id for cve in self.store.unassessed("branch-a")], ["CVE-2026-0001"])
        self.store.save_lpe(
            LpeRecord(
                first.id, "branch-a", LpeFindings("low", "hard to reach", "none", [], []), None, "t"
            )
        )
        self.assertEqual(self.store.unassessed("branch-a"), [])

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
                LpeFindings("low", "hard to reach", "none", ["CFI"], []),
                None,
                "t",
            )
        )
        branches = ["branch-a", "branch-b"]

        def listed() -> list[tuple[str, str, Status, str | None]]:
            return [
                (row.cve_id, row.branch, row.status, row.potential)
                for row in self.store.attention(branches)
            ]

        self.assertEqual(
            listed(),
            [
                ("CVE-2026-0001", "branch-a", AFFECTED, "low"),
                ("CVE-2026-0001", "branch-b", AFFECTED, None),
                ("CVE-2026-0002", "branch-a", AFFECTED, None),
                ("CVE-2026-0003", "branch-b", UNCERTAIN, None),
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
