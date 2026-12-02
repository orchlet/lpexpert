import shutil
import struct
import tempfile
import unittest
from collections.abc import Sequence
from pathlib import Path

from lpexpert.splice import depmod, entries, entry, group_of, lz4, ramdisk

LOAD_LIST = "lib/modules/modules.load"


def cpio(*members: bytes) -> bytes:
    """A cpio archive as boot image tools leave it: the entries, the trailer, zero padding."""
    return b"".join(members) + entry("TRAILER!!!", b"") + bytes(300)


def unpacked(archive: Path) -> dict[str, bytes]:
    return {name: data for _header, data, name in entries(lz4(archive.read_bytes(), "-d"))}


@unittest.skipUnless(shutil.which("lz4"), "lz4 is not installed")
class RamdiskTests(unittest.TestCase):
    def test_the_releases_modules_replace_cuttlefishs_and_the_deferred_leave_the_load_list(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            shipped = root / "kernel"
            shipped.mkdir()
            (shipped / "virtio.ko").write_bytes(b"the release's virtio")
            (shipped / "libarc4.ko").write_bytes(b"the release's libarc4")
            source = root / "vendor_ramdisk00"
            source.write_bytes(
                lz4(
                    cpio(
                        entry("lib/modules", b"", 0o040755),
                        entry(LOAD_LIST, b"virtio.ko\nlibarc4.ko\n other.ko\n"),
                        entry("lib/modules/virtio.ko", b"Cuttlefish's virtio"),
                        entry("lib/modules/libarc4.ko", b"Cuttlefish's libarc4"),
                        entry("lib/modules/other.ko", b"Cuttlefish's other"),
                        entry("first_stage_ramdisk/fstab.cf", b"the fstab"),
                    ),
                    "-l",
                )
            )
            out = root / "rebuilt"
            ramdisk(source, shipped, out, ("libarc4.ko",))
            self.assertEqual(
                unpacked(out),
                {
                    "lib/modules": b"",
                    LOAD_LIST: b"virtio.ko\n other.ko\n",
                    "lib/modules/virtio.ko": b"the release's virtio",
                    "lib/modules/libarc4.ko": b"the release's libarc4",
                    "lib/modules/other.ko": b"Cuttlefish's other",
                    "first_stage_ramdisk/fstab.cf": b"the fstab",
                    "TRAILER!!!": b"",
                },
            )
            # The archive is still one the kernel reads: legacy lz4 around a newc cpio.
            self.assertEqual(out.read_bytes()[:4], b"\x02\x21\x4c\x18")


class MetadataTests(unittest.TestCase):
    def test_every_path_of_modules_dep_becomes_the_flat_one(self):
        self.assertEqual(
            depmod(
                "lib/modules/6.18.32/kernel/lib/a.ko: lib/modules/6.18.32/kernel/lib/b.ko"
                " lib/modules/6.18.32/kernel/lib/c.ko\n"
                "lib/modules/6.18.32/kernel/lib/b.ko:\n"
                "\n"
            ),
            "/system/lib/modules/a.ko: /system/lib/modules/b.ko /system/lib/modules/c.ko\n"
            "/system/lib/modules/b.ko:\n",
        )

    def test_a_partition_is_found_with_its_group(self):
        with tempfile.TemporaryDirectory() as directory:
            super_image = Path(directory) / "super.raw"
            super_image.write_bytes(
                metadata(
                    ("group_a", "group_b"),
                    (("system_a", 0), ("system_dlkm_a", 1), ("vendor_a", 0)),
                )
            )
            self.assertEqual(group_of(super_image, "system_dlkm_a"), "group_b")
            self.assertEqual(group_of(super_image, "system_a"), "group_a")
            with self.assertRaises(LookupError):
                group_of(super_image, "product_a")


def metadata(groups: Sequence[str], partitions: Sequence[tuple[str, int]]) -> bytes:
    """The partition metadata of a super image at its two fixed places: the geometry and,
    two blocks later, the header with the tables behind it."""
    blob = bytearray(4 << 20)
    struct.pack_into("<I", blob, 4096, 0x616C4467)
    header, header_size = 12288, 256
    struct.pack_into("<IHH", blob, header, 0x414C5030, 1, 0)
    struct.pack_into("<I", blob, header + 8, header_size)
    placed, grouped = len(partitions) * 52, len(groups) * 48
    struct.pack_into(
        "<12I",
        blob,
        header + 80,
        0,
        len(partitions),
        52,
        placed,
        0,
        32,
        placed,
        len(groups),
        48,
        placed + grouped,
        0,
        0,
    )
    for n, (name, group) in enumerate(partitions):
        at = header + header_size + n * 52
        blob[at : at + 36] = name.encode().ljust(36, b"\0")
        struct.pack_into("<I", blob, at + 48, group)
    for n, name in enumerate(groups):
        at = header + header_size + placed + n * 48
        blob[at : at + 36] = name.encode().ljust(36, b"\0")
    return bytes(blob)


if __name__ == "__main__":
    unittest.main()
