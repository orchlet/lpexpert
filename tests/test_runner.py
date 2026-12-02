import tempfile
import unittest
import zipfile
from pathlib import Path

from lpexpert.archives import unzip
from lpexpert.runner import APP, LIBRARY, MANIFEST, OUTPUT, PACKAGE


class RunnerTests(unittest.TestCase):
    def test_an_sdk_archive_is_unpacked_without_its_top_folder_and_with_its_executable_bits(
        self,
    ):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            archive = root / "tools.zip"
            with zipfile.ZipFile(archive, "w") as zipped:
                for name, mode, content in (
                    ("android-15/aapt2", 0o755, "#!/bin/sh\n"),
                    ("android-15/lib/apksigner.jar", 0o644, "jar"),
                ):
                    member = zipfile.ZipInfo(name)
                    member.external_attr = mode << 16
                    zipped.writestr(member, content)
                zipped.writestr("android-15/", "")
            unzip(archive, root / "sdk")
            files = sorted(
                str(found.relative_to(root / "sdk"))
                for found in (root / "sdk").rglob("*")
                if found.is_file()
            )
            self.assertEqual(files, ["aapt2", "lib/apksigner.jar"])
            self.assertEqual((root / "sdk" / "aapt2").stat().st_mode & 0o777, 0o755)
            self.assertEqual((root / "sdk" / "lib" / "apksigner.jar").stat().st_mode & 0o777, 0o644)

    def test_the_app_has_no_permissions_and_starts_the_library_it_ships(self):
        self.assertNotIn("uses-permission", MANIFEST)
        self.assertIn(f'package="{PACKAGE}"', MANIFEST)
        self.assertIn('android:extractNativeLibs="true"', MANIFEST)
        self.assertIn(f'nativeLibraryDir, "{LIBRARY}"', APP)
        self.assertIn('new File(getFilesDir(), "output.txt")', APP)
        # A line of Java ends with the note that the exploit's output was cut off.
        self.assertIn('are kept))\\n").getBytes());', APP)
        self.assertEqual(OUTPUT, f"/data/user/0/{PACKAGE}/files/output.txt")


if __name__ == "__main__":
    unittest.main()
