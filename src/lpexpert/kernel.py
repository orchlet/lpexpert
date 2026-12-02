"""The ACK clone, one worktree per branch, and what each branch's history carries."""

import logging
import re
from collections.abc import Iterable, Iterator, Mapping, Sequence
from os import PathLike
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from . import gki
from .git import git, git_bytes, run_git
from .store import Release, Store

logger = logging.getLogger(__name__)

GKI_CONFIG = "arch/arm64/configs/gki_defconfig"

_HASH = re.compile(r"(?<![0-9a-z])[0-9a-f]{11,40}(?![0-9a-z])", re.ASCII)
_BACKPORT = re.compile(r"(?:commit |Upstream commit )([0-9a-f]{11,40})(?= upstream|\)| ?\])")
_VERSION = re.compile(r"^(VERSION|PATCHLEVEL|SUBLEVEL|EXTRAVERSION) = *(.*)$", re.M)


class KernelSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    url: str = "https://android.googlesource.com/kernel/common"
    releases: str = gki.LIST
    branches: tuple[str, ...] = (
        "android16-6.12-2025-09",
        "android16-6.12-2025-12",
        "android16-6.12-2026-09",
        "android17-6.18-2026-09",
    )


def _named(message: str) -> Iterator[tuple[str, bool]]:
    """Each commit a message names, as written, with whether the commit is a backport of it.

    A backport names its source: ``(cherry picked from commit X)``, ``commit X upstream.``,
    or ``[ Upstream commit X ]``. Anything else only cites the commit, as a ``Fixes:`` tag does.
    """
    backports = set(_BACKPORT.findall(message))
    for match in _HASH.finditer(message):
        if not match[0].isdigit():
            yield match[0], match[0] in backports


def _messages(revisions: str, repository: Path) -> Iterator[tuple[str, str]]:
    """Each commit of a range that names commits, with its message."""
    output = git(
        "log",
        "--extended-regexp",
        "--grep=[0-9a-f]{11,40}",
        "--format=%x00%H%n%B",
        revisions,
        repo=repository,
        errors="replace",
    )
    for record in output.split("\0")[1:]:
        commit, _, message = record.partition("\n")
        yield commit, message


def _settings(text: str) -> dict[str, str]:
    """The values a kernel configuration assigns, with ``n`` for what it leaves out."""
    settings: dict[str, str] = {}
    for line in text.splitlines():
        name, separator, value = line.partition("=")
        if line.startswith("# CONFIG_") and line.endswith(" is not set"):
            settings[line[2 : -len(" is not set")]] = "n"
        elif separator and name.startswith("CONFIG_"):
            settings[name] = value
    return settings


class Branch:
    """One branch as it stands: its worktree, its version, and the upstream commits it carries."""

    def __init__(self, trees: KernelTrees, name: str) -> None:
        repository = trees.repository
        self.name = name
        self.worktree = trees.worktree(name)
        self.version = trees.version(name)
        self.blobs = trees.blobs(name)
        self._repository = repository
        self._commits = set(run_git("rev-list", name, repo=repository).stdout.split())
        self._named: dict[str, list[tuple[str, str, bool]]] = {}
        for upstream, commit, backport in trees.store.backports():
            if commit.encode() in self._commits:
                self._named.setdefault(upstream[:11], []).append((upstream, commit, backport))

    def carriers(self, commits: Iterable[str]) -> dict[str, str]:
        """Map each commit, spelled as an announcement spells it, to the commit carrying it.

        A branch carries a commit with itself or with a backport of it. Commits the branch
        lacks are left out.
        """
        return self._carrying(commits, backports_only=True)

    def citations(self, commits: Iterable[str]) -> dict[str, str]:
        """The same, counting a commit of the branch that only cites the commit as well."""
        return self._carrying(commits, backports_only=False)

    def _carrying(self, commits: Iterable[str], *, backports_only: bool) -> dict[str, str]:
        spellings = sorted(set(commits))
        full = self._full([spelling for spelling in spellings if len(spelling) < 40])
        carried: dict[str, str] = {}
        for spelling in spellings:
            commit = spelling if len(spelling) == 40 else full.get(spelling)
            if commit is not None and commit.encode() in self._commits:
                carried[spelling] = commit
            elif (namer := self._named_by(spelling, backports_only)) is not None:
                carried[spelling] = namer
        return carried

    def _full(self, spellings: Sequence[str]) -> dict[str, str]:
        """Full hashes of abbreviated spellings that name a commit of the clone."""
        request = "".join(f"{spelling}\n" for spelling in spellings).encode()
        answer = git_bytes(
            "cat-file",
            "--batch-check=%(objectname) %(objecttype)",
            repo=self._repository,
            data=request,
        ).stdout.decode()
        full: dict[str, str] = {}
        for spelling, line in zip(spellings, answer.splitlines(), strict=True):
            name, _, kind = line.partition(" ")
            if kind == "commit":
                full[spelling] = name
        return full

    def _named_by(self, spelling: str, backports_only: bool) -> str | None:
        """A commit of the branch that names ``spelling``, as a backport of it or at all."""
        return next(
            (
                commit
                for upstream, commit, backport in self._named.get(spelling[:11], ())
                if (backport or not backports_only)
                and (spelling.startswith(upstream) or upstream.startswith(spelling))
            ),
            None,
        )


class KernelTrees:
    """The ACK clone at ``root/common.git`` with a worktree per branch beside it."""

    def __init__(self, root: str | PathLike[str], settings: KernelSettings, store: Store) -> None:
        self.repository = Path(root) / "common.git"
        self.settings = settings
        self.store = store
        self._blobs: dict[str, dict[str, str]] = {}
        self._configs: dict[str, dict[str, str]] = {}
        self._config_texts: dict[str, str] = {}

    def worktree(self, branch: str) -> Path:
        return self.repository.parent / branch

    def blobs(self, name: str) -> dict[str, str]:
        """The blob of every file at the tip of branch ``name``."""
        if name not in self._blobs:
            listing = git(
                "ls-tree",
                "-r",
                "-z",
                "--format=%(objectname)%x09%(path)",
                name,
                repo=self.repository,
            )
            self._blobs[name] = dict(
                entry.split("\t", 1)[::-1] for entry in listing.split("\0") if entry
            )
        return self._blobs[name]

    def config_text(self, name: str) -> str:
        """The GKI configuration file of branch ``name`` as the tree has it."""
        if name not in self._config_texts:
            self._config_texts[name] = git("show", f"{name}:{GKI_CONFIG}", repo=self.repository)
        return self._config_texts[name]

    def config(self, name: str) -> dict[str, str]:
        """The values the GKI configuration of branch ``name`` assigns."""
        if name not in self._configs:
            self._configs[name] = _settings(self.config_text(name))
        return self._configs[name]

    def version(self, branch: str) -> str:
        """The kernel version the branch builds, such as ``6.12.38``."""
        fields = dict(_VERSION.findall(git("show", f"{branch}:Makefile", repo=self.repository)))
        numbers = [fields["VERSION"], fields["PATCHLEVEL"]]
        if fields["SUBLEVEL"]:
            numbers.append(fields["SUBLEVEL"])
        return ".".join(numbers) + fields["EXTRAVERSION"]

    def branch(self, name: str) -> Branch:
        return Branch(self, name)

    def update(self) -> None:
        """Fetch the configured branches, read their release lists, reset their worktrees to the
        tips, index new commits."""
        self._fetch()
        git(
            "commit-graph", "write", "--no-progress", "--split", "--reachable", repo=self.repository
        )
        git("worktree", "prune", repo=self.repository)
        lists: dict[str, Mapping[str, list[Release]]] = {}
        for branch in self.settings.branches:
            url = gki.list_of(branch, self.settings.releases)
            if url not in lists:
                lists[url] = gki.fetch(url)
            self._releases(branch, lists[url].get(branch, []))
            path = self.worktree(branch)
            if path.is_dir():
                git("checkout", "--quiet", "--force", "--detach", branch, repo=path)
                git("clean", "-fdxq", repo=path)
            else:
                git(
                    "worktree",
                    "add",
                    "--quiet",
                    "--detach",
                    str(path),
                    branch,
                    repo=self.repository,
                )
            self._index(branch)
            logger.info("ACK %s: Linux %s", branch, self.version(branch))

    def _releases(self, branch: str, releases: Sequence[Release]) -> None:
        """Check the published releases of ``branch`` against the clone and keep them.

        A release is what its tag points to. A tag that is elsewhere in the clone, or that the
        clone lacks, means the two disagree about what was shipped.
        """
        for release in releases:
            found = run_git(
                "rev-parse",
                "--verify",
                "--quiet",
                f"refs/tags/{release.tag}^{{commit}}",
                repo=self.repository,
            )
            at = found.stdout.decode().strip()
            if found.returncode != 0 or at != release.commit:
                raise RuntimeError(
                    f"the release list has {release.tag} at {release.commit}, "
                    f"but the clone has it at {at or 'nothing'}"
                )
        self.store.save_releases(branch, releases)
        logger.info(
            "ACK %s: %d releases, the newest %s",
            branch,
            len(releases),
            releases[-1].tag if releases else "none",
        )

    def _fetch(self) -> None:
        if (self.repository / "HEAD").is_file():
            git("remote", "set-url", "origin", self.settings.url, repo=self.repository)
        else:
            self.repository.parent.mkdir(parents=True, exist_ok=True)
            git("init", "--quiet", "--bare", self.repository.name, repo=self.repository.parent)
            git("remote", "add", "origin", self.settings.url, repo=self.repository)
        refspecs = [
            f"+refs/{kind}/{branch}{pattern}:refs/{kind}/{branch}{pattern}"
            for branch in self.settings.branches
            for kind, pattern in (("heads", ""), ("tags", "*"))
        ]
        git("fetch", "--quiet", "--prune", "--no-tags", "origin", *refspecs, repo=self.repository)

    def _index(self, branch: str) -> None:
        """Record the upstream commits that the commits of ``branch`` name, and which of
        those commits are backports of what they name."""
        tip = git("rev-parse", branch, repo=self.repository).strip()
        previous = self.store.sync_get(f"backports:{branch}")
        if previous == tip:
            return
        rewrote = previous is None or (
            run_git("merge-base", "--is-ancestor", previous, tip, repo=self.repository).returncode
            != 0
        )
        revisions = tip if rewrote else f"{previous}..{tip}"
        messages = list(_messages(revisions, self.repository))
        self.store.save_backports(
            (upstream, commit, backport)
            for commit, message in messages
            for upstream, backport in _named(message)
        )
        self.store.sync_set(f"backports:{branch}", tip)
        logger.info("ACK %s: %d commits naming others indexed", branch, len(messages))
