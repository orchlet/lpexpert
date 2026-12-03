"""A device: Android running an official GKI release in QEMU, reached over adb and a console."""

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

# How long an exploit may run before the device stops it. A race needs the seconds on an
# emulator this slow: in a minute, one exploit got a thousand attempts.
RUN_SECONDS = 180
# The package of the runner app and the two secrets an exploit can prove itself with.
PACKAGE = "io.lpexpert.runner"
ROOT_TOKEN = f"/data/user/0/{PACKAGE}/files/root-token"
# The app's own by owner and mode, labelled by the device as a type only other domains read.
ESCAPED_TOKEN = "/data/local/tmp/lpx/escaped-token"


def proved(output: str, root: str, escaped: str) -> tuple[bool, bool]:
    """Which of the two secrets an exploit printed; each is new for every run."""
    return root in output, escaped in output


@dataclass(frozen=True)
class Run:
    """What one run of an exploit came to. The device decides the last two."""

    output: str
    status: int | None
    kernel: str
    root: bool
    escaped: bool


class Device(Protocol):
    """A device that runs one GKI release. It starts an exploit as an app and judges it.
    ``types`` is where the kernel's types are listed, once the device has booted.

    ``run`` may be called from several threads at once: each call gets the device to itself,
    starting from a clean state.
    """

    def describe(self) -> str: ...
    def boot(self) -> None: ...
    def types(self) -> Path: ...
    def run(self, apk: Path) -> Run: ...
    def close(self) -> None: ...
