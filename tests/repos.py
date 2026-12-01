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


MAKEFILE = "VERSION = {major}\nPATCHLEVEL = {minor}\nSUBLEVEL = {level}\nEXTRAVERSION =\n"
ELSEWHERE = "a" * 40
GKI_CONFIG = "arch/arm64/configs/gki_defconfig"


def ack_like(path: Path, branch: str = "b1") -> dict[str, str]:
    """A remote in the shape of ACK: a shared history, a branch that fixed a bug, and one
    that backported the fix under its own hash and changed the configuration."""
    source = repository(path, branch)
    (source / ".gitignore").write_text("*.o\n")
    (source / "Makefile").write_text(MAKEFILE.format(major=6, minor=1, level=5))
    (source / "a.c").write_text("int broken(void) { return 1; }\n")
    (source / GKI_CONFIG).parent.mkdir(parents=True)
    (source / GKI_CONFIG).write_text("CONFIG_A=y\nCONFIG_D=y\n")
    root = commit(source, f"Import the driver\n\nBug: 123456789012345\nReferences: {ELSEWHERE}\n")
    run(source, "tag", "b1_r1")
    (source / "a.c").write_text("int fixed(void) { return 0; }\n")
    fix = commit(source, "net: fix the bug\n\nCloses: https://example.invalid/1\n")
    followup = commit(source, "net: fix the bug for real\n")
    run(source, "branch", "b2", "b1_r1")
    run(source, "checkout", "-q", "b2")
    (source / "Makefile").write_text(MAKEFILE.format(major=6, minor=2, level=""))
    (source / "b2-only.c").write_text("int more(void) { return 2; }\n")
    (source / GKI_CONFIG).write_text("CONFIG_A=y\n")
    commit(source, f'BACKPORT: net: prepare the fix\n\nFixes: {followup[:12]} ("net: fix")\n')
    run(source, "cherry-pick", "-x", fix)
    backport = run(source, "rev-parse", "HEAD").strip()
    run(source, "checkout", "-q", branch)
    run(source, "branch", "elsewhere", "b1_r1")
    run(source, "tag", "elsewhere_r1")
    return {"root": root, "fix": fix, "followup": followup, "backport": backport}
