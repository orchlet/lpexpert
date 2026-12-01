"""Triage each CVE on each branch, and assess LPE where the branch is affected."""

import json
import logging
import re
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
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

from .kernel import GKI_CONFIG, Branch, KernelTrees
from .store import (
    AFFECTED,
    NOT_AFFECTED,
    Announcement,
    Evidence,
    Fix,
    LpeFindings,
    LpeRecord,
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


class Answer(OutputCodec[dict[str, Any]]):
    """The JSON object an agent answers with, even when it arrives inside a code fence."""

    def decode(self, raw: str) -> dict[str, Any]:
        return cast(dict[str, Any], json.loads(raw[raw.index("{") : raw.rindex("}") + 1]))


@dataclass(frozen=True)
class Work:
    """One CVE on one branch, with what the branch's history already says about it."""

    cve: Announcement
    branch: str
    version: str
    config: str
    carriers: Mapping[str, str]
    cited: Mapping[str, str]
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

    def add(self, stdout: str) -> None:
        """Count the result object the CLI printed on stdout."""
        try:
            report: Any = json.loads(stdout)
        except ValueError:
            return
        if not isinstance(report, dict):
            return
        result = cast(dict[str, Any], report)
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


def commits(cve: Announcement) -> Iterator[str]:
    """Every commit an announcement lists, as written."""
    for fix in cve.fixes:
        for commit in (fix.introduced_commit, fix.fixed_commit):
            if commit is not None:
                yield commit


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _listed(versions: Iterable[str | None]) -> str:
    """The distinct versions an announcement lists, in its order."""
    return ", ".join(dict.fromkeys(version for version in versions if version is not None))


def _groups(cve: Announcement) -> list[list[Fix]]:
    """The fix commits of each kernel series the announcement names."""
    groups: dict[tuple[int, int], list[Fix]] = defaultdict(list)
    for fix in cve.fixes:
        if fix.fixed_version is not None and fix.fixed_commit is not None:
            groups[series(fix.fixed_version)].append(fix)
    return list(groups.values())


def settled(
    cve: Announcement,
    carried: Mapping[str, str],
    cited: Mapping[str, str],
    files: AbstractSet[str],
    own: tuple[int, int],
) -> Triage | None:
    """The verdict that follows from the history alone, or None when the CVE needs an agent.

    Two things end a triage here. The branch carries a complete fix: every commit of at least
    one series that fixed the bug, and not merely part of another series' fix. Or the bug was
    introduced in a later series than the branch's, none of the affected files is in the
    branch, and no commit of the branch carries or cites the one that introduced the bug.
    """
    groups = _groups(cve)
    evidence = [
        Evidence("commit", carried[fix.fixed_commit], f"the fix of {fix.fixed_version}")
        for group in groups
        for fix in group
        if fix.fixed_commit is not None and fix.fixed_commit in carried
    ]
    whole = [group for group in groups if all(fix.fixed_commit in carried for fix in group)]
    partial = len(evidence) > sum(len(group) for group in whole)
    if whole and not partial:
        fixed = _listed(fix.fixed_version for group in whole for fix in group)
        return Triage(
            NOT_AFFECTED, "fixed", "high", f"The branch carries the fix of {fixed}.", evidence
        )
    later = [
        fix
        for fix in cve.fixes
        if fix.introduced_version is not None
        and fix.introduced_commit is not None
        and series(fix.introduced_version) > own
    ]
    if (
        len(later) == len(cve.fixes)
        and cve.files
        and files.isdisjoint(cve.files)
        and not any(
            fix.introduced_commit in carried or fix.introduced_commit in cited for fix in later
        )
    ):
        introduced = _listed(fix.introduced_version for fix in later)
        summary = (
            f"Introduced in {introduced}, a later series than this branch's, "
            "and none of the affected files is in the branch."
        )
        return Triage(
            NOT_AFFECTED,
            "not_introduced",
            "high",
            summary,
            [Evidence("code", path, "not in the branch") for path in cve.files],
        )
    return None


def prepare(
    trees: KernelTrees, name: str, store: Store, cves: Sequence[str] = (), limit: int | None = None
) -> list[Work]:
    """Decide what needs an agent on one branch; return it, newest first.

    The history settles what it can, and so does a verdict an agent made on another branch
    whose affected code and cited configuration are the same. A verdict an agent made on this
    branch stays: only new commits in the branch can overturn it, through the history.

    With ``cves`` named, only they are looked at, and a verdict an agent made before does not
    spare them. Otherwise the history checks every verdict that is affected or uncertain, and
    the agents get the CVEs without a verdict and those with an affected verdict that has no
    LPE assessment yet, at most ``limit`` of them.
    """
    branch = trees.branch(name)
    others = [other for other in trees.settings.branches if other != name]
    named: dict[str, Announcement] = {}
    for cve in cves:
        record = store.announcement(cve)
        assert record is not None, f"{cve} is not in the database"
        if not record.rejected:
            named[cve] = record
    # An affected verdict that lacks its assessment comes first: it is the result closest to done.
    lacking = {cve.id: cve for cve in ([] if named else store.unassessed(name))}
    made: dict[str, Triage] = {}
    for cve_id in lacking:
        record = store.verdict(cve_id, name)
        assert record is not None
        made[cve_id] = record.triage
    fresh = [] if named else store.pending(name)
    todo = {
        cve.id: cve
        for cve in (*lacking.values(), *fresh, *([] if named else store.unsettled(name)))
    }
    todo.update(named)
    listed = [commit for cve in todo.values() for commit in commits(cve)]
    carried = branch.carriers(listed)
    cited = {commit: by for commit, by in branch.citations(listed).items() if commit not in carried}
    own = series(branch.version)
    config = trees.config_text(name)
    open_ = {cve.id for cve in fresh} | lacking.keys()
    work: list[Work] = []
    by_git = held = counted = 0
    for cve in todo.values():
        carriers = {commit: carried[commit] for commit in commits(cve) if commit in carried}
        citations = {commit: cited[commit] for commit in commits(cve) if commit in cited}
        absent = tuple(path for path in cve.files if path not in branch.blobs)
        item = Work(cve, name, branch.version, config, carriers, citations, absent)
        if (triage := settled(cve, carriers, citations, branch.blobs.keys(), own)) is not None:
            record = VerdictRecord(cve.id, name, triage, "git", cve.digest, None, _now())
            store.save_verdict(record)
            by_git += 1
        elif (earlier := _inherited(cve, branch, others, trees, store)) is not None:
            verdict, assessment = earlier
            store.save_verdict(verdict)
            if assessment is not None:
                store.save_lpe(assessment)
            held += 1
        elif cve.id in named:
            work.append(item)
        elif cve.id in open_ and (limit is None or counted < limit):
            counted += 1
            work.append(replace(item, verdict=made.get(cve.id)))
    logger.info(
        "%s: git settled %d CVEs, %d hold from another branch, %d go to the agent",
        name,
        by_git,
        held,
        len(work),
    )
    return work


def _inherited(
    cve: Announcement, branch: Branch, others: Sequence[str], trees: KernelTrees, store: Store
) -> tuple[VerdictRecord, LpeRecord | None] | None:
    """A verdict an agent made on another branch, as it holds for this one, or None.

    It holds when every affected file has the same content in both branches and every
    configuration symbol the verdict cites has the same value in both. The verdict has to
    rest on that alone, and on commits the announcement lists, which the history treats
    alike on every branch. A verdict that reasons about any other commit is made anew.
    """
    for donor in others:
        record = store.verdict(cve.id, donor)
        if record is None or record.decided_by != "agent":
            continue
        evidence = record.triage.evidence
        symbols = [_SYMBOL.match(item.ref) for item in evidence if item.kind == "config"]
        mine, theirs = trees.config(branch.name), trees.config(donor)
        same_blobs = trees.blobs(donor)
        if (
            all(_portable(item, cve) for item in evidence)
            and all(match and mine.get(match[0]) == theirs.get(match[0]) for match in symbols)
            and all(branch.blobs.get(path) == same_blobs.get(path) for path in cve.files)
        ):
            lpe = store.lpe(cve.id, donor) if record.triage.status == AFFECTED else None
            return replace(record, branch=branch.name, decided_by=f"agent on {donor}"), (
                replace(lpe, branch=branch.name) if lpe is not None else None
            )
    return None


def _portable(item: Evidence, cve: Announcement) -> bool:
    """Whether an item of evidence says the same on every branch."""
    if item.kind != "commit":
        return item.kind in ("code", "config")
    return any(
        item.ref.startswith(commit) or commit.startswith(item.ref) for commit in commits(cve)
    )


def _cve(cve: Announcement) -> str:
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
                f"  {commit}: in this branch" + ("" if carrier == commit else f" as {carrier}")
            )
        elif citer := work.cited.get(commit):
            lines.append(f"  {commit}: not in this branch, but {citer} cites it")
        else:
            lines.append(f"  {commit}: not in this branch")
    return "\n".join(lines) or "  The announcement lists no commit."


def _later(work: Work) -> str:
    """The note on backports, for a bug that no series up to this branch's ever had."""
    own = series(work.version)
    introduced = [
        series(fix.introduced_version) for fix in work.cve.fixes if fix.introduced_version
    ]
    return LATER if introduced and all(series_ > own for series_ in introduced) else ""


KERNEL = """# The kernel
- ACK branch {branch}, which is Linux {version}
- The kernel is arm64. Its GKI configuration, {config}, is quoted in full at the end
- Your working directory is a checkout of this branch at its tip. Nothing is built here: read
  the configuration and the Kconfig files instead"""

LATER = """This CVE was introduced in a kernel series later than this branch's, so its code is here only if ACK backported it, which ACK does for some features. When the first step finds code that looks like the buggy code, make sure it is the code the description means. The history above says whether a commit of this branch cites the commit that introduced the bug.

"""

TRIAGE = """Decide whether one Android GKI kernel branch is affected by one upstream Linux kernel CVE.

{kernel}

# The CVE
{cve}

# What is known already
Affected files in this tree:
{files}
Commits the announcement lists, in the history of this branch:
{history}
The history is complete for the commits the branch has and for backports whose message names the commit they backport, as ACK backports do: a commit listed as in this branch is the fix itself or a copy of it.
{later}
# How to decide
The branch is affected when the buggy code is in this tree, the GKI kernel builds it, and the branch has no fix for it. Take the steps below in order and stop at the first one that settles the verdict; most verdicts need only the first. A dozen tool calls are enough for nearly all of them: do not trace the history of the code or verify what the verdict does not depend on.

1. Is the buggy code in this tree? Read the affected files that are present and look for what the description says is wrong. An absent file has no code here; search once for the functions and structures the description names, because code also moves between files. When the code is nowhere in the tree, answer not_affected with the reason not_introduced.
2. Is the code in the buggy state? When the code is here, check for the fault the description describes: the missing check, the wrong order, the reference that is not dropped. When the code was never written that way here, or already behaves as the fix would make it, answer not_affected with the reason that fits.
3. Is the fix complete? Only when the history shows some commits of a fix in this branch and others missing: read the ones that are here (`git show <commit>`) and judge whether they already fix the bug as the code stands in this tree. When they do, answer not_affected with the reason fixed.
4. Is it built? Find the Kconfig symbols that build the affected files: the Makefile next to them says `obj-$(CONFIG_...)`. A symbol is defined in any `Kconfig` file of the tree, not only near the files it builds: search for the line `config <NAME>` with the Grep tool and its glob set to `Kconfig*`, and read what the symbol depends on and defaults to. Then look the symbol up in the configuration at the end: `=y` is built in, `=m` is a module that GKI ships, and a symbol it does not list is off unless its Kconfig `default` turns it on. When the GKI kernel does not build the code, answer config_disabled; when only another architecture builds it, answer not_arm64.
5. Otherwise the branch is affected.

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
- `reason` says why the branch is not affected and is null for the other two statuses.
- `summary` states the bug, whether this branch has it, and what the configuration does to it. Every claim in it is backed by an item of `evidence`.
- An affected verdict, and one that blames the configuration, cites a `config` item: the Kconfig symbol that decides whether GKI builds the affected code."""

LPE = """Assess whether one kernel CVE that affects an Android GKI kernel branch allows local privilege escalation.

{kernel}

# The CVE
{cve}

# The triage that found the branch affected
{summary}
{evidence}

# How to assess
Take the attacker to be an untrusted app: no permissions, confined by SELinux, on a device running this kernel. The triage is done; do not redo it.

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


def triage_prompt(work: Work) -> str:
    body = TRIAGE.format(
        kernel=KERNEL.format(branch=work.branch, version=work.version, config=GKI_CONFIG),
        cve=_cve(work.cve),
        files=_files(work),
        history=_history(work),
        later=_later(work),
        defconfig=work.config,
    )
    return f"{body}\n\n{TRIAGE_ANSWER}"


def lpe_prompt(work: Work, triage: Triage) -> str:
    kernel = KERNEL.format(branch=work.branch, version=work.version, config=GKI_CONFIG)
    evidence = "\n".join(f"- {item.ref}: {item.note}" for item in triage.evidence)
    body = LPE.format(
        kernel=kernel,
        cve=_cve(work.cve),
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
    """Triage one CVE on one branch, then assess LPE when the branch turns out affected.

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
        plan.store.save_verdict(
            VerdictRecord(
                work.cve.id,
                work.branch,
                verdict,
                "agent",
                work.cve.digest,
                details.session_id,
                _now(),
            )
        )
        logger.info("%s on %s: %s. %s", work.cve.id, work.branch, verdict.status, verdict.summary)
    if verdict.status == AFFECTED:
        assessment = ctx.submit(
            lpe.options(backend=plan.backend, retry=retry, timeout=plan.timeout), work, verdict
        )
        findings = await assessment
        details = assessment.details
        assert details is not None
        plan.tally.add(details.stdout)
        plan.store.save_lpe(
            LpeRecord(work.cve.id, work.branch, findings, details.session_id, _now())
        )
        logger.info(
            "%s on %s: LPE potential %s. %s",
            work.cve.id,
            work.branch,
            findings.potential,
            findings.summary,
        )
    return verdict


def _key(pair: tuple[Work, Plan]) -> str:
    work = pair[0]
    return f"{work.cve.id}.{work.branch}"


def _cause(error: BaseException) -> str:
    while error.__cause__ is not None:
        error = error.__cause__
    return f"{type(error).__name__}: {error}"


@flow
async def assess_all(ctx: FlowContext, work: Sequence[Work], plan: Plan) -> int:
    """Assess each item on its own; return how many failed once all have settled."""
    outcomes = await ctx.map_flows_settled(assess, ((item, plan) for item in work), key=_key)
    for outcome in outcomes:
        if outcome.error is not None:
            logger.error("%s was not assessed: %s", outcome.key, _cause(outcome.error))
    if plan.tally.calls:
        logger.info("%s: %s", plan.branch, plan.tally)
    return sum(outcome.error is not None for outcome in outcomes)


@flow
async def analyze_branches(ctx: FlowContext, job: Job) -> int:
    """Work branch by branch: settle what the history settles, then run the agents on the rest."""
    settings = job.analysis
    failed = 0
    for name in job.trees.settings.branches:
        work = prepare(job.trees, name, job.store, job.cves, job.limit)
        plan = Plan(
            name,
            job.store,
            job.backend(job.trees.worktree(name)),
            settings.attempts,
            settings.timeout,
        )
        failed += await ctx.subflow(assess_all, work, plan)
    return failed


def run(job: Job) -> int:
    """Triage every configured branch; return how many CVEs could not be assessed."""
    runtime = EventLoopRuntime(
        concurrency=job.analysis.concurrency,
        artifacts=FileArtifactStore(job.runs),
        resume=False,
    )
    return runtime.run(analyze_branches, job)
