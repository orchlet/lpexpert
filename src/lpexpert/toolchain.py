"""The Android NDK's clang, which links an exploit with bionic. An exploit runs as an app,
under the seccomp filter of an app, and that filter kills a binary linked with glibc at the
rseq call its startup makes."""

import hashlib
import subprocess
from collections.abc import Sequence
from pathlib import Path

from . import gki
from .archives import unzip

REPOSITORY = "https://dl.google.com/android/repository/"
ARCHIVE = "android-ndk-r30-linux.zip"
SHA1 = "5107f898313790e449e87eee2183d9a20602dee9"
# What of the archive is kept: the LLVM toolchain for Linux hosts, with its sysroot.
INSIDE = ("android-ndk-r30", "toolchains", "llvm", "prebuilt", "linux-x86_64")
# The Android API level the exploit is built for, that of the runner app.
API = 34
FLAGS = ("-static", "-O2", "-pipe", "-Wall", "-pthread")
# Linked into every exploit behind its own files. The exploit's stdout is a pipe, which makes
# it buffered, so one that dies would take what it printed with it. Line by line it does not.
START = """#include <stdio.h>

static char buffer[BUFSIZ];

__attribute__((constructor)) static void line_by_line(void) {
    setvbuf(stdout, buffer, _IOLBF, sizeof buffer);
}
"""


class Toolchain:
    """Links an exploit into one static aarch64 executable that runs as an app."""

    def __init__(self, home: Path) -> None:
        self.clang = home / "bin" / f"aarch64-linux-android{API}-clang"
        self._home = home

    @property
    def home(self) -> Path:
        """Where the toolchain is: what an agent that compiles for itself is lent."""
        return self._home

    @property
    def command(self) -> str:
        """How the agent is told the exploit is built."""
        return f"{self.clang.name} {' '.join(FLAGS)}"

    def prepare(self) -> None:
        """Fetch the NDK once and keep only its toolchain: 2 GB instead of the whole archive
        unpacked."""
        if self.clang.is_file():
            return
        archive = self._home / ARCHIVE
        gki.download(REPOSITORY + ARCHIVE, archive)
        if hashlib.sha1(archive.read_bytes()).hexdigest() != SHA1:
            raise RuntimeError(f"{ARCHIVE} is not the archive Google lists")
        unpacking = self._home / "unpacking"
        unpacking.mkdir(parents=True, exist_ok=True)
        unzip(archive, unpacking, len(INSIDE), INSIDE)
        archive.unlink()
        for part in unpacking.iterdir():
            part.replace(self._home / part.name)
        unpacking.rmdir()

    def compile(self, sources: Sequence[Path], output: Path) -> str | None:
        """Link ``sources`` into ``output``, then ``START`` behind them; the compiler's
        messages when that fails."""
        self.prepare()
        start = self._home / "start.c"
        start.write_text(START)
        built = subprocess.run(
            [str(self.clang), *FLAGS, "-o", str(output), *map(str, sources), str(start)],
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            check=False,
        )
        return f"{built.stdout}{built.stderr}".rstrip() if built.returncode else None
