"""A bootable disk for the guest: a GPT with the partitions Cuttlefish's fstab mounts."""

import struct
import subprocess
from collections.abc import Iterator
from pathlib import Path

SECTOR, ALIGN = 512, 1 << 20
SPARSE = 0xED26FF3A
RAW, FILL, SKIP, CRC = 0xCAC1, 0xCAC2, 0xCAC3, 0xCAC4
USERDATA_MIB = 4096

# Named as Cuttlefish names them: A/B slots for what the bootloader reads, none for the rest.
# A partition with an image takes the image's size; one with none is left blank, in bytes.
# `frp` is missing from Cuttlefish's own set and system_server waits for it.
PARTITIONS: tuple[tuple[str, str | None, int], ...] = (
    ("boot_a", "boot.img", 0),
    ("init_boot_a", "init_boot.img", 0),
    ("vendor_boot_a", "vendor_boot.img", 0),
    ("misc", None, 1 << 16),
    ("frp", None, 1 << 20),
    ("metadata", None, 64 << 20),
    ("vbmeta_a", "vbmeta.img", 0),
    ("vbmeta_system_a", "vbmeta_system.img", 0),
    ("vbmeta_system_dlkm_a", "vbmeta_system_dlkm.img", 0),
    ("vbmeta_vendor_dlkm_a", "vbmeta_vendor_dlkm.img", 0),
    ("super", "super.img", 0),
    ("userdata", "userdata.img", 0),
)

type Piece = tuple[str, Path | None, int, int]


def raw_size(path: Path) -> int:
    """The size of an Android sparse image once uns parsed, or that of a raw image."""
    with open(path, "rb") as image:
        header = image.read(28)
    if len(header) < 28 or struct.unpack_from("<I", header)[0] != SPARSE:
        return path.stat().st_size
    block, blocks = struct.unpack_from("<II", header, 12)
    return block * blocks


def _pieces(path: Path) -> Iterator[tuple[int, bytes]]:
    """What to write into the disk for an image: the chunks of an Android sparse image that
    carry something other than zeros, or of a raw image successive pieces of 4 MiB, each with
    its offset from the start of the image. Zeros are left to the hole in the file, so the
    disk stays small on the host."""
    with open(path, "rb") as image:
        header = image.read(28)
        if len(header) < 28 or struct.unpack_from("<I", header)[0] != SPARSE:
            image.seek(0)
            at = 0
            for data in iter(lambda: image.read(4 << 20), b""):
                yield from _piece(at, data)
                at += len(data)
            return
        block, _blocks, chunks = struct.unpack_from("<III", header, 12)
        at = 0
        for _ in range(chunks):
            kind, _reserved, blocks, total = struct.unpack("<HHII", image.read(12))
            data = image.read(total - 12)
            size = blocks * block
            if kind == RAW:
                yield from _piece(at, data)
            elif kind == FILL:
                yield from _piece(at, data[:4] * (size // 4))
            elif kind not in (SKIP, CRC):
                raise RuntimeError(f"{path.name}: unknown sparse chunk {kind:#x}")
            at += size


def _piece(at: int, data: bytes) -> Iterator[tuple[int, bytes]]:
    if data.count(0) != len(data):
        yield at, data


def layout(images: Path, blank_userdata: bool = False) -> list[Piece]:
    """Where each partition lies: its name, its image or None, its offset, and its size."""
    placed: list[Piece] = []
    at = ALIGN
    for name, filename, blank in PARTITIONS:
        image = images / filename if filename else None
        if filename == "userdata.img" and blank_userdata:
            image, blank = None, USERDATA_MIB << 20
        size = raw_size(image) if image is not None else blank
        size = -(-size // ALIGN) * ALIGN
        placed.append((name, image, at, size))
        at += size
    return placed


def build(images: Path, output: Path, blank_userdata: bool = False) -> list[Piece]:
    """Write the disk with every image at its offset; ``userdata`` blank on request. Returns
    the layout."""
    placed = layout(images, blank_userdata)
    total = placed[-1][3] + placed[-1][2] + ALIGN
    output.parent.mkdir(parents=True, exist_ok=True)
    with open(output, "wb") as disk:
        disk.truncate(total)
    table = "label: gpt\nunit: sectors\n" + "".join(
        f"name={name}, start={offset // SECTOR}, size={size // SECTOR},"
        " type=0FC63DAF-8483-4772-8E79-3D69D8477DE4\n"
        for name, _image, offset, size in placed
    )
    subprocess.run(
        ["sfdisk", "--quiet", str(output)], input=table.encode(), check=True, capture_output=True
    )
    with open(output, "r+b") as disk:
        for _name, image, offset, _size in placed:
            if image is None:
                continue
            for within, data in _pieces(image):
                disk.seek(offset + within)
                disk.write(data)
    return placed
