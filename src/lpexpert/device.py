"""A device: Android running an official GKI release in QEMU, reached over adb and a console."""

from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol

# How long an exploit may run before the device stops it. A race needs the seconds on an
# emulator this slow: in a minute, one exploit got a thousand attempts.
RUN_SECONDS = 180
# Who an exploit runs as: an app, which is where it has to work from; or the shell user, for
# development, to see what the kernel and the system answer.
type Identity = Literal["app", "shell"]
# The package of the runner app.
PACKAGE = "io.lpexpert.runner"
# Where the exploit of the shell user is put.
SHELF = "/data/local/tmp/lpx"


@dataclass(frozen=True)
class Secrets:
    """Where a run plants its two secrets. Each is closed to the user the exploit runs as and
    open to what it is meant to prove: ``root`` to uid 0 in that user's own SELinux domain,
    since its type is one the domain reads; the other, of a type the domain may not read, only
    to another domain."""

    root: str
    escaped: str


SECRETS = {
    "app": Secrets(f"/data/user/0/{PACKAGE}/files/root-token", "trace_data_file"),
    "shell": Secrets(f"{SHELF}/root-token", "system_data_file"),
}
# The second secret has one place; who owns it and what type it carries depends on the user.
ESCAPED_TOKEN = f"{SHELF}/escaped-token"
ROOT_TOKEN = SECRETS["app"].root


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
    """A device that runs one GKI release. It runs an exploit as an app and judges it, or as
    the shell user, for development, and judges that too, though it proves nothing.
    ``types`` is where the kernel's types are listed, once the device has booted.

    ``image`` is the Android image as the knowledge names it, a directory under
    `knowledge/android/`.

    ``run`` may be called from several threads at once: each call gets the device to itself,
    starting from a clean state.
    """

    @property
    def image(self) -> str: ...

    def describe(self) -> str: ...
    def boot(self) -> None: ...
    def types(self) -> Path: ...
    def run(self, program: Path, identity: Identity = "app") -> Run: ...
    def close(self) -> None: ...
