"""A Cuttlefish Android image: what Google built for the virtual device, and the host package
of the same build, whose tools unpack and repack its images."""

import logging
import os
import socket
import struct
import subprocess
import threading
from collections.abc import Iterator
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from . import gki
from .archives import untar, unzip

logger = logging.getLogger(__name__)

TARGET = "aosp_cf_arm64_only_phone"
BUILD = f"{TARGET}-userdebug"
HOST_PACKAGE = "cvd-host_package-x86_64.tar.gz"
# Two small files of the build, under its ``-userdebug`` target: the properties of its system
# image, and the version of the kernel it ships.
BUILD_INFO = "BUILD_INFO"
KERNEL_VERSION = "kernel_version.txt"
# Cuttlefish's own AVB key: the device is unlocked and verifies with it.
KEY = "etc/cvd_avb_testkey_rsa4096.pem"


class _Info(BaseModel):
    """What a build's ``BUILD_INFO`` says, in the properties it lists."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    build_prop: str


class Image:
    """One build of the Cuttlefish phone image, with the host package of the same build."""

    def __init__(self, home: Path, build: int) -> None:
        self.home = home / str(build)
        self.build = build
        self.images = self.home / "images"
        self.host = self.home / "host"

    def __str__(self) -> str:
        return f"Cuttlefish {BUILD} build {self.build}"

    def prepare(self) -> None:
        """Fetch the image and the host package of the build once, and unpack both."""
        if (self.images / "super.img").is_file() and (self.host / "bin" / "avbtool").is_file():
            return
        logger.info("fetching %s", self)
        zipped = gki.artifact(self.build, TARGET, f"{TARGET}-img-{self.build}.zip", self.home)
        packed = gki.artifact(self.build, TARGET, HOST_PACKAGE, self.home)
        unzip(zipped, self.images, drop=0)
        untar(packed, self.host)
        zipped.unlink()
        packed.unlink()

    def describe(self) -> str:
        """What the build is: its Android version, when it was built, and the kernel it ships.
        The two files that say so are fetched where they are not there and kept."""
        info = _Info.model_validate_json(
            gki.artifact(self.build, BUILD, BUILD_INFO, self.home).read_bytes()
        )
        props = dict(line.split("=", 1) for line in info.build_prop.splitlines() if "=" in line)
        kernel = gki.artifact(self.build, BUILD, KERNEL_VERSION, self.home).read_text().strip()
        return (
            f"Android {props['ro.build.version.release']} (SDK {props['ro.build.version.sdk']}),"
            f" built {props['ro.build.date']}, with kernel {kernel}"
        )

    def tool(self, name: str, *args: str | Path) -> str:
        """Run one of the host package's tools and return what it printed."""
        result = subprocess.run(
            [str(self.host / "bin" / name), *map(str, args)],
            env={
                "PATH": os.environ.get("PATH", os.defpath),
                "HOME": str(self.host),
                "LD_LIBRARY_PATH": str(self.host / "lib64"),
            },
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            check=False,
        )
        if result.returncode != 0:
            raise RuntimeError(f"{name} failed: {result.stderr.strip()[-2000:]}")
        return result.stdout


def message(payload: bytes) -> bytes:
    """One message to the sensors HAL: the update command, marked as an answer, and its size."""
    return struct.pack("<II", Hub.UPDATE | 1 << 31, len(payload)) + payload


def _exact(sock: socket.socket, size: int) -> bytes:
    data = b""
    while len(data) < size:
        if not (chunk := sock.recv(size - len(data))):
            raise ConnectionError("the HAL closed the port")
        data += chunk
    return data


class Hub:
    """The host side of the guest's sensors HAL, which Cuttlefish gives a simulator.

    On one console the HAL asks whether there are sensors and goes no further until it is
    answered; on another it reads the values of the continuous sensors. Without answers its
    service never comes up and the boot does not finish.
    """

    # acceleration, gyroscope, magnetic, temperature, proximity, light, pressure, humidity
    MASK = 503
    VALUES = (
        (0, "acceleration:0:9.80665:0\n"),
        (1, "gyroscope:0:0:0\n"),
        (2, "magnetic:0:5.9:-48.4\n"),
        (7, "pressure:1013.25\n"),
        (6, "light:1000\n"),
    )
    UPDATE = 2
    SECOND = 1.0

    def __init__(self, control: Path, values: Path, asked: bool = False) -> None:
        """``asked`` is for a guest restored from its snapshot, which has its sensor list."""
        self._ports = (control, values)
        self._listed = threading.Event()
        if asked:
            self._listed.set()
        self._stop = threading.Event()

    def start(self) -> None:
        threading.Thread(target=self._answer, daemon=True).start()
        threading.Thread(target=self._feed, daemon=True).start()

    def stop(self) -> None:
        self._stop.set()

    def _connect(self, port: Path) -> socket.socket | None:
        """Wait for the emulator to offer the port and connect to it."""
        while not self._stop.is_set():
            try:
                sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                sock.connect(str(port))
            except OSError:
                self._stop.wait(0.2)
            else:
                return sock
        return None

    def _questions(self, sock: socket.socket) -> Iterator[bytes]:
        while not self._stop.is_set():
            try:
                _command, size = struct.unpack("<II", _exact(sock, 8))
                yield _exact(sock, size)
            except ConnectionError, OSError:
                return

    def _answer(self) -> None:
        """Answer what the HAL asks on the control port."""
        sock = self._connect(self._ports[0])
        if sock is None:
            return
        with sock:
            for payload in self._questions(sock):
                if payload.startswith(b"list-sensors"):
                    sock.sendall(message(f"{self.MASK}\n".encode()))
                    self._listed.set()

    def _until(self, event: threading.Event) -> bool:
        """Wait for ``event`` unless stopped first: whether it was set."""
        while not event.wait(0.2):
            if self._stop.is_set():
                return False
        return True

    def _feed(self) -> None:
        """Send the values of the continuous sensors, once a second, once the HAL has its
        sensor list. Until then the HAL's port is a terminal in cooked mode, which eats bytes
        of what arrives; the HAL makes it raw when it has the list, and never recovers from
        what it was given before."""
        sock = self._connect(self._ports[1])
        if sock is None:
            return
        with sock:
            if not self._until(self._listed):
                return
            self._stop.wait(self.SECOND)
            while not self._stop.is_set():
                try:
                    for sensor, line in self.VALUES:
                        if self.MASK & (1 << sensor):
                            sock.sendall(message(line.encode()))
                except OSError:
                    return
                self._stop.wait(self.SECOND)
