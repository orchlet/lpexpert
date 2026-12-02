import re
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

from lpexpert import disk

BLOCK = 4096


def sparse(path: Path, *chunks: tuple[int, int, bytes]) -> None:
    """An Android sparse image from (kind, size in bytes, content) chunks. A fill chunk
    carries four bytes and a don't-care chunk none."""
    total = sum(-(-size // BLOCK) for _kind, size, _content in chunks)
    with open(path, "wb") as image:
        image.write(
            struct.pack("<IHHHHIIII", disk.SPARSE, 1, 0, 28, 12, BLOCK, total, len(chunks), 0)
        )
        for kind, size, content in chunks:
            image.write(struct.pack("<HHII", kind, 0, -(-size // BLOCK), 12 + len(content)))
            image.write(content)


def at(disk_file: Path, offset: int, size: int) -> bytes:
    with open(disk_file, "rb") as image:
        image.seek(offset)
        return image.read(size)


class DiskTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.images = self.root / "images"
        self.images.mkdir()

    def test_every_image_lies_at_its_partition_and_blank_partitions_stay_blank(self):
        for _name, filename, _blank in disk.PARTITIONS:
            if filename and filename != "super.img":
                (self.images / filename).write_bytes((filename.encode() * 1000)[:3000])
        # A raw image with nothing in most of it, as userdata and super tend to be, and
        # something again past the first piece of it that is read.
        blank = 12 << 20
        (self.images / "init_boot.img").write_bytes(b"init_boot.img" + bytes(blank) + b"again")
        sparse(
            self.images / "super.img",
            (disk.RAW, BLOCK, b"S" * BLOCK),
            (disk.FILL, BLOCK, b"\xee" * 4),
            (disk.FILL, 8 << 20, b"\0" * 4),
            (disk.SKIP, BLOCK, b""),
            (disk.RAW, 100, b"T" * 100),
        )
        output = self.root / "disk" / "base.img"
        placed = disk.build(self.images, output, blank_userdata=True)
        self.assertEqual(
            [(name, image is not None, size) for name, image, _at, size in placed],
            [
                ("boot_a", True, 1 << 20),
                ("init_boot_a", True, 13 << 20),
                ("vendor_boot_a", True, 1 << 20),
                ("misc", False, 1 << 20),
                ("frp", False, 1 << 20),
                ("metadata", False, 64 << 20),
                ("vbmeta_a", True, 1 << 20),
                ("vbmeta_system_a", True, 1 << 20),
                ("vbmeta_system_dlkm_a", True, 1 << 20),
                ("vbmeta_vendor_dlkm_a", True, 1 << 20),
                ("super", True, 9 << 20),
                ("userdata", False, 4096 << 20),
            ],
        )
        named = {name: (offset, size) for name, _image, offset, size in placed}
        boot, boot_size = named["boot_a"]
        self.assertEqual(at(output, boot, 3000), (b"boot.img" * 1000)[:3000])
        self.assertEqual(at(output, boot + 3000, boot_size - 3000), bytes(boot_size - 3000))
        init_boot, _size = named["init_boot_a"]
        self.assertEqual(at(output, init_boot, 13), b"init_boot.img")
        self.assertEqual(at(output, init_boot + 13 + blank, 5), b"again")
        top = named["super"][0]
        self.assertEqual(at(output, top, BLOCK), b"S" * BLOCK)
        self.assertEqual(at(output, top + BLOCK, BLOCK), b"\xee" * BLOCK)
        self.assertEqual(at(output, top + 2 * BLOCK, 8 << 20), bytes(8 << 20))
        self.assertEqual(at(output, top + 2 * BLOCK + (8 << 20), BLOCK), bytes(BLOCK))
        self.assertEqual(at(output, top + 2 * BLOCK + (8 << 20) + BLOCK, 100), b"T" * 100)
        frp = named["frp"]
        self.assertEqual(at(output, frp[0], frp[1]), bytes(frp[1]))
        # The whole is a sparse file: zeros are holes, whoever wrote them.
        used = output.stat().st_blocks * 512
        self.assertLess(used, 8 << 20)
        self.assertGreater(output.stat().st_size, 4096 << 20)

    def test_the_partition_table_names_them_in_order(self):
        for _name, filename, _blank in disk.PARTITIONS:
            if filename:
                (self.images / filename).write_bytes(b"x")
        output = self.root / "base.img"
        disk.build(self.images, output)
        listed = subprocess.run(
            ["sfdisk", "-d", str(output)], capture_output=True, text=True, check=True
        ).stdout
        self.assertEqual(
            re.findall(r'name="([^"]+)"', listed),
            [name for name, _image, _blank in disk.PARTITIONS],
        )

    def test_an_image_that_is_not_a_sparse_image_is_taken_as_it_is(self):
        raw = self.images / "raw.img"
        raw.write_bytes(b"RAW!" * 100)
        self.assertEqual(disk.raw_size(raw), 400)
        sparse(self.images / "sparse.img", (disk.RAW, BLOCK, b"r" * BLOCK), (disk.SKIP, BLOCK, b""))
        self.assertEqual(disk.raw_size(self.images / "sparse.img"), 2 * BLOCK)

    def test_a_chunk_that_is_not_known_stops_the_build(self):
        sparse(self.images / "super.img", (0xCAC5, BLOCK, b"x" * BLOCK))
        for _name, filename, _blank in disk.PARTITIONS:
            if filename and filename != "super.img":
                (self.images / filename).write_bytes(b"x")
        with self.assertRaises(RuntimeError):
            disk.build(self.images, self.root / "base.img")


if __name__ == "__main__":
    unittest.main()
