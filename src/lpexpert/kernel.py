"""The ACK clone, one worktree per branch, and what each branch's history holds at each release."""

import logging
import re
import sys
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from os import PathLike
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from . import gki
from .git import git, git_bytes, run_git
from .store import Release, Store

logger = logging.getLogger(__name__)

GKI_CONFIG = "arch/arm64/configs/gki_defconfig"
# Paths per lookup: git takes them on stdin, and this many keep one call short.
LOOKUPS = 5000

_HASH = re.compile(r"(?<![0-9a-z])[0-9a-f]{11,40}(?![0-9a-z])", re.ASCII)
_BACKPORT = re.compile(r"(?:commit |Upstream commit )([0-9a-f]{11,40})(?= upstream|\)| ?\])")
_VERSION = re.compile(r"^(VERSION|PATCHLEVEL|SUBLEVEL|EXTRAVERSION) = *(.*)$", re.M)
# Says in the store up to which tip the commits of a branch that name others are indexed. The
# name changes when what is indexed changes, and every branch is then read whole again.
INDEXED = "backports.2:{}"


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


@dataclass(frozen=True)
class Landing:
    """Where the history of a branch first has a commit an announcement lists.

    ``carried`` is the index of the first revision that has the commit, itself or as a
    backport, and ``carrier`` the commit there. ``cited`` is the same for a commit that only
    names it. An index past the last revision means the branch has neither.
    """

    carried: int
    carrier: str | None
    cited: int
    citer: str | None


@dataclass(frozen=True)
class Scene:
    """A CVE's affected files and listed commits as one revision of a branch has them.

    ``files`` holds the blob of each affected file, None where the revision has no such file.
    ``carried`` and ``cited`` say, for each listed commit, whether the revision has it.
    """

    files: tuple[str | None, ...]
    carried: tuple[bool, ...]
    cited: tuple[bool, ...]

    def same(self, other: Scene) -> bool:
        """Whether the two revisions show the same affected code and the same listed commits."""
        return self.files == other.files and self.carried == other.carried


def _named(message: str) -> Iterator[tuple[str, bool]]:
    """Each commit a message names, as written, with whether the commit is a backport of it.

    A backport names its source: ``(cherry picked from commit X)``, ``commit X upstream.``,
    or ``[ Upstream commit X ]``. Anything else only cites the commit, as a ``Fixes:`` tag does.
    """
    backports = set(_BACKPORT.findall(message))
    for match in _HASH.finditer(message):
        yield match[0], match[0] in backports


def _number(name: str) -> bool:
    """Whether a name may be a number and no commit: digits alone, shorter than a hash. The
    abbreviation of a commit may be digits alone too, and only the clone can tell the two."""
    return name.isdigit() and len(name) < 40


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
    """One branch as a line of revisions, its releases from the oldest on, and what its history
    holds at each of them.

    A branch that has no release has its tip as the only revision.
    """

    def __init__(self, trees: KernelTrees, name: str) -> None:
        self.name = name
        self.worktree = trees.worktree(name)
        self.releases = trees.store.releases(name)
        tip = git("rev-parse", name, repo=trees.repository).strip()
        self.revisions = self.releases or [Release(name, "", tip, 0)]
        self._trees = trees

    def index(self, revision: str) -> int:
        """Where a release tag, or the name of the branch, sits among the revisions."""
        return next(i for i, release in enumerate(self.revisions) if release.tag == revision)

    def landing(self, commits: Sequence[str]) -> dict[str, Landing]:
        return self._trees.landing(self, commits)

    def scene(self, index: int, files: Sequence[str], commits: Sequence[str]) -> Scene:
        """A CVE's affected files and listed commits as revision ``index`` has them."""
        landings = self.landing(commits)
        return Scene(
            tuple(self._trees.blobs_at(self.revisions[index].commit, files).values()),
            tuple(landings[commit].carried <= index for commit in commits),
            tuple(landings[commit].cited <= index for commit in commits),
        )

    def prefetch(self, wanted: Iterable[tuple[int, Sequence[str]]]) -> None:
        """Look up, for each ``(revision index, files)``, the files at that revision and at every
        older one, in as few git calls as can be."""
        paths: list[set[str]] = [set() for _ in self.revisions]
        for newest, files in wanted:
            for index in range(newest + 1):
                paths[index].update(files)
        for index, some in enumerate(paths):
            self._trees.blobs_at(self.revisions[index].commit, some)

    def version(self, index: int) -> str:
        """The kernel version the revision builds, such as ``6.12.38``."""
        return self._trees.version(self.revisions[index].commit)

    def config_text(self, index: int) -> str:
        return self._trees.config_text(self.revisions[index].commit)

    def config(self, index: int) -> dict[str, str]:
        """The values the GKI configuration assigns at the revision."""
        return self._trees.config(self.revisions[index].commit)

    def checkout(self, index: int) -> None:
        """Put the branch's worktree at the revision, without what was done in it before."""
        git(
            "checkout",
            "--quiet",
            "--force",
            "--detach",
            self.revisions[index].commit,
            repo=self.worktree,
        )
        git("clean", "-fdxq", repo=self.worktree)


class KernelTrees:
    """The ACK clone at ``root/common.git`` with a worktree per branch beside it."""

    def __init__(self, root: str | PathLike[str], settings: KernelSettings, store: Store) -> None:
        self.repository = Path(root) / "common.git"
        self.settings = settings
        self.store = store
        self._blobs: dict[str, dict[str, str | None]] = {}
        self._configs: dict[str, dict[str, str]] = {}
        self._config_texts: dict[str, str] = {}
        self._hashes: dict[str, str] = {}
        self._versions: dict[str, str] = {}
        self._namers: dict[str, list[tuple[str, str, bool]]] = {}
        self._landed: dict[str, dict[str, Landing]] = {}
        self._arrived: dict[str, dict[str, int]] = {}

    def worktree(self, branch: str) -> Path:
        return self.repository.parent / branch

    def blobs_at(self, commit: str, paths: Iterable[str]) -> dict[str, str | None]:
        """The blob of each path at ``commit``, in the order given; None where it is no file."""
        known = self._blobs.setdefault(commit, {})
        wanted = {path for path in paths if path not in known}
        some = sorted(wanted)
        for at in range(0, len(some), LOOKUPS):
            batch = some[at : at + LOOKUPS]
            request = "".join(f"{commit}:{path}\n" for path in batch).encode()
            answer = git_bytes(
                "cat-file",
                "--batch-check=%(objectname) %(objecttype)",
                repo=self.repository,
                data=request,
            ).stdout
            for path, line in zip(batch, answer.decode().splitlines(), strict=True):
                name, _, kind = line.partition(" ")
                known[path] = sys.intern(name) if kind == "blob" else None
        return {path: known[path] for path in paths}

    def full(self, spellings: Sequence[str]) -> dict[str, str]:
        """Full hashes of abbreviated spellings that name a commit of the clone."""
        missing = [spelling for spelling in spellings if spelling not in self._hashes]
        if missing:
            request = "".join(f"{spelling}\n" for spelling in missing).encode()
            answer = git_bytes(
                "cat-file",
                "--batch-check=%(objectname) %(objecttype)",
                repo=self.repository,
                data=request,
            ).stdout
            for spelling, line in zip(missing, answer.decode().splitlines(), strict=True):
                name, _, kind = line.partition(" ")
                if kind == "commit":
                    self._hashes[spelling] = name
        return {
            spelling: self._hashes[spelling] for spelling in spellings if spelling in self._hashes
        }

    def landing(self, branch: Branch, commits: Sequence[str]) -> dict[str, Landing]:
        """Where each commit, spelled as an announcement spells it, first is in the history of
        ``branch``; each spelling is looked up once, for as long as the clone stands still.

        A branch has a commit with itself or with a backport of it, and the oldest release
        that does is where it lands.
        """
        known = self._landed.setdefault(branch.name, {})
        fresh = sorted(spelling for spelling in set(commits) if spelling not in known)
        if fresh:
            found = self.arrivals(branch)
            nowhere = len(branch.revisions)
            full = self.full([spelling for spelling in fresh if len(spelling) < 40])
            for spelling in fresh:
                itself = full.get(spelling, spelling)
                copies: list[tuple[int, str | None]] = []
                mentions: list[tuple[int, str | None]] = []
                if itself in found:
                    copies.append((found[itself], itself))
                for upstream, commit, backport in self.namers(spelling[:11]):
                    if commit in found and (
                        spelling.startswith(upstream) or upstream.startswith(spelling)
                    ):
                        (copies if backport else mentions).append((found[commit], commit))
                here = min(copies, default=(nowhere, None))
                there = min(mentions, default=(nowhere, None))
                known[spelling] = Landing(*here, *there)
        return {spelling: known[spelling] for spelling in commits}

    def namers(self, prefix: str) -> list[tuple[str, str, bool]]:
        """The commits whose message names a commit spelled ``prefix*``, asked of the store once
        per prefix."""
        if prefix not in self._namers:
            self._namers[prefix] = self.store.namers(prefix)
        return self._namers[prefix]

    def arrivals(self, branch: Branch) -> dict[str, int]:
        """For each commit a branch's history can be asked about: the index of the first revision
        that has it.

        That is every commit the branch has that names another, that another names in full, or
        that an announcement lists, spelled in full. Computing this reads the whole history of
        the branch once; the commits after the oldest release are few, and the oldest release
        itself has more than a million.
        """
        if branch.name not in self._arrived:
            spelled = self.store.watched()
            full = self.full(sorted(spelling for spelling in spelled if len(spelling) < 40))
            wanted = {
                commit.encode()
                for commit in (*full.values(), *(s for s in spelled if len(s) == 40))
            }
            first: dict[str, int] = {}
            older: list[str] = []
            for index, release in enumerate(branch.revisions):
                found = run_git("rev-list", release.commit, *older, repo=self.repository)
                for commit in found.stdout.split():
                    if commit in wanted:
                        first.setdefault(commit.decode(), index)
                older = [f"^{release.commit}"]
            self._arrived[branch.name] = first
        return self._arrived[branch.name]

    def config_text(self, revision: str) -> str:
        """The GKI configuration file as a revision of the clone has it."""
        if revision not in self._config_texts:
            self._config_texts[revision] = git(
                "show", f"{revision}:{GKI_CONFIG}", repo=self.repository
            )
        return self._config_texts[revision]

    def config(self, revision: str) -> dict[str, str]:
        """The values the GKI configuration assigns at a revision."""
        if revision not in self._configs:
            self._configs[revision] = _settings(self.config_text(revision))
        return self._configs[revision]

    def version(self, revision: str) -> str:
        """The kernel version a revision builds, such as ``6.12.38``."""
        if revision not in self._versions:
            fields = dict(
                _VERSION.findall(git("show", f"{revision}:Makefile", repo=self.repository))
            )
            numbers = [fields["VERSION"], fields["PATCHLEVEL"]]
            if fields["SUBLEVEL"]:
                numbers.append(fields["SUBLEVEL"])
            self._versions[revision] = ".".join(numbers) + fields["EXTRAVERSION"]
        return self._versions[revision]

    def branch(self, name: str) -> Branch:
        return Branch(self, name)

    def update(self) -> None:
        """Fetch the configured branches, read their release lists, reset their worktrees to the
        tips, index new commits."""
        self._forget()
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

    def _forget(self) -> None:
        """Drop what was looked up in the clone as it was."""
        self._blobs.clear()
        self._configs.clear()
        self._config_texts.clear()
        self._hashes.clear()
        self._versions.clear()
        self._namers.clear()
        self._landed.clear()
        self._arrived.clear()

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
        previous = self.store.sync_get(INDEXED.format(branch))
        if previous == tip:
            return
        rewrote = previous is None or (
            run_git("merge-base", "--is-ancestor", previous, tip, repo=self.repository).returncode
            != 0
        )
        revisions = tip if rewrote else f"{previous}..{tip}"
        messages = list(_messages(revisions, self.repository))
        rows = [
            (upstream, commit, backport)
            for commit, message in messages
            for upstream, backport in _named(message)
        ]
        numbers = sorted({upstream for upstream, _, _ in rows if _number(upstream)})
        named = self.full(numbers)
        self.store.save_backports(row for row in rows if not _number(row[0]) or row[0] in named)
        self.store.sync_set(INDEXED.format(branch), tip)
        logger.info("ACK %s: %d commits naming others indexed", branch, len(messages))
