"""Small git repositories for tests."""

import json
import os
import re
import subprocess
from collections.abc import Sequence
from pathlib import Path

from lpexpert.store import Announcement, Fix, number

IDENTITY = ("-c", "user.name=tests", "-c", "user.email=tests@example.invalid")


def run(repo: Path, *args: str, when: str | None = None) -> str:
    """Run git in ``repo``, as at the date ``when``: a commit made then is dated then."""
    dated = {"GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when} if when else {}
    result = subprocess.run(
        ["git", "-C", str(repo), *IDENTITY, *args],
        capture_output=True,
        text=True,
        check=True,
        stdin=subprocess.DEVNULL,
        env={**os.environ, **dated},
    )
    return result.stdout


def repository(path: Path, branch: str = "master") -> Path:
    path.mkdir(parents=True)
    run(path, "init", "-q", "-b", branch)
    return path


def commit(repo: Path, message: str, when: str | None = None) -> str:
    run(repo, "add", "-A")
    run(repo, "commit", "-q", "--allow-empty", "-m", message, when=when)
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
# The date of the commits `ack_like` makes, so that their hashes are the same in every run. At
# it the follow-up is abbreviated to digits alone, which the index once took for a number: a
# change to what those commits hold needs a date at which that holds again.
WHEN = "1700000679 +0000"


def ack_like(path: Path, branch: str = "b1") -> dict[str, str]:
    """A remote in the shape of ACK: a shared history, a branch that fixed a bug between two
    releases, and one that took the fix as a backport under its own hash, changed the
    configuration, and has two releases of its own."""
    source = repository(path, branch)
    (source / ".gitignore").write_text("*.o\n")
    (source / "Makefile").write_text(MAKEFILE.format(major=6, minor=1, level=5))
    (source / "a.c").write_text("int broken(void) { return 1; }\n")
    (source / GKI_CONFIG).parent.mkdir(parents=True)
    (source / GKI_CONFIG).write_text("CONFIG_A=y\nCONFIG_D=y\n")
    root = commit(
        source,
        f"Import the driver\n\nBug: 123456789012345\nReferences: {ELSEWHERE}\n",
        when=WHEN,
    )
    run(source, "tag", "b1_r1")
    (source / "a.c").write_text("int fixed(void) { return 0; }\n")
    fix = commit(source, "net: fix the bug\n\nCloses: https://example.invalid/1\n", when=WHEN)
    followup = commit(source, "net: fix the bug for real\n", when=WHEN)
    assert followup[:12].isdigit(), "the follow-up is abbreviated to digits alone at WHEN"
    run(source, "branch", "b2", "b1_r1")
    run(source, "checkout", "-q", "b2")
    (source / "Makefile").write_text(MAKEFILE.format(major=6, minor=2, level=""))
    (source / "b2-only.c").write_text("int more(void) { return 2; }\n")
    (source / GKI_CONFIG).write_text("CONFIG_A=y\n")
    citer = commit(
        source,
        f'BACKPORT: net: prepare the fix\n\nFixes: {followup[:12]} ("net: fix")\n',
        when=WHEN,
    )
    run(source, "tag", "b2_r1", citer)
    run(source, "cherry-pick", "-x", fix, when=WHEN)
    backport = run(source, "rev-parse", "HEAD").strip()
    run(source, "tag", "b2_r2", backport)
    run(source, "checkout", "-q", branch)
    run(source, "branch", "elsewhere", "b1_r1")
    run(source, "tag", "b1_r2", fix)
    return {"root": root, "fix": fix, "followup": followup, "backport": backport}


def release_lists(directory: Path, source: Path, *branches: str) -> str:
    """Release lists in the published shape for the tagged releases of ``branches`` in
    ``source``. Returns the URL template that finds them."""
    directory.mkdir(parents=True, exist_ok=True)
    for branch in branches:
        tagged = run(source, "tag", "-l", f"{branch}_r*").split()
        tags = sorted((t for t in tagged if re.fullmatch(rf"{branch}_r\d+", t)), key=number)
        releases = [
            {
                "tag": tag,
                "date": f"2026-11-{index:02d}",
                "sha1": run(source, "rev-parse", f"{tag}^{{commit}}").strip(),
                "kernel_bid": str(16000 + index),
            }
            for index, tag in enumerate(tags, start=1)
        ]
        document = {
            "name": branch,
            "branches": [{"name": branch, "kernel_version": "6.1.5", "releases": releases}],
        }
        name = f"gki-{branch}-release-builds.json"
        (directory / name).write_text(json.dumps(document, indent=2))
    return f"file://{directory}/gki-{{series}}-release-builds.json"


def announcing(*commits: str) -> Announcement:
    """An announcement that names ``commits`` as the ones that fixed the bug."""
    return Announcement(
        id="CVE-2026-0001",
        rejected=False,
        title="net: a bug",
        description="A bug is fixed.",
        fixes=tuple(Fix(None, None, "6.1.5", commit) for commit in commits),
        files=("a.c",),
        message_id="<1@lists.linux.dev>",
        date="2026-11-01",
        digest="1",
    )
