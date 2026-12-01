"""Small git repositories for tests."""

import subprocess
from collections.abc import Sequence
from pathlib import Path

IDENTITY = ("-c", "user.name=tests", "-c", "user.email=tests@example.invalid")


def run(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), *IDENTITY, *args],
        capture_output=True,
        text=True,
        check=True,
        stdin=subprocess.DEVNULL,
    )
    return result.stdout


def repository(path: Path, branch: str = "master") -> Path:
    path.mkdir(parents=True)
    run(path, "init", "-q", "-b", branch)
    return path


def commit(repo: Path, message: str) -> str:
    run(repo, "add", "-A")
    run(repo, "commit", "-q", "--allow-empty", "-m", message)
    return run(repo, "rev-parse", "HEAD").strip()


def posts(repo: Path, messages: Sequence[str], name: str = "m") -> list[str]:
    """One commit per message, each replacing the file ``name``: the lore layout."""
    commits: list[str] = []
    for message in messages:
        (repo / name).write_text(message)
        commits.append(commit(repo, message))
    return commits
