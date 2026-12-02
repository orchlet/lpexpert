"""Splice a GKI release into a Cuttlefish image: the official kernel and its modules in, the
rest of the vendor side Cuttlefish's. Everything comes from a published build."""

import re
import shutil
import struct
import subprocess
import tempfile
from collections.abc import Iterator, Sequence
from pathlib import Path

from . import gki
from .cuttlefish import KEY, Image

# First-stage modules the release kernel refuses: it takes a module without a verified
# signature only when that one exports no protected symbol, and these do. The release ships
# its own copies, which are loaded later from system_dlkm.
DEFERRED = ("libarc4.ko", "mac80211.ko", "mac80211_hwsim.ko")
# The hashtree of system_dlkm takes the rest of this, as it does in Cuttlefish's own image.
PARTITION = 32 << 20
MiB = 1 << 20
CUTTLEFISH = (
    "init_boot.img",
    "vendor_boot.img",
    "vbmeta.img",
    "vbmeta_system.img",
    "vbmeta_vendor_dlkm.img",
)
LOAD_LIST = "lib/modules/modules.load"


class Splice:
    """What one GKI release makes of a Cuttlefish image, kept under ``home/<tag>``."""

    def __init__(self, image: Image, tag: str, build: int, artifacts: Path, home: Path) -> None:
        self.image = image
        self.tag = tag
        self.build_id = build
        self.artifacts = artifacts / tag
        self.home = home / tag
        self.images = self.home / "gki"
        self.kernel = self.home / "kernel" / "kernel"
        self.ramdisk = self.home / "vendor_ramdisk00"
        self.official = self.home / "official"
        self.boot = self.home / "boot.img"
        self.flat = self.home / "system_dlkm.flat.img"
        self.vbmeta = self.home / "vbmeta_system_dlkm.img"
        self.super = self.home / "super.raw"

    def artifact(self, name: str) -> Path:
        return gki.artifact(self.build_id, "kernel_aarch64", name, self.artifacts)

    def build(self) -> None:
        """Make every part once; one that is there is left alone."""
        self.image.prepare()
        self._kernel()
        self._boot()
        self._modules()
        self._dlkm()
        self._super()
        self._ramdisk()
        self._images()

    def initrd(self, into: Path) -> None:
        """The initrd the kernel is given: the vendor ramdisk, then that of init_boot."""
        unpacked = self.home / "init_boot"
        if not (unpacked / "ramdisk").is_file():
            self.image.tool(
                "unpack_bootimg",
                f"--boot_img={self.image.images / 'init_boot.img'}",
                f"--out={unpacked}",
                "--format=mkbootimg",
            )
        into.parent.mkdir(parents=True, exist_ok=True)
        into.write_bytes(self.ramdisk.read_bytes() + (unpacked / "ramdisk").read_bytes())

    def shrink(self) -> None:
        """Drop what only the disk was built from; it is made again when a disk is."""
        self.super.unlink(missing_ok=True)

    def _kernel(self) -> None:
        if not self.kernel.is_file():
            self.image.tool(
                "unpack_bootimg",
                f"--boot_img={self.artifact('boot.img')}",
                f"--out={self.kernel.parent}",
                "--format=mkbootimg",
            )

    def _boot(self) -> None:
        """The release's boot image with its footer signed the way the device expects. The
        published footer is unsigned and Cuttlefish's vbmeta chains to boot through its own
        key, so first stage will not mount system without this. The kernel in front of the
        footer stays as published."""
        if self.boot.is_file():
            return
        shutil.copy(self.artifact("boot.img"), self.boot)
        info = self.image.tool("avbtool", "info_image", "--image", self.boot)
        original = re.search(r"^Original image size:\s+(\d+)", info, re.M)
        salt = re.search(r"^\s+Salt:\s+(\S+)", info, re.M)
        patch = re.search(r"com\.android\.build\.boot\.security_patch -> '([^']*)'", info)
        assert original and salt and patch, "the boot image's footer says less than expected"
        # The footer sits at the end of the partition, so the image fills whole MiB.
        size = -(-int(original[1]) // MiB) * MiB
        cuttlefish = self.image.tool(
            "avbtool", "info_image", "--image", self.image.images / "boot.img"
        )
        rollback = re.search(r"^Rollback Index:\s+(\d+)", cuttlefish, re.M)
        assert rollback is not None, "Cuttlefish's boot image has no rollback index"
        self.image.tool("avbtool", "erase_footer", "--image", self.boot)
        self.image.tool(
            "avbtool",
            "add_hash_footer",
            "--image",
            self.boot,
            "--partition_size",
            str(size),
            "--partition_name",
            "boot",
            "--key",
            self.image.host / KEY,
            "--algorithm",
            "SHA256_RSA4096",
            "--hash_algorithm",
            "sha256",
            "--salt",
            salt[1],
            "--rollback_index",
            rollback[1],
            "--rollback_index_location",
            "2",
            "--prop",
            f"com.android.build.boot.security_patch:{patch[1]}",
        )

    def _modules(self) -> None:
        if not self.official.is_dir():
            self.image.tool(
                "fsck.erofs",
                f"--extract={self.official}",
                "--overwrite",
                self.artifact("system_dlkm.erofs.img"),
            )

    def _release(self) -> Path:
        """The release's directory in its system_dlkm, which holds `modules.dep` and `kernel/`."""
        (only,) = (self.official / "lib" / "modules").iterdir()
        return only

    def _dlkm(self) -> None:
        """The release's modules in the layout Cuttlefish's userland reads: flat, in an ext4
        image with a hashtree, and a vbmeta made for that content."""
        if not self.flat.is_file():
            release = self._release()
            with tempfile.TemporaryDirectory() as staging:
                modules = Path(staging) / "lib" / "modules"
                modules.mkdir(parents=True)
                shipped = sorted((release / "kernel").rglob("*.ko"))
                assert shipped, f"no module under {release / 'kernel'}"
                for module in shipped:
                    target = modules / module.name
                    assert not target.exists(), f"two modules named {module.name}"
                    shutil.copy(module, target)
                (modules / "modules.dep").write_text(depmod((release / "modules.dep").read_text()))
                for name in ("modules.alias", "modules.softdep"):
                    shutil.copy(release / name, modules / name)
                (modules / "modules.load").write_text("")
                self.image.tool(
                    "mke2fs",
                    "-F",
                    "-q",
                    "-t",
                    "ext4",
                    "-b",
                    "4096",
                    "-O",
                    "^has_journal",
                    "-d",
                    staging,
                    self.flat,
                    "24m",
                )
            self._own(self.flat)
            self.image.tool(
                "avbtool",
                "add_hashtree_footer",
                "--image",
                self.flat,
                "--partition_size",
                str(PARTITION),
                "--partition_name",
                "system_dlkm",
                "--hash_algorithm",
                "sha256",
                "--fec_num_roots",
                "2",
                "--do_not_generate_fec",
            )
        if not self.vbmeta.is_file():
            cuttlefish = self.image.images / "vbmeta_system_dlkm.img"
            info = self.image.tool("avbtool", "info_image", "--image", cuttlefish)
            props = re.findall(
                r"Prop: (com\.android\.build\.system_dlkm\.[a-z_]+) -> '([^']*)'", info
            )
            rollback = re.search(r"Rollback Index:\s+(\d+)", info)
            assert rollback is not None, "Cuttlefish's vbmeta_system_dlkm has no rollback index"
            self.image.tool(
                "avbtool",
                "make_vbmeta_image",
                "--output",
                self.vbmeta,
                "--key",
                self.image.host / KEY,
                "--algorithm",
                "SHA256_RSA4096",
                "--rollback_index",
                rollback[1],
                "--include_descriptors_from_image",
                self.flat,
                *[piece for prop in props for piece in ("--prop", f"{prop[0]}:{prop[1]}")],
            )
            self.vbmeta.write_bytes(
                self.vbmeta.read_bytes().ljust(cuttlefish.stat().st_size, b"\0")
            )

    def _own(self, image: Path) -> None:
        """Make a system image root's, with every file carrying its SELinux label: Cuttlefish
        labels them so, and its loader reads none that is unlabeled."""

        def inodes(directory: str) -> list[str]:
            listing = self.image.tool("debugfs_static", "-R", f"ls -p {directory}", image)
            return [
                fields[1]
                for fields in (line.split("/") for line in listing.splitlines() if line[:1] == "/")
                if fields[5].rstrip("/") not in (".", "..")
            ]

        def fixes(who: Sequence[str], mode: str) -> list[str]:
            return [
                f"sif <{inode}> {change}"
                for inode in who
                for change in ("uid 0", "gid 0", f"mode {mode}")
            ]

        directories = ["2", *inodes("/"), *inodes("/lib")]
        files = inodes("/lib/modules")
        labeled = [
            f"ea_set <{inode}> security.selinux u:object_r:system_dlkm_file:s0"
            for inode in (*directories, *files)
        ]
        script = image.with_suffix(".debugfs")
        script.write_text(
            "\n".join([*fixes(directories, "040755"), *fixes(files, "0100644"), *labeled]) + "\n"
        )
        try:
            self.image.tool("debugfs_static", "-w", "-f", script, image)
        finally:
            script.unlink()

    def _super(self) -> None:
        """Cuttlefish's super image with the release's system_dlkm in place of its own."""
        if self.super.is_file():
            return
        raw = self.super.with_name("super.raw.tmp")
        self.image.tool("simg2img", self.image.images / "super.img", raw)
        self.image.tool(
            "lpadd",
            raw,
            "system_dlkm_a",
            group_of(raw, "system_dlkm_a"),
            self.flat,
            "--readonly",
            "--replace",
        )
        raw.replace(self.super)

    def _ramdisk(self) -> None:
        if self.ramdisk.is_file():
            return
        unpacked = self.home / "vendor_boot"
        if not (unpacked / "vendor_ramdisk00").is_file():
            self.image.tool(
                "unpack_bootimg",
                f"--boot_img={self.image.images / 'vendor_boot.img'}",
                f"--out={unpacked}",
                "--format=mkbootimg",
            )
        ramdisk(
            unpacked / "vendor_ramdisk00",
            self._release() / "kernel",
            self.ramdisk,
            DEFERRED,
        )

    def _images(self) -> None:
        """The images the disk is built from: Cuttlefish's, with the release's in their place."""
        mine = {
            "boot.img": self.boot,
            "vbmeta_system_dlkm.img": self.vbmeta,
            "super.img": self.super,
        }
        self.images.mkdir(parents=True, exist_ok=True)
        for name in ("boot.img", *CUTTLEFISH, "vbmeta_system_dlkm.img", "super.img"):
            link = self.images / name
            target = mine.get(name, self.image.images / name)
            if not link.is_symlink() or str(link.readlink()) != str(target):
                link.unlink(missing_ok=True)
                link.symlink_to(target)


def _flat(path: str) -> str:
    """A path as Cuttlefish spells it: the modules lie flat under /system/lib/modules."""
    return "/system/lib/modules/" + path.rsplit("/", 1)[-1]


def depmod(text: str) -> str:
    """The release's modules.dep with every path as Cuttlefish spells it."""
    lines: list[str] = []
    for line in text.splitlines():
        if line.strip():
            first, deps = line.split(":", maxsplit=1)
            lines.append(
                _flat(first) + ":" + "".join(f" {_flat(dep)}" for dep in deps.split()) + "\n"
            )
    return "".join(lines)


def group_of(super_image: Path, partition: str) -> str:
    """The group a logical partition of a super image belongs to, as its metadata names it."""
    with open(super_image, "rb") as image:
        head = image.read(4 << 20)
    assert struct.unpack_from("<I", head, 4096)[0] == 0x616C4467, f"{super_image} is no super image"
    header = 12288
    assert struct.unpack_from("<I", head, header)[0] == 0x414C5030, "no partition metadata"
    header_size = struct.unpack_from("<I", head, header + 8)[0]
    tables = header + header_size
    placed, count, size = struct.unpack_from("<III", head, header + 80)
    groups, _count, group_size = struct.unpack_from("<III", head, header + 104)
    for n in range(count):
        at = tables + placed + n * size
        name = head[at : at + 36].split(b"\0")[0].decode()
        group = struct.unpack_from("<I", head, at + 48)[0]
        if name == partition:
            at = tables + groups + group * group_size
            return head[at : at + 36].split(b"\0")[0].decode()
    raise LookupError(f"{partition} is not a partition of {super_image}")


def lz4(data: bytes, flag: str) -> bytes:
    return subprocess.run(["lz4", flag, "-c"], input=data, capture_output=True, check=True).stdout


def entries(blob: bytes) -> Iterator[tuple[bytes, bytes, str]]:
    """The entries of a newc cpio archive: the header with the name, the data, and the name."""
    at = 0
    while at + 110 <= len(blob):
        assert blob[at : at + 6] == b"070701", f"not a newc cpio header at {at}"
        fields = [int(blob[at + 6 + 8 * n : at + 14 + 8 * n], 16) for n in range(13)]
        size, namesize = fields[6], fields[11]
        name = blob[at + 110 : at + 110 + namesize - 1].decode()
        start = (at + 110 + namesize + 3) & ~3
        yield blob[at:start], blob[start : start + size], name
        at = start + size + (-size % 4)
        if name == "TRAILER!!!":
            return


def entry(name: str, data: bytes, mode: int = 0o100644) -> bytes:
    """One newc cpio entry, as a test builds one."""
    fields = [0, mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(name) + 1, 0]
    header = (
        b"070701" + "".join(f"{field:08X}" for field in fields).encode() + name.encode() + b"\0"
    )
    header += b"\0" * (-len(header) % 4)
    return header + data + b"\0" * (-len(data) % 4)


def ramdisk(source: Path, modules: Path, out: Path, deferred: Sequence[str]) -> None:
    """Rebuild a vendor ramdisk with the release's copies of the modules it ships and without
    the deferred ones in its load list. The rest of the archive stays as it is."""
    shipped = {path.name: path for path in modules.rglob("*.ko")}
    archive = bytearray()
    for header, data, name in entries(lz4(source.read_bytes(), "-d")):
        if name == LOAD_LIST:
            kept = [
                line
                for line in data.decode().splitlines(keepends=True)
                if line.split() and line.split()[0] not in deferred
            ]
            data = "".join(kept).encode()
        elif name.startswith("lib/modules/") and name.endswith(".ko") and name[12:] in shipped:
            data = shipped[name[12:]].read_bytes()
        # The size of the data sits in the header as eight hexadecimal digits.
        archive += header[:54] + f"{len(data):08X}".encode() + header[62:]
        archive += data + b"\0" * (-len(data) % 4)
    out.write_bytes(lz4(bytes(archive), "-l"))
