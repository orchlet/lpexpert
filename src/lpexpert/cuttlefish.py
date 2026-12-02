"""A Cuttlefish Android image: what Google built for the virtual device, and the host package
of the same build, whose tools unpack and repack its images."""

import logging
import os
import subprocess
from pathlib import Path

from . import gki
from .archives import untar, unzip

logger = logging.getLogger(__name__)

TARGET = "aosp_cf_arm64_only_phone"
BUILD = f"{TARGET}-userdebug"
HOST_PACKAGE = "cvd-host_package-x86_64.tar.gz"
# Cuttlefish's own AVB key: the device is unlocked and verifies with it.
KEY = "etc/cvd_avb_testkey_rsa4096.pem"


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
