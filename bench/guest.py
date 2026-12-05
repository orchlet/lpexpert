"""The guest of a lab, for the programs of `bench/`: booted as lpexpert boots it, with a program
of the host compiled for it."""

import tempfile
import time
from collections.abc import Sequence
from pathlib import Path

from lpexpert import qemu
from lpexpert.config import load_config
from lpexpert.device import SHELF
from lpexpert.gki import Release
from lpexpert.runner import Runner
from lpexpert.toolchain import Toolchain

# Android is busy for a while after the guest was restored, and that shows in what is measured.
SETTLE = 60


def split(argv: Sequence[str]) -> tuple[Path, list[str]]:
    """The configuration the arguments name with `-c`, `lpexpert.toml` when they name none, and
    the rest of them."""
    if argv[:1] in (["-c"], ["--config"]):
        return Path(argv[1]), list(argv[2:])
    for at, argument in enumerate(argv):
        if argument.startswith("--config="):
            return Path(argument.removeprefix("--config=")), [*argv[:at], *argv[at + 1 :]]
    return Path("lpexpert.toml"), list(argv)


def run(
    config: Path,
    tag: str,
    build: int,
    source: Path,
    arguments: Sequence[str],
    timeout: int,
    emulator: str | None,
) -> str:
    """Run the program of ``source``, compiled for the guest, in the lab of the release ``tag``
    and ``build`` of the configuration ``config``: as root, a minute after the guest was
    restored, with ``arguments``, for as long as ``timeout`` seconds at most. What it printed
    comes back. The emulator is the one the configuration names, or the one built in the
    directory ``emulator``: a copy of another, to compare. Only when no run is going, and
    nothing else is busy on the host."""
    settings = load_config(config)
    if emulator is not None:
        settings = settings.model_copy(
            update={"device": settings.device.model_copy(update={"qemu": Path(emulator)})}
        )
    runner = Runner(settings.data_dir / "runner")
    toolchain = Toolchain(settings.data_dir / "toolchain")
    android = settings.data_dir / "android"
    target = qemu.device(settings.device, Release(tag, "", "", build), android, runner, toolchain)
    print("emulator", settings.device.qemu.expanduser(), "on", target, flush=True)
    with tempfile.TemporaryDirectory() as home:
        binary = Path(home) / "program"
        assert (messages := toolchain.compile([source], binary)) is None, messages
        try:
            target.boot()
            time.sleep(SETTLE)
            target.adb.push(binary, f"{SHELF}/program")
            return target.adb.shell(
                f"cd {SHELF} && chmod 755 program && ./program {' '.join(arguments)}", timeout
            )
        finally:
            target.close()
