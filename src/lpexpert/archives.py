"""Unpacking what Google's repository serves. An archive is data: every entry goes where its
name under the archive's root says, with the bits it carries, and nowhere else; a link links
to what the archive holds, or the archive is refused."""

import stat
import tarfile
import zipfile
from pathlib import Path, PurePosixPath


def _inside(name: str, drop: int) -> tuple[str, ...] | None:
    """The directories and file an entry names once ``drop`` leading directories are left
    out: None for a directory, for one that would end up outside, or for nothing."""
    parts = PurePosixPath(name).parts[drop:]
    if not parts or name.endswith("/") or ".." in parts:
        return None
    return parts


def unzip(archive: Path, directory: Path, drop: int = 1, under: tuple[str, ...] = ()) -> None:
    """Unpack a zip archive into ``directory``, keeping only what lies under ``under`` when
    it is named and dropping ``drop`` leading directories of every entry."""
    with zipfile.ZipFile(archive) as zipped:
        for member in zipped.infolist():
            if under and PurePosixPath(member.filename).parts[: len(under)] != under:
                continue
            parts = _inside(member.filename, drop)
            if parts is not None:
                target = directory.joinpath(*parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                if (member.external_attr >> 16) & 0o170000 == stat.S_IFLNK:
                    link = zipped.read(member).decode()
                    if not (target.parent / link).resolve().is_relative_to(directory.resolve()):
                        raise RuntimeError(
                            f"{member.filename} links to {link}, outside the archive"
                        )
                    target.symlink_to(link)
                    continue
                target.write_bytes(zipped.read(member))
                target.chmod((member.external_attr >> 16) & 0o777 or 0o644)


def untar(archive: Path, directory: Path, drop: int = 1) -> None:
    """The same for a tar archive, compressed or not, with its symlinks."""
    with tarfile.open(archive) as packed:
        for member in packed:
            parts = _inside(member.name, drop)
            if parts is None:
                continue
            member.name = "/".join(parts)
            packed.extract(member, directory, filter="data")
