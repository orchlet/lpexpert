import tempfile
from email.message import Message
from io import BytesIO
import unittest
import urllib.request
from unittest import mock
from pathlib import Path
from urllib.error import HTTPError

from lpexpert.gki import artifact, artifact_url, download, list_of, read
from lpexpert.store import Release

FIXTURES = Path(__file__).parent / "fixtures"

LIST = """{
  "name": "android16-6.12",
  "branches": [
    {
      "name": "android16-6.12-2025-09",
      "kernel_version": "6.12.38",
      "releases": [
        {"tag": "android16-6.12-2025-09_r2", "date": "2025-09-24", "sha1": "bbbb", "kernel_bid": "13545563"},
        {"tag": "android16-6.12-2025-09_r10", "date": "2025-10-15", "sha1": "cccc", "kernel_bid": "13746666"},
        {"tag": "android16-6.12-2025-09_r1", "date": "2025-09-09", "sha1": "aaaa", "kernel_bid": "13421160"}
      ]
    },
    {"name": "android16-6.12-2026-09", "kernel_version": "6.12.92", "releases": []}
  ]
}"""
PAGE = f"""<!doctype html>
<html lang="en" dir="ltr">
  <head><title>android16-6.12 release builds</title></head>
  <body>
    <p>You can find the JSON formatted release build data below.</p>
    <devsite-code><pre class="devsite-click-to-copy" translate="no" dir="ltr"><code translate="no" dir="ltr">
{LIST}
    </code></pre></devsite-code>
  </body>
</html>
"""
FIRST = "android16-6.12-2025-09"


class GkiTests(unittest.TestCase):
    def test_a_list_names_each_branch_with_its_releases_oldest_first(self):
        self.assertEqual(
            read(LIST),
            {
                FIRST: [
                    Release(f"{FIRST}_r1", "2025-09-09", "aaaa", 13421160),
                    Release(f"{FIRST}_r2", "2025-09-24", "bbbb", 13545563),
                    Release(f"{FIRST}_r10", "2025-10-15", "cccc", 13746666),
                ],
                "android16-6.12-2026-09": [],
            },
        )

    def test_a_list_the_site_wraps_in_its_page_reads_the_same(self):
        self.assertEqual(read(PAGE), read(LIST))

    def test_a_release_listed_under_another_branchs_name_is_refused(self):
        misplaced = LIST.replace('"android16-6.12-2025-09_r2"', '"android16-6.12-2026-09_r2"')
        with self.assertRaisesRegex(AssertionError, "android16-6.12-2026-09_r2 in"):
            read(misplaced)

    def test_the_page_of_an_artifact_says_where_the_artifact_is(self):
        page = f"file://{FIXTURES}/build_artifact.html"
        url = artifact_url(17084295, "kernel_aarch64", "System.map", viewer=page)
        self.assertTrue(
            url.startswith(
                "https://storage.googleapis.com/android-build/builds/aosp_kernel-common-"
            )
        )
        self.assertIn("/17084295/", url)
        self.assertTrue(url.endswith("&Signature=trimmed%3D"))
        with self.assertRaises(AssertionError):
            artifact_url(17084294, "kernel_aarch64", "System.map", viewer=page)
        with self.assertRaisesRegex(LookupError, "17084295 of kernel_aarch64 has no artifact"):
            artifact_url(
                17084295,
                "kernel_aarch64",
                "System.map",
                viewer=f"file://{FIXTURES}/build_artifact_missing.html",
            )

    def test_a_page_the_site_answers_503_is_asked_for_again(self):
        page = f"file://{FIXTURES}/build_artifact.html"
        open_ = urllib.request.urlopen
        asked = 0

        def flaky(url: str, timeout: int) -> object:
            nonlocal asked
            asked += 1
            if asked == 1:
                refused = HTTPError(url, 503, "Service Unavailable", Message(), BytesIO())
                self.addCleanup(refused.close)
                raise refused
            return open_(url, timeout=timeout)

        with (
            mock.patch("lpexpert.gki.urllib.request.urlopen", side_effect=flaky),
            mock.patch("lpexpert.gki.time.sleep"),
        ):
            url = artifact_url(17084295, "kernel_aarch64", "System.map", viewer=page)
        self.assertIn("/17084295/", url)
        self.assertEqual(asked, 2)

    def test_an_artifact_that_is_there_is_not_fetched_and_a_failed_download_leaves_nothing(self):
        with (
            tempfile.TemporaryDirectory() as directory,
            mock.patch("lpexpert.gki.artifact_url", side_effect=AssertionError("fetched")),
        ):
            root = Path(directory)
            build = root / "build"
            build.mkdir()
            (build / "System.map").write_text("addresses\n")
            gki = root / "gki"
            (gki / "sub").mkdir(parents=True)
            kept = gki / "sub" / "System.map"
            kept.write_text("addresses\n")
            self.assertEqual(artifact(17084295, "kernel_aarch64", "sub/System.map", gki), kept)
            with self.assertRaises(OSError):
                download(f"file://{build}/vmlinux", gki / "sub" / "vmlinux")
            self.assertEqual([path.name for path in (gki / "sub").iterdir()], ["System.map"])

    def test_the_url_of_a_list_follows_from_the_branch_name(self):
        root = "https://source.android.com/static/docs/core/architecture/kernel/"
        self.assertEqual(list_of(FIRST), f"{root}gki-android16-6_12-release-builds.json")
        self.assertEqual(
            list_of("android17-6.18-2026-09"), f"{root}gki-android17-6_18-release-builds.json"
        )


if __name__ == "__main__":
    unittest.main()
