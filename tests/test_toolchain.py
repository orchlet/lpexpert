import hashlib
import json
import signal
import stat
import subprocess
import sys
import tempfile
import unittest
import zipfile
from collections.abc import Sequence
from pathlib import Path
from unittest.mock import patch

from lpexpert import toolchain
from lpexpert.toolchain import API, FLAGS, INSIDE, Toolchain


def archive(root: Path, link: str | None = f"aarch64-linux-android{API}-clang") -> Path:
    """An NDK archive in miniature: the toolchain under its path, and files outside it. The
    toolchain links `clang++` to `clang`, as the NDK does, unless ``link`` says otherwise."""
    path = root / "ndk.zip"
    with zipfile.ZipFile(path, "w") as zipped:
        clang = zipfile.ZipInfo("/".join((*INSIDE, "bin", f"aarch64-linux-android{API}-clang")))
        clang.external_attr = 0o755 << 16
        zipped.writestr(clang, "#!/bin/sh\nexit 0\n")
        if link is not None:
            # How a zip holds a link: the one it links to as its content, and the bits of a link.
            linked = zipfile.ZipInfo(
                "/".join((*INSIDE, "bin", f"aarch64-linux-android{API}-clang++"))
            )
            linked.external_attr = (stat.S_IFLNK | 0o777) << 16
            zipped.writestr(linked, link)
        zipped.writestr("/".join((*INSIDE, "sysroot/usr/lib/libc.a")), "libc")
        zipped.writestr("android-ndk-r30/NOTICE", "notice")
        zipped.writestr("android-ndk-r30/source.properties", "props")
    return path


class ToolchainTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.home = self.root / "toolchain"
        (self.home / "bin").mkdir(parents=True)

    def clang(self, body: str) -> None:
        """A stand-in for clang that writes down its arguments and runs ``body``."""
        path = self.home / "bin" / f"aarch64-linux-android{API}-clang"
        path.write_text(
            f"#!{sys.executable}\n"
            "import json, sys\n"
            f"open({str(self.root / 'argv.json')!r}, 'w').write(json.dumps(sys.argv[1:]))\n"
            f"{body}\n"
        )
        path.chmod(0o755)

    def compile(self, sources: Sequence[Path]) -> str | None:
        return Toolchain(self.home).compile(sources, self.root / "exploit")

    @property
    def start(self) -> Path:
        """The C file of lpexpert's that is linked in behind the exploit's."""
        return self.home / "start.c"

    def test_the_exploit_is_linked_into_one_static_executable(self):
        self.clang("out = sys.argv[sys.argv.index('-o') + 1]\nopen(out, 'w').write('elf')")
        sources = [self.root / "a.c", self.root / "b.c"]
        self.assertIsNone(self.compile(sources))
        argv = json.loads((self.root / "argv.json").read_text())
        self.assertEqual(
            argv,
            [*FLAGS, "-o", str(self.root / "exploit"), *map(str, sources), str(self.start)],
        )
        self.assertEqual((self.root / "exploit").read_text(), "elf")
        self.assertEqual(
            Toolchain(self.home).command,
            f"aarch64-linux-android{API}-clang {' '.join(FLAGS)}",
        )

    def test_what_an_exploit_printed_before_it_died_is_still_in_its_output(self):
        self.start.write_text(toolchain.START)
        source = self.root / "exploit.c"
        source.write_text(
            "#include <signal.h>\n#include <stdio.h>\n"
            'int main(void) { printf("got there\\n"); raise(SIGKILL); }\n'
        )
        built = subprocess.run(
            ["cc", "-O2", "-o", str(self.root / "dying"), str(source), str(self.start)],
            capture_output=True,
            text=True,
        )
        self.assertEqual(built.returncode, 0, built.stderr)
        dying = subprocess.run(
            [self.root / "dying"], stdout=subprocess.PIPE, stderr=subprocess.PIPE
        )
        self.assertEqual((dying.returncode, dying.stdout), (-signal.SIGKILL, b"got there\n"))

    def test_the_compilers_messages_come_back_when_the_link_fails(self):
        self.clang("print('a.c:3:1: error: expected ;')\nsys.exit(1)")
        self.assertEqual(self.compile([self.root / "a.c"]), "a.c:3:1: error: expected ;")

    def test_the_ndk_is_fetched_once_checked_and_only_its_toolchain_is_kept(self):
        zipped = archive(self.root)
        sha1 = hashlib.sha1(zipped.read_bytes()).hexdigest()
        assert sha1 != toolchain.SHA1

        def write(url: str, path: Path) -> None:
            path.write_bytes(zipped.read_bytes())

        with (
            patch.object(toolchain.gki, "download", side_effect=write) as download,
            patch.object(toolchain, "SHA1", sha1),
        ):
            tool = Toolchain(self.home)
            tool.prepare()
            tool.prepare()
        download.assert_called_once()
        self.assertEqual(download.call_args.args[0], toolchain.REPOSITORY + toolchain.ARCHIVE)
        files = sorted(
            str(found.relative_to(self.home))
            for found in self.home.rglob("*")
            if found.is_file() and not found.is_symlink()
        )
        self.assertEqual(files, ["bin/aarch64-linux-android34-clang", "sysroot/usr/lib/libc.a"])
        self.assertEqual(
            (self.home / "bin" / "aarch64-linux-android34-clang").stat().st_mode & 0o777, 0o755
        )
        self.assertEqual(
            (self.home / "bin" / "aarch64-linux-android34-clang++").readlink(),
            Path("aarch64-linux-android34-clang"),
        )

    def test_an_archive_whose_link_leads_out_of_it_stops_everything(self):
        zipped = archive(self.root, link="../../NOTICE")

        def write(url: str, path: Path) -> None:
            path.write_bytes(zipped.read_bytes())

        with (
            patch.object(toolchain.gki, "download", side_effect=write),
            patch.object(toolchain, "SHA1", hashlib.sha1(zipped.read_bytes()).hexdigest()),
        ):
            with self.assertRaises(RuntimeError) as refused:
                Toolchain(self.home).prepare()
        self.assertIn("outside the archive", str(refused.exception))
        self.assertFalse((self.home / "bin" / "aarch64-linux-android34-clang").exists())

    def test_an_archive_that_is_not_what_google_lists_stops_everything(self):
        zipped = archive(self.root)

        def write(url: str, path: Path) -> None:
            path.write_bytes(zipped.read_bytes())

        with patch.object(toolchain.gki, "download", side_effect=write):
            with self.assertRaises(RuntimeError):
                Toolchain(self.home).prepare()
        self.assertTrue((self.home / toolchain.ARCHIVE).is_file())
        self.assertFalse((self.home / "bin" / f"aarch64-linux-android{API}-clang").exists())


if __name__ == "__main__":
    unittest.main()
