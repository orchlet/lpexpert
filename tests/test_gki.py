import unittest

from lpexpert.gki import list_of, read
from lpexpert.store import Release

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

    def test_the_url_of_a_list_follows_from_the_branch_name(self):
        root = "https://source.android.com/static/docs/core/architecture/kernel/"
        self.assertEqual(list_of(FIRST), f"{root}gki-android16-6_12-release-builds.json")
        self.assertEqual(
            list_of("android17-6.18-2026-09"), f"{root}gki-android17-6_18-release-builds.json"
        )


if __name__ == "__main__":
    unittest.main()
