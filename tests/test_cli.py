import contextlib
import io
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from lpexpert.cli import main
from lpexpert.store import (
    AFFECTED,
    Announcement,
    Evidence,
    LpeFindings,
    LpeRecord,
    Potential,
    Store,
    Triage,
    VerdictRecord,
)

CODE = Evidence("code", "net/a.c:12", "the missing check")
BUILT = Evidence("config", "CONFIG_NET", "y")
AFFECTED_HERE = Triage(AFFECTED, None, "high", "The branch has the bug.", [CODE, BUILT])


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
        self.store.save_announcements(
            [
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
        )
        self.config = str(self.root / "lpexpert.toml")

    def verdict(self, cve: str, branch: str, triage: Triage, by: str = "agent") -> None:
        self.store.save_verdict(
            VerdictRecord(cve, branch, triage, by, f"digest-{cve[-1]}", "session-1", "t")
        )

    def assessment(self, cve: str, branch: str, potential: Potential) -> None:
        findings = LpeFindings(potential, "An app can reach it.", "none", ["CFI"], [CODE])
        self.store.save_lpe(LpeRecord(cve, branch, findings, "session-2", "t"))

    def test_report_lists_affected_cves_with_the_most_lpe_potential_first(self):
        self.verdict("CVE-2026-1", "b1", AFFECTED_HERE)
        self.assessment("CVE-2026-1", "b1", "low")
        self.verdict(
            "CVE-2026-1", "b2", replace(AFFECTED_HERE, summary="Same bug [with brackets].")
        )
        self.assessment("CVE-2026-1", "b2", "high")
        self.verdict("CVE-2026-2", "b1", AFFECTED_HERE)
        text = output("-c", self.config, "report")
        self.assertIn("b1: 2 affected (1 low, 1 not assessed)", text)
        self.assertIn("b2: 1 affected (1 high)", text)
        self.assertLess(text.index(" high "), text.index(" low "))
        self.assertIn("[with brackets]", text)

    def test_report_can_narrow_the_rows_and_print_them_as_json(self):
        self.verdict("CVE-2026-1", "b1", AFFECTED_HERE)
        self.assessment("CVE-2026-1", "b1", "high")
        self.verdict("CVE-2026-1", "b2", AFFECTED_HERE)
        self.verdict("CVE-2026-2", "b1", AFFECTED_HERE)
        rows = json.loads(output("-c", self.config, "report", "--json", "--branch", "b2"))
        self.assertEqual(
            [(row["cve_id"], row["branch"], row["potential"]) for row in rows],
            [("CVE-2026-1", "b2", None)],
        )
        rows = json.loads(output("-c", self.config, "report", "--json", "--potential", "high"))
        self.assertEqual([row["cve_id"] for row in rows], ["CVE-2026-1"])
        text = output("-c", self.config, "report", "--limit", "1")
        self.assertIn("CVE-2026-1", text)
        self.assertIn("2 more; raise --limit to see them", text)

    def test_show_prints_each_verdict_with_its_grounds_and_assessment(self):
        self.verdict("CVE-2026-1", "b1", AFFECTED_HERE)
        self.assessment("CVE-2026-1", "b1", "high")
        self.verdict("CVE-2026-1", "b2", AFFECTED_HERE, by="agent on b1")
        self.verdict("CVE-2026-2", "b1", Triage("not_affected", "fixed", "high", "Fixed.", [CODE]))
        text = output("-c", self.config, "show", "CVE-2026-1")
        self.assertIn("CVE-2026-1: net: a bug", text)
        self.assertIn("Affected files: net/a.c", text)
        self.assertIn("Fix a bug [with brackets].", text)
        self.assertIn("\nb1\n  affected: high confidence, by agent on t", text)
        self.assertIn("  The branch has the bug.", text)
        self.assertIn("  - net/a.c:12: the missing check", text)
        self.assertIn("  - CONFIG_NET: y", text)
        self.assertIn("  Session session-1", text)
        self.assertIn("  LPE potential high: An app can reach it.", text)
        self.assertIn("  Preconditions: none", text)
        self.assertIn("  - Mitigation: CFI", text)
        self.assertIn("\nb2\n  affected: high confidence, by agent on b1 on t", text)
        self.assertNotIn("LPE potential", text.split("\nb2\n")[1])
        text = output("-c", self.config, "show", "CVE-2026-2", "--branch", "b2")
        self.assertIn("b2\n  No verdict yet.", text)
        self.assertNotIn("b1", text)


if __name__ == "__main__":
    unittest.main()
