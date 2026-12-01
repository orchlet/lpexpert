import tempfile
import unittest
from pathlib import Path

from lpexpert.lore import LoreSettings, parse_announcement, sync
from lpexpert.store import Fix, Store
from repos import commit, posts, repository, run

FIXTURES = Path(__file__).parent / "fixtures"


def fixture(name: str) -> bytes:
    return (FIXTURES / f"{name}.eml").read_bytes()


class ParseAnnouncementTests(unittest.TestCase):
    def test_modern_announcement(self):
        record = parse_announcement(fixture("modern"))
        assert record is not None
        self.assertEqual(record.id, "CVE-2024-53240")
        self.assertFalse(record.rejected)
        self.assertEqual(record.title, "xen/netfront: fix crash when removing device")
        self.assertTrue(record.description.startswith("When removing a netfront device"))
        self.assertTrue(record.description.endswith("This is XSA-465 / CVE-2024-53240."))
        self.assertEqual(len(record.fixes), 9)
        self.assertEqual(
            record.fixes[0],
            Fix(
                "5.4.227",
                "ed773dd798bf720756d20021b8d8a4a3d7184bda",
                "5.4.288",
                "20f7f0cf7af5d81b218202ef504223af84b16a8f",
            ),
        )
        self.assertEqual(record.files, ("drivers/net/xen-netfront.c",))
        self.assertEqual(record.date, "2024-12-24")

    def test_the_first_announcements_had_abbreviated_commits_and_no_lead_in(self):
        record = parse_announcement(fixture("early_short_hashes"))
        assert record is not None
        self.assertEqual(record.fixes[0], Fix("6.5", "f6c383b8c31a", "6.5.4", "e3213ff99a35"))
        self.assertTrue(record.description.startswith("New elements in this transaction"))

    def test_fixes_without_an_introduction_still_count(self):
        record = parse_announcement(fixture("fixed_only"))
        assert record is not None
        self.assertEqual([fix.introduced_version for fix in record.fixes], [None, None])
        self.assertEqual(record.fixes[0].fixed_commit, "17a0f64cc02d")

    def test_transfer_encodings_are_decoded(self):
        record = parse_announcement(fixture("quoted_printable"))
        assert record is not None
        self.assertNotIn("=3D", record.description)
        self.assertTrue(record.description.endswith("ca419f407b43cc89942ebc297c7a63d94abbcae4)"))

    def test_a_severity_section_stays_with_the_description(self):
        record = parse_announcement(fixture("severity"))
        assert record is not None
        self.assertIn("CVSS:3.1/AV:L/AC:L/PR:N/UI:N/S:C/C:H/I:H/A:H", record.description)

    def test_a_rejection_closes_the_cve(self):
        record = parse_announcement(fixture("rejected"))
        assert record is not None
        self.assertTrue(record.rejected)
        self.assertEqual((record.description, record.fixes, record.files), ("", (), ()))

    def test_mail_that_announces_nothing_is_ignored(self):
        mail = b"From: someone@example.org\nSubject: Test list delivery\n\nNothing here.\n"
        self.assertIsNone(parse_announcement(mail))


class SyncTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.list = repository(root / "list")
        self.mirror = root / "mirror" / "lore.git"
        self.store = Store(root / "lpexpert.db")
        self.settings = LoreSettings(url=str(self.list))

    def post(self, subject: str, date: str) -> str:
        mail = (
            "From: Linux Kernel CVE team <cve@kernel.org>\n"
            f"Date: {date}\nSubject: {subject}\nMessage-ID: <{date}@gregkh>\n\nBody.\n"
        )
        (self.list / "m").write_text(mail)
        return commit(self.list, subject)

    def test_new_messages_are_loaded_once(self):
        self.post("Test list delivery", "Thu, 18 Jan 2024 16:07:33 +0000")
        self.post("CVE-2026-0001: driver: fix a bug", "Fri, 19 Jan 2024 16:07:33 +0000")
        self.post("CVE-2026-0002: driver: fix another", "Sat, 20 Jan 2024 16:07:33 +0000")
        self.assertEqual(sync(self.mirror, self.settings, self.store), 2)
        self.assertEqual(
            [cve.id for cve in self.store.pending("any-branch")],
            ["CVE-2026-0002", "CVE-2026-0001"],
        )
        self.post("REJECTED: CVE-2026-0001: driver: fix a bug", "Sun, 21 Jan 2024 16:07:33 +0000")
        self.assertEqual(sync(self.mirror, self.settings, self.store), 1)
        first = self.store.announcement("CVE-2026-0001")
        assert first is not None
        self.assertTrue(first.rejected)
        self.assertEqual(sync(self.mirror, self.settings, self.store), 0)

    def test_a_rewritten_archive_is_reloaded_in_full(self):
        first = self.post("CVE-2026-0001: driver: fix a bug", "Thu, 18 Jan 2024 16:07:33 +0000")
        self.post("CVE-2026-0002: driver: fix another", "Fri, 19 Jan 2024 16:07:33 +0000")
        self.assertEqual(sync(self.mirror, self.settings, self.store), 2)
        run(self.list, "reset", "-q", "--hard", first)
        self.post("CVE-2026-0003: driver: fix a third", "Sat, 20 Jan 2024 16:07:33 +0000")
        self.assertEqual(sync(self.mirror, self.settings, self.store), 2)
        self.assertIsNotNone(self.store.announcement("CVE-2026-0003"))

    def test_every_message_of_the_mirror_is_read(self):
        subjects = [f"CVE-2026-{number:04d}: driver: bug {number}" for number in range(1, 12)]
        mail = "Date: Mon, 02 Feb 2026 10:00:00 +0000\nSubject: {}\n\nBody.\n"
        posts(self.list, [mail.format(subject) for subject in subjects])
        self.assertEqual(sync(self.mirror, self.settings, self.store), len(subjects))
        self.assertEqual(len(self.store.pending("any-branch")), len(subjects))
