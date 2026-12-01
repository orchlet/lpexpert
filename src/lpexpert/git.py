"""Running git: one helper, so every caller fails the same way."""

import subprocess
from collections.abc import Sequence
from os import PathLike
from pathlib import Path

type Repository = str | PathLike[str] | None


class GitError(RuntimeError):
    pass


def _command(args: Sequence[str], repo: Repository) -> list[str]:
    return ["git", *(["-C", str(repo)] if repo is not None else []), *args]


def run_git(*args: str, repo: Repository = None) -> subprocess.CompletedProcess[bytes]:
    """Run git and hand back its raw result; the exit code is the caller's to interpret."""
    return subprocess.run(
        _command(args, repo), stdin=subprocess.DEVNULL, capture_output=True, check=False
    )


def git(*args: str, repo: Repository = None, errors: str = "strict") -> str:
    """Run git and return its stdout as text, raising when it fails."""
    result = run_git(*args, repo=repo)
    if result.returncode != 0:
        where = Path(repo).name if repo is not None else "the working directory"
        detail = result.stderr.decode(errors="replace").strip()
        raise GitError(f"git {args[0]} in {where} failed: {detail}")
    return result.stdout.decode(errors=errors)


def git_bytes(
    *args: str, repo: Repository = None, data: bytes
) -> subprocess.CompletedProcess[bytes]:
    """Run git with ``data`` on stdin; the exit code is the caller's to interpret."""
    result = subprocess.run(_command(args, repo), input=data, capture_output=True, check=False)
    if result.returncode != 0:
        where = Path(repo).name if repo is not None else "the working directory"
        detail = result.stderr.decode(errors="replace").strip()
        raise GitError(f"git {args[0]} in {where} failed: {detail}")
    return result
