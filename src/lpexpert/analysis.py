"""Judge each CVE on each release of each branch, and assess LPE where a release is affected."""

import json
import logging
import re
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import AbstractSet, Any, cast

from orchlet import (
    AgentBackend,
    EventLoopRuntime,
    FileArtifactStore,
    FlowContext,
    agent,
    flow,
)
from orchlet.contracts import OutputCodec
from orchlet.policies import ExponentialRetry
from pydantic import BaseModel, ConfigDict, Field

from .claude import final_result
from .kernel import GKI_CONFIG, Branch, KernelTrees, Landing, Scene
from .store import (
    AFFECTED,
    NOT_AFFECTED,
    Announcement,
    Evidence,
    Fix,
    Judgment,
    LpeFindings,
    LpeRecord,
    Release,
    Store,
    Triage,
    VerdictRecord,
)

logger = logging.getLogger(__name__)

_SERIES = re.compile(r"v?(\d+)\.(\d+)")
_SYMBOL = re.compile(r"CONFIG_[A-Z0-9_]+")


class AnalysisSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    concurrency: int = Field(default=4, ge=1)
    attempts: int = Field(default=3, ge=1)
    timeout: int = Field(default=900, ge=1)
    # An assessment of the LPE potential reads the fix and the code around it at length:
    # it took from 10 to 27 minutes where a triage takes under one.
    lpe_timeout: int = Field(default=2400, ge=1)


class Answer(OutputCodec[dict[str, Any]]):
    """The JSON object an agent answers with, even when it arrives inside a code fence."""

    def decode(self, raw: str) -> dict[str, Any]:
        return cast(dict[str, Any], json.loads(raw[raw.index("{") : raw.rindex("}") + 1]))


@dataclass(frozen=True)
class Work:
    """One CVE on one release of one branch, with what the history there says about it."""

    cve: Announcement
    branch: str
    revision: Release
    fixed: str | None
    version: str
    config: str
    carriers: Mapping[str, str]
    lands: Mapping[str, str]
    citations: Mapping[str, str]
    absent: tuple[str, ...]
    verdict: Triage | None = None


@dataclass
class Tally:
    """What the agents of one branch spent, as the CLI reports it after each turn."""

    calls: int = 0
    turns: int = 0
    seconds: int = 0
    tokens_in: int = 0
    tokens_out: int = 0

    def add(self, stream: str) -> None:
        """Count what the CLI reported in the result event at the end of its ``stream``; a
        turn that printed none, cut or crashed, spent nothing as far as this says."""
        result = final_result(stream)
        if not result:
            return
        usage = cast(dict[str, Any], result.get("usage") or {})
        self.calls += 1
        self.turns += int(result.get("num_turns") or 0)
        self.seconds += int(int(result.get("duration_ms") or 0) / 1000)
        self.tokens_in += sum(
            int(usage.get(key) or 0)
            for key in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
        )
        self.tokens_out += int(usage.get("output_tokens") or 0)

    def __str__(self) -> str:
        return (
            f"{self.calls} agent calls, {self.turns} turns, {self.seconds // 60} minutes, "
            f"{self.tokens_in / 1e6:.1f}M tokens in, {self.tokens_out / 1e3:.0f}k tokens out"
        )


@dataclass(frozen=True)
class Plan:
    """One branch's share of an analysis: where its results go and which agent makes them."""

    branch: str
    store: Store
    backend: AgentBackend
    attempts: int
    timeout: int
    lpe_timeout: int
    tally: Tally = field(default_factory=Tally)


@dataclass(frozen=True)
class Job:
    """What one analysis works on."""

    analysis: AnalysisSettings
    backend: Callable[[Path], AgentBackend]
    runs: Path
    store: Store
    trees: KernelTrees
    cves: Sequence[str] = ()
    limit: int | None = None


def series(version: str) -> tuple[int, int]:
    """The kernel series a version belongs to: ``6.12.38`` and ``6.12-rc1`` are both 6.12."""
    match = _SERIES.match(version)
    assert match is not None, version
    return int(match[1]), int(match[2])


def groups(fixes: Sequence[Fix]) -> list[dict[str, str]]:
    """The commits each kernel series an announcement names fixed the bug with, by the version
    that has them.

    A fix can have several commits, and half of it fixes nothing, so the commits of one series
    stay together: a release has the fix of that series only when it has every one of them.
    """
    by_series: dict[tuple[int, int], dict[str, str]] = defaultdict(dict)
    for fix in fixes:
        if fix.fixed_version is not None and fix.fixed_commit is not None:
            by_series[series(fix.fixed_version)][fix.fixed_commit] = fix.fixed_version
    return list(by_series.values())


def commits(cve: Announcement) -> list[str]:
    """The commits an announcement lists, as written, each once."""
    return list(
        dict.fromkeys(
            commit
            for fix in cve.fixes
            for commit in (fix.introduced_commit, fix.fixed_commit)
            if commit is not None
        )
    )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _listed(versions: Iterable[str | None]) -> str:
    """The distinct versions an announcement lists, in its order."""
    return ", ".join(dict.fromkeys(version for version in versions if version is not None))


def _start(fixed: int | None, count: int) -> int:
    """The revision a CVE is judged on: the release before the first fixed one, or the newest."""
    return count - 1 if fixed is None else fixed - 1


def _fixed(cve: Announcement, branch: Branch) -> int | None:
    """The index of the first release of ``branch`` that carries a whole fix of ``cve``, or None
    when none does.

    A series fixed the bug when the release has every commit that series fixed it with. The
    fix of any one series is enough.
    """
    landings = branch.landing(commits(cve))
    whole = [max(landings[commit].carried for commit in group) for group in groups(cve.fixes)]
    first = min(whole, default=len(branch.revisions))
    return first if first < len(branch.revisions) else None


def _unintroduced(
    cve: Announcement, scene: Scene, listed: Sequence[str], own: tuple[int, int]
) -> Triage | None:
    """The verdict on a bug from a later series that a revision brings nothing of, or None.

    Every line of the announcement puts the bug in a later series than the branch's own, the
    revision has none of the affected files, and no commit of the revision carries or cites the
    one that introduced the bug. The last part matters because ACK backports features from later
    series.
    """
    later = [
        fix
        for fix in cve.fixes
        if fix.introduced_version is not None
        and fix.introduced_commit is not None
        and series(fix.introduced_version) > own
    ]
    if len(later) != len(cve.fixes) or not cve.files or any(scene.files):
        return None
    for fix in later:
        at = listed.index(fix.introduced_commit)
        if scene.carried[at] or scene.cited[at]:
            return None
    introduced = _listed(fix.introduced_version for fix in later)
    return Triage(
        NOT_AFFECTED,
        "not_introduced",
        "high",
        f"Introduced in {introduced}, a later series than this branch's, and none of the "
        "affected files is in it.",
        [Evidence("code", path, "not in this release") for path in cve.files],
    )


def _portable(item: Evidence, cve: Announcement) -> bool:
    """Whether an item of evidence says the same wherever the code is the same."""
    if item.kind != "commit":
        return item.kind in ("code", "config")
    return any(
        item.ref.startswith(commit) or commit.startswith(item.ref) for commit in commits(cve)
    )


def _holds(
    evidence: Sequence[Evidence],
    cve: Announcement,
    there: Scene,
    there_config: Mapping[str, str],
    here: Scene,
    here_config: Mapping[str, str],
) -> bool:
    """Whether a decision made at one revision says the same at another.

    It does when it rests on nothing but the affected files, the commits the announcement
    lists, and configuration symbols, and all of those are the same at both. The same code under
    the same configuration is affected the same way.
    """
    symbols = [_SYMBOL.match(item.ref) for item in evidence if item.kind == "config"]
    return (
        all(_portable(item, cve) for item in evidence)
        and all(
            match and here_config.get(match[0]) == there_config.get(match[0]) for match in symbols
        )
        and here.same(there)
    )


def _judged(
    cve: Announcement,
    index: int,
    here: Scene,
    branch: Branch,
    listed: Sequence[str],
    made: Sequence[tuple[Branch, Judgment]],
) -> tuple[Judgment, str] | None:
    """What an agent decided about ``cve`` that says the same at revision ``index`` of
    ``branch``, with who gets the credit: a judgment made there, or one made on another release
    or branch that holds there. None when there is neither."""
    tag = branch.revisions[index].tag
    mine = [judgment for other, judgment in made if other is branch and judgment.revision == tag]
    if mine:
        return mine[0], "agent"
    for other, judgment in made:
        if (other is branch and judgment.revision == tag) or judgment.revision not in {
            release.tag for release in other.revisions
        }:
            continue
        at = other.index(judgment.revision)
        there = other.scene(at, cve.files, listed)
        if _holds(
            judgment.triage.evidence,
            cve,
            there,
            other.config(at),
            here,
            branch.config(index),
        ):
            return judgment, "agent" if other is branch else f"agent on {other.name}"
    return None


def _work(
    cve: Announcement,
    branch: Branch,
    index: int,
    fixed: str | None,
    scene: Scene,
    landings: Mapping[str, Landing],
) -> Work:
    """One CVE on one release, as the agent that judges it there gets it."""
    count = len(branch.revisions)
    listed = commits(cve)
    return Work(
        cve,
        branch.name,
        branch.revisions[index],
        fixed,
        branch.version(index),
        branch.config_text(index),
        {
            commit: carrier
            for commit in listed
            if landings[commit].carried <= index
            and (carrier := landings[commit].carrier) is not None
        },
        {
            commit: branch.revisions[landings[commit].carried].tag
            for commit in listed
            if index < landings[commit].carried < count
        },
        {
            commit: citer
            for commit in listed
            if landings[commit].carried > index >= landings[commit].cited
            and (citer := landings[commit].citer) is not None
        },
        tuple(path for path, blob in zip(cve.files, scene.files, strict=True) if blob is None),
    )


def _judge(
    cve: Announcement,
    fixed: int | None,
    branch: Branch,
    made: Sequence[tuple[Branch, Judgment]],
    afresh: bool = False,
) -> tuple[VerdictRecord | None, Work | None]:
    """The verdict that the history and the judgments made already add up to, or the release
    that still needs an agent.

    With ``afresh``, the release the CVE is judged on goes to the agent whatever was decided
    there before; the older releases still take what was decided on them.
    """
    count = len(branch.revisions)
    listed = commits(cve)
    landings = branch.landing(listed)
    fixed_tag = None if fixed is None else branch.revisions[fixed].tag
    if fixed == 0:
        whole = next(
            group
            for group in groups(cve.fixes)
            if all(landings[commit].carried == 0 for commit in group)
        )
        versions = ", ".join(whole.values())
        return (
            VerdictRecord(
                cve.id,
                branch.name,
                Triage(
                    NOT_AFFECTED,
                    "fixed",
                    "high",
                    f"The first release of the branch already carries the fix of {versions}.",
                    [
                        Evidence("commit", carrier, f"the fix of {version}")
                        for commit, version in whole.items()
                        if (carrier := landings[commit].carrier) is not None
                    ],
                ),
                branch.revisions[0].tag,
                None,
                fixed_tag,
                "git",
                cve.digest,
                None,
                _now(),
            ),
            None,
        )
    start = _start(fixed, count)
    by = "git"
    newest: Triage | None = None
    session: str | None = None
    for index in range(start, -1, -1):
        scene = branch.scene(index, cve.files, listed)
        triage = _unintroduced(cve, scene, listed, series(branch.version(index)))
        if triage is None:
            decided = (
                None
                if afresh and index == start
                else _judged(cve, index, scene, branch, listed, made)
            )
            if decided is None:
                return None, _work(cve, branch, index, fixed_tag, scene, landings)
            judgment, source = decided
            triage, session = judgment.triage, judgment.session_id
            by = by if by != "git" else source
        if newest is None:
            newest = triage
        if triage.status != NOT_AFFECTED:
            tag = branch.revisions[index].tag
            return (
                VerdictRecord(
                    cve.id,
                    branch.name,
                    triage,
                    tag,
                    tag if triage.status == AFFECTED else None,
                    fixed_tag,
                    by,
                    cve.digest,
                    session,
                    _now(),
                ),
                None,
            )
    assert newest is not None
    return (
        VerdictRecord(
            cve.id,
            branch.name,
            newest,
            branch.revisions[start].tag,
            None,
            fixed_tag,
            by,
            cve.digest,
            session,
            _now(),
        ),
        None,
    )


def _assessment(
    cve: Announcement,
    verdict: VerdictRecord,
    branch: Branch,
    made: Sequence[tuple[Branch, Judgment]],
    assessed: Mapping[str, Mapping[str, LpeRecord]],
    store: Store,
) -> Work | None:
    """The LPE assessment an affected verdict still needs, or None when it has one.

    An assessment made for another release, on this branch or on another, is taken over when
    what it rests on is the same at both.
    """
    index = branch.index(verdict.revision)
    listed = commits(cve)
    scene = branch.scene(index, cve.files, listed)
    earlier = assessed.get(branch.name, {}).get(cve.id)
    if earlier is not None and earlier.revision == verdict.revision:
        return None
    for other, judgment in made:
        found = assessed.get(other.name, {}).get(cve.id)
        if (
            judgment.triage.status != AFFECTED
            or found is None
            or found.revision != judgment.revision
        ):
            continue
        at = other.index(found.revision)
        if _holds(
            found.findings.evidence,
            cve,
            other.scene(at, cve.files, listed),
            other.config(at),
            scene,
            branch.config(index),
        ):
            store.save_lpe(replace(found, branch=branch.name, revision=verdict.revision))
            return None
    item = _work(cve, branch, index, verdict.fixed, scene, branch.landing(listed))
    return replace(item, verdict=verdict.triage)


def _alike(before: VerdictRecord, after: VerdictRecord) -> bool:
    return (
        before.triage == after.triage
        and before.revision == after.revision
        and before.last_affected == after.last_affected
        and before.fixed == after.fixed
    )


def _todo(
    store: Store, name: str, cves: Sequence[str], opened: AbstractSet[str]
) -> dict[str, Announcement]:
    """The CVEs a branch judges, the most urgent first.

    Named CVEs are the only ones. With CVEs opened in this run, only they go on. Otherwise a
    CVE is taken when it has no verdict, when its affected verdict has no LPE assessment yet,
    or when its verdict names no fixed release: a new release can move the release that verdict
    is made on.
    """
    if cves:
        found = [cve for cve in store.announcements(cves) if not cve.rejected]
        assert len(found) == len(set(cves)), "every named CVE is in the database and not rejected"
        return {cve.id: cve for cve in found}
    if opened:
        return {cve.id: cve for cve in store.announcements(sorted(opened)) if not cve.rejected}
    moving = [cve_id for cve_id, one in store.verdicts(name).items() if one.fixed is None]
    todo = {cve.id: cve for cve in (*store.unassessed(name), *store.pending(name))}
    for cve in store.announcements(moving):
        todo.setdefault(cve.id, cve)
    return todo


def prepare(
    trees: KernelTrees,
    name: str,
    store: Store,
    cves: Sequence[str] = (),
    limit: int | None = None,
    opened: AbstractSet[str] = frozenset(),
) -> list[Work]:
    """Decide what needs an agent on one branch; return it, the most urgent first.

    Only the CVEs in ``opened`` are looked at when there are any: their agents ran earlier in
    this run and left a question open.

    A CVE is judged on the release before the first one that carries the whole fix, or on the
    newest release when none does. The history settles it there, or what an agent decided
    there, or what an agent decided on another release or branch that holds there. A judgment
    that the release is not affected has to hold for every older release too, or the older
    release is judged as well: that is what lets the verdict say whether the branch was ever
    affected.

    What goes to the agent is what gets no verdict this way, and an affected verdict whose LPE
    assessment is missing or was made for other code. At most ``limit`` CVEs go, not counting
    those in ``opened``.
    """
    branch = trees.branch(name)
    todo = _todo(store, name, cves, opened)
    if not todo:
        return []
    others = [trees.branch(other) for other in trees.settings.branches if other != name]
    made: dict[str, list[tuple[Branch, Judgment]]] = defaultdict(list)
    for each in (branch, *others):
        for judgment in store.judgments(each.name).values():
            made[judgment.cve_id].append((each, judgment))
    assessed = {each.name: store.lpes(each.name) for each in (branch, *others)}
    before = store.verdicts(name)
    fixed = {cve_id: _fixed(cve, branch) for cve_id, cve in todo.items()}
    count = len(branch.revisions)
    branch.prefetch(
        (_start(fixed[cve.id], count), cve.files) for cve in todo.values() if fixed[cve.id] != 0
    )
    candidates: list[Work] = []
    fresh: set[str] = set()
    settled = held = 0
    for cve in todo.values():
        verdict, item = _judge(cve, fixed[cve.id], branch, made.get(cve.id, ()), bool(cves))
        if verdict is None:
            assert item is not None
            candidates.append(item)
            continue
        if cve.id not in before or not _alike(before[cve.id], verdict):
            if verdict.triage.status != AFFECTED and cve.id in assessed[name]:
                store.drop_lpe(cve.id, name)
            store.save_verdict(verdict)
        if verdict.triage.status != AFFECTED:
            if verdict.decided_by == "git":
                settled += 1
            else:
                held += 1
        elif (
            item := _assessment(cve, verdict, branch, made.get(cve.id, ()), assessed, store)
        ) is not None:
            candidates.append(item)
    for cve_id in dict.fromkeys(item.cve.id for item in candidates):
        if cve_id not in opened and (limit is None or len(fresh) < limit):
            fresh.add(cve_id)
    chosen = opened | fresh
    logger.info(
        "%s: the history settled %d CVEs, %d hold from a judgment elsewhere, %d go to the agent",
        name,
        settled,
        held,
        len({item.cve.id for item in candidates if item.cve.id in chosen}),
    )
    return [item for item in candidates if item.cve.id in chosen]


def cve_text(cve: Announcement) -> str:
    lines: list[str] = [f"{cve.id}: {cve.title}", "", "Affected and fixed versions:"]
    for fix in cve.fixes:
        parts: list[str] = []
        if fix.introduced_version is not None and fix.introduced_commit is not None:
            parts.append(
                f"issue introduced in {fix.introduced_version} with commit {fix.introduced_commit}"
            )
        if fix.fixed_version is not None and fix.fixed_commit is not None:
            parts.append(f"fixed in {fix.fixed_version} with commit {fix.fixed_commit}")
        lines.append("  " + " and ".join(parts).capitalize())
    lines += ["", "Description:", cve.description]
    return "\n".join(lines)


def _at(work: Work) -> str:
    """Where in a branch the agent stands: a release, or the tip of a branch that has none."""
    if work.revision.date:
        return f"its release {work.revision.tag}"
    return "its tip, which no release is built from yet"


def _files(work: Work) -> str:
    if not work.cve.files:
        return "  The announcement lists none."
    return "\n".join(
        f"  {path}: " + ("absent" if path in work.absent else "present") for path in work.cve.files
    )


def _history(work: Work) -> str:
    lines: list[str] = []
    for commit in commits(work.cve):
        if carrier := work.carriers.get(commit):
            lines.append(
                f"  {commit}: in this release" + ("" if carrier == commit else f" as {carrier}")
            )
        elif lands := work.lands.get(commit):
            lines.append(f"  {commit}: not in this release; it lands in {lands}")
        elif citer := work.citations.get(commit):
            lines.append(f"  {commit}: not in this release, but {citer} cites it")
        else:
            lines.append(f"  {commit}: in no release of this branch")
    return "\n".join(lines) or "  The announcement lists no commit."


def _later(work: Work) -> str:
    """The note on backports, for a bug that no series up to this branch's ever had."""
    own = series(work.version)
    introduced = [
        series(fix.introduced_version) for fix in work.cve.fixes if fix.introduced_version
    ]
    return LATER if introduced and all(series_ > own for series_ in introduced) else ""


KERNEL = """# The kernel
- ACK branch {branch}, at {at}, which is Linux {version}
- The kernel is arm64. Its GKI configuration, {config}, is quoted in full at the end
- Your working directory is a checkout of this branch at that point. Nothing is built here: read
  the configuration and the Kconfig files instead"""

LATER = """This CVE was introduced in a kernel series later than this branch's, so its code is here only if ACK backported it, which ACK does for some features. When the first step finds code that looks like the buggy code, make sure it is the code the description means. The history above says whether a commit of this release cites the commit that introduced the bug.

"""

TRIAGE = """Decide whether one release of an Android GKI kernel branch is affected by one upstream Linux kernel CVE.

{kernel}

# The CVE
{cve}

# What is known already
Affected files in this tree:
{files}
Commits the announcement lists, in the history of this release:
{history}
The history is complete for the commits this release has and for backports whose message names the commit they backport, as ACK backports do: a commit listed as in this release is the fix itself or a copy of it, and one that lands in a later release is not in the code you are looking at.
{later}
# How to decide
The release is affected when the buggy code is in this tree, the GKI kernel builds it, and this release has no fix for it. Take the steps below in order and stop at the first one that settles the verdict; most verdicts need only the first. A dozen tool calls are enough for nearly all of them: do not trace the history of the code or verify what the verdict does not depend on.

1. Is the buggy code in this tree? Read the affected files that are present and look for what the description says is wrong. An absent file has no code here; search once for the functions and structures the description names, because code also moves between files. When the code is nowhere in the tree, answer not_affected with the reason not_introduced.
2. Is the code in the buggy state? When the code is here, check for the fault the description describes: the missing check, the wrong order, the reference that is not dropped. When the code was never written that way here, or already behaves as the fix would make it, answer not_affected with the reason that fits.
3. Is the fix complete? Only when the history shows some commits of a fix in this release and others that land later: read the ones that are here (`git show <commit>`) and judge whether they already fix the bug as the code stands in this tree. When they do, answer not_affected with the reason fixed.
4. Is it built? Find the Kconfig symbols that build the affected files: the Makefile next to them says `obj-$(CONFIG_...)`. A symbol is defined in any `Kconfig` file of the tree, not only near the files it builds: search for the line `config <NAME>` with the Grep tool and its glob set to `Kconfig*`, and read what the symbol depends on and defaults to. Then look the symbol up in the configuration at the end: `=y` is built in, `=m` is a module that GKI ships, and a symbol it does not list is off unless its Kconfig `default` turns it on. When the GKI kernel does not build the code, answer config_disabled; when only another architecture builds it, answer not_arm64.
5. Otherwise the release is affected.

When something the verdict depends on cannot be established from this tree, answer uncertain and say what is missing. `git log` walks more than a million commits on this tree and is slow: limit it with a path or a date (`--since=<year>-01-01`), and skip it when the tree answers the question.

# The GKI configuration
```
{defconfig}
```"""

TRIAGE_ANSWER = """# The answer
Return one JSON object and nothing else: no prose around it and no code fence.
{
  "status": "affected | not_affected | uncertain",
  "reason": "fixed | not_introduced | config_disabled | not_arm64 | other | null",
  "confidence": "high | medium | low",
  "summary": "two or three sentences",
  "evidence": [{"kind": "commit | code | config", "ref": "commit hash | file:line | CONFIG symbol", "note": "what it shows"}]
}
- `reason` says why the release is not affected and is null for the other two statuses.
- `summary` states the bug, whether this release has it, and what the configuration does to it. Every claim in it is backed by an item of `evidence`.
- An affected verdict, and one that blames the configuration, cites a `config` item: the Kconfig symbol that decides whether GKI builds the affected code."""

LPE = """Assess whether one kernel CVE that affects one release of an Android GKI kernel allows local privilege escalation.

{kernel}

# The CVE
{cve}

# The triage that found the release affected
{summary}
{evidence}

# How to assess
Take the attacker to be an untrusted app: no permission but the Internet, which any app is granted for the asking, confined by SELinux, on a device running this release. The triage is done; do not redo it.

Settle three things in the order below and stop at the first that settles the potential: about fifteen tool calls are enough, and an app that cannot reach the code makes the rest moot.

1. Can an app reach the code? Find the entry point that reaches the buggy code (a system call, an ioctl on a device node, a netlink family, a mount, a network protocol, a file under /proc or /sys) and who can use it on Android. An app cannot mount and cannot load modules; it reaches a device node, a netlink family, or a privileged operation only when a capability, a group, or SELinux lets it; and it has no user namespaces and no unprivileged BPF unless the configuration says so. When reaching the bug takes what an app does not have by default, rate the potential low, or none when no local attacker short of root gains anything from it.
2. What does the bug give? Name the bug class as it appears in this code path (use-after-free, out-of-bounds access, refcount bug, type confusion, information leak, race, logic error) and what control an attacker has over the object, the offset, or the timing. When the worst it does is crash the kernel, leak nothing sensitive, or misbehave without crossing a privilege boundary, the potential is none.
3. What stands in the way? For this bug class alone, look up in the configuration at the end the symbols that matter: the allocator hardening, CFI, MTE, and pointer authentication for a memory bug, and whatever governs reachability. A symbol it does not list is off unless its Kconfig `default` turns it on. Do not survey the whole configuration.

Rate the potential of the bug on this kernel:
- high: an untrusted app can reach it and it gives a controllable corruption of kernel memory or an equivalent primitive.
- medium: reachable from an app, but with a primitive that needs work (a hard race, a limited write, a leak that only helps another bug) or with preconditions that not every device meets.
- low: an app cannot reach it, but a local attacker with more access (a device node, a group, a capability, a module that is loaded) could cross a privilege boundary with it.
- none: no local attacker short of root gains anything from it whatever their access: it leaks nothing sensitive, it can only crash the kernel, or no attacker's request reaches it.
- unknown: the tree does not settle what decides it.

Ground every claim in this tree; do not rate from the title alone. That an app cannot reach the bug, or that the bug is not exploitable, is a fine answer. So is saying that an app can. Avoid `git log`: the tree and the configuration answer these questions.

# The GKI configuration
```
{defconfig}
```"""

LPE_ANSWER = """# The answer
Return one JSON object and nothing else: no prose around it and no code fence.
{
  "potential": "high | medium | low | none | unknown",
  "summary": "two or three sentences",
  "preconditions": "what an attacker needs before the bug can be used, or what removes the need",
  "mitigations": ["a mitigation in this tree and how it hinders this bug"],
  "evidence": [{"kind": "commit | code | config", "ref": "commit hash | file:line | CONFIG symbol", "note": "what it shows"}]
}
Every claim in `summary` is backed by an item of `evidence`."""


def _kernel(work: Work) -> str:
    return KERNEL.format(
        branch=work.branch,
        at=_at(work),
        version=work.version,
        config=GKI_CONFIG,
    )


def triage_prompt(work: Work) -> str:
    body = TRIAGE.format(
        kernel=_kernel(work),
        cve=cve_text(work.cve),
        files=_files(work),
        history=_history(work),
        later=_later(work),
        defconfig=work.config,
    )
    return f"{body}\n\n{TRIAGE_ANSWER}"


def lpe_prompt(work: Work, triage: Triage) -> str:
    evidence = "\n".join(f"- {item.ref}: {item.note}" for item in triage.evidence)
    body = LPE.format(
        kernel=_kernel(work),
        cve=cve_text(work.cve),
        summary=triage.summary,
        evidence=evidence,
        defconfig=work.config,
    )
    return f"{body}\n\n{LPE_ANSWER}"


def _checked(triage: Triage) -> None:
    """Refuse an answer that contradicts itself; the agent then gets another attempt."""
    if (triage.reason is not None) != (triage.status == NOT_AFFECTED):
        raise ValueError("Only a not_affected verdict carries a reason, and it needs one")
    if not triage.summary.strip() or not triage.evidence:
        raise ValueError("The verdict needs a summary and evidence")
    if (triage.status == AFFECTED or triage.reason == "config_disabled") and not any(
        item.kind == "config" for item in triage.evidence
    ):
        raise ValueError(
            "An affected verdict, or one that blames the configuration, needs a config item"
        )


def _grounded(findings: LpeFindings) -> None:
    if not findings.summary.strip() or not findings.evidence:
        raise ValueError("The assessment needs a summary and evidence")


triage = agent(
    triage_prompt,
    backend="claude",
    name="triage",
    codec=Answer(),
    result_type=Triage,
    validate=_checked,
)
lpe = agent(
    lpe_prompt,
    backend="claude",
    name="lpe",
    codec=Answer(),
    result_type=LpeFindings,
    validate=_grounded,
)


@flow
async def assess(ctx: FlowContext, pair: tuple[Work, Plan]) -> Triage:
    """Triage one CVE on one release, then assess LPE when the release turns out affected.

    A CVE that arrives with its verdict was triaged before and only lacks the assessment.
    """
    work, plan = pair
    retry = ExponentialRetry(max_attempts=plan.attempts)
    verdict = work.verdict
    if verdict is None:
        handle = ctx.submit(
            triage.options(backend=plan.backend, retry=retry, timeout=plan.timeout), work
        )
        verdict = await handle
        details = handle.details
        assert details is not None
        plan.tally.add(details.stdout)
        plan.store.save_judgment(
            Judgment(
                work.cve.id,
                work.branch,
                work.revision.tag,
                verdict,
                work.cve.digest,
                details.session_id,
                _now(),
            )
        )
        logger.info(
            "%s on %s at %s: %s. %s",
            work.cve.id,
            work.branch,
            work.revision.tag,
            verdict.status,
            verdict.summary,
        )
        if verdict.status == AFFECTED:
            # Nothing newer carries the bug, or the release would not have been asked about.
            plan.store.save_verdict(
                VerdictRecord(
                    work.cve.id,
                    work.branch,
                    verdict,
                    work.revision.tag,
                    work.revision.tag,
                    work.fixed,
                    "agent",
                    work.cve.digest,
                    details.session_id,
                    _now(),
                )
            )
    if verdict.status == AFFECTED:
        assessment = ctx.submit(
            lpe.options(backend=plan.backend, retry=retry, timeout=plan.lpe_timeout),
            work,
            verdict,
        )
        findings = await assessment
        details = assessment.details
        assert details is not None
        plan.tally.add(details.stdout)
        plan.store.save_lpe(
            LpeRecord(
                work.cve.id, work.branch, work.revision.tag, findings, details.session_id, _now()
            )
        )
        logger.info(
            "%s on %s at %s: LPE potential %s. %s",
            work.cve.id,
            work.branch,
            work.revision.tag,
            findings.potential,
            findings.summary,
        )
    return verdict


def _key(pair: tuple[Work, Plan]) -> str:
    """One release of one branch holds each CVE once, so the CVE alone tells the items apart."""
    return pair[0].cve.id


def cause(error: BaseException) -> str:
    while error.__cause__ is not None:
        error = error.__cause__
    return f"{type(error).__name__}: {error}"


@flow
async def assess_all(ctx: FlowContext, work: Sequence[Work], plan: Plan) -> list[str]:
    """Assess each item on its own; return the CVEs whose assessment failed once all have
    settled."""
    outcomes = await ctx.map_flows_settled(assess, ((item, plan) for item in work), key=_key)
    failed: list[str] = []
    for outcome in outcomes:
        if outcome.error is not None:
            key = outcome.key
            assert key is not None
            logger.error("%s on %s was not assessed: %s", key, plan.branch, cause(outcome.error))
            failed.append(key)
    if plan.tally.calls:
        logger.info("%s: %s", plan.branch, plan.tally)
    return failed


@flow
async def assess_branch(ctx: FlowContext, job: Job, plan: Plan) -> int:
    """Judge one branch: decide what needs an agent, run it, and decide again.

    The agents of a branch share one worktree, so they work on one release at a time. A
    judgment can send the question on to an older release, so the branch is looked at again
    until nothing is left. A CVE whose agent failed waits for the next run.
    """
    branch = job.trees.branch(plan.branch)
    opened: set[str] = set()
    failed: set[str] = set()
    named = True
    while work := [
        item
        for item in prepare(
            job.trees, plan.branch, job.store, job.cves if named else (), job.limit, opened
        )
        if item.cve.id not in failed
    ]:
        named = False
        by_release: dict[str, list[Work]] = defaultdict(list)
        for item in work:
            opened.add(item.cve.id)
            by_release[item.revision.tag].append(item)
        for tag, items in by_release.items():
            branch.checkout(branch.index(tag))
            failed.update(await ctx.subflow(assess_all, items, plan))
    return len(failed)


@flow
async def analyze_branches(ctx: FlowContext, job: Job) -> int:
    """Work branch by branch: judge what the history and the judgments made settle, and run the
    agents on the rest."""
    settings = job.analysis
    failed = 0
    for name in job.trees.settings.branches:
        plan = Plan(
            name,
            job.store,
            job.backend(job.trees.worktree(name)),
            settings.attempts,
            settings.timeout,
            settings.lpe_timeout,
        )
        failed += await ctx.subflow(assess_branch, job, plan)
    return failed


def run(job: Job) -> int:
    """Triage every configured branch; return how many CVEs could not be assessed."""
    runtime = EventLoopRuntime(
        concurrency=job.analysis.concurrency,
        artifacts=FileArtifactStore(job.runs),
        resume=False,
    )
    return runtime.run(analyze_branches, job)
