"""The command line: hand work to the daemon's queue and follow it, report."""

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Callable, Sequence
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from orchlet.errors import OrchletError
from rich.console import Console
from rich.table import Table
from rich.text import Text

from . import analysis, daemon, exploit, lore, qemu
from .claude import (
    ClaudeBackend,
    curating,
    recording,
    searching,
    unrestricted,
    without_shell,
    writing,
)
from .claude import lent as with_lent
from .config import Config, load_config
from .cuttlefish import Image
from .git import GitError
from .kernel import KernelTrees
from .logging import configure
from .runner import Runner
from .store import AFFECTED, UNCERTAIN, Potential, ReportRow, Round, Store, VerdictRecord
from .toolchain import Toolchain

MIRROR = "lore/linux-cve-announce.git"
POTENTIALS: tuple[Potential, ...] = ("high", "medium", "low", "unknown", "none")
UNASSESSED = "not assessed"
# What the report sets in bold: a potential to act on, and the one result still missing.
GRAVE = ("high", "medium", "unknown", UNASSESSED)
# The end of a sentence: a full stop and a space before a capital letter.
_SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-Z])")


def positive(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be positive")
    return value


def update(config: Config, store: Store, trees: KernelTrees) -> None:
    """Bring the CVE records and the kernel trees up to date."""
    lore.sync(config.data_dir / MIRROR, config.lore, store)
    trees.update()


def fetched(config: Config, builds: Sequence[int]) -> None:
    """Fetch the Cuttlefish image of every build named, or of those the branches are given
    when none is, and say what each is."""
    console = Console()
    given = config.device.images
    for build in sorted({*builds} if builds else set(given.values())):
        image = Image(config.data_dir / "android" / "cuttlefish", build)
        image.prepare()
        branches = [branch for branch, named in given.items() if named == build]
        console.print(f"{image}: {image.describe()}", markup=False, soft_wrap=True)
        whose = f" for {', '.join(branches)}" if branches else ""
        console.print(f"  In {image.home}{whose}.", markup=False, soft_wrap=True)


def backend(config: Config) -> Callable[..., ClaudeBackend]:
    """The agent backend for a worktree; given directories in it, one that may also write
    there; without ``shell`` one without the read-only git commands; with ``web`` one that may
    also search it; with ``author``, one that records entries of the raw knowledge as the agent
    the file names; with ``review``, the review, which alone writes the knowledge; with
    ``free``, one whose shell refuses nothing inside the sandbox; with ``lent``, directories of
    the host's that it may read and not change."""

    def built(
        worktree: Path,
        *directories: Path,
        shell: bool = True,
        web: bool = False,
        author: Path | None = None,
        review: bool = False,
        free: bool = False,
        lent: Sequence[Path] = (),
    ) -> ClaudeBackend:
        settings = config.claude
        if not shell:
            settings = without_shell(settings)
        if directories:
            settings = writing(settings, *directories)
        if web:
            settings = searching(settings)
        if author is not None:
            settings = recording(settings, config.data_dir / "lpexpert.db", author)
        if review:
            settings = curating(settings, config.data_dir / "lpexpert.db")
        if free:
            settings = unrestricted(settings)
        for directory in lent:
            settings = with_lent(settings, directory)
        return ClaudeBackend(settings, cwd=worktree)

    return built


def listed(
    store: Store, branches: Sequence[str], potential: Potential | None
) -> list[list[ReportRow]]:
    """The CVEs on ``branches`` that need a look, the gravest first, each as its rows.

    With ``potential`` named, only the CVEs assessed at it on one of the branches remain,
    with every row they have on the branches.
    """
    by_cve: dict[str, list[ReportRow]] = defaultdict(list)
    for row in store.attention(branches):
        by_cve[row.cve_id].append(row)
    if potential is not None:
        by_cve = {
            cve_id: rows
            for cve_id, rows in by_cve.items()
            if any(row.potential == potential for row in rows)
        }
    rank = {name: n for n, name in enumerate((*POTENTIALS, None))}

    def gravest(rows: Sequence[ReportRow]) -> int:
        marks = (rank[row.potential] for row in rows if row.status == AFFECTED)
        return min(marks, default=len(rank))

    # sorted() is stable, so CVEs of the same rank stay newest first.
    ordered = sorted(by_cve.items(), key=lambda item: gravest(item[1]))
    return [rows for _, rows in ordered]


def _header(name: str) -> str:
    """A branch name in two lines, broken at its first hyphen: a column per branch has to fit."""
    head, hyphen, rest = name.partition("-")
    return f"{head}{hyphen}\n{rest}" if hyphen else name


def _release(tag: str) -> str:
    """A release tag as a column has room for: the ``r12`` of ``android16-6.12-2025-09_r12``."""
    return tag.rpartition("_")[2]


def _cell(store: Store, cve_id: str, branch: str, row: ReportRow | None) -> Text:
    """What a branch says about a CVE: its LPE potential and the last release affected, or why
    the branch is not affected."""
    if row is not None:
        if row.status == UNCERTAIN:
            return Text("uncertain", style="bold yellow")
        mark = row.potential or UNASSESSED
        if row.last_affected is not None:
            mark += f" ≤ {_release(row.last_affected)}"
        if row.exploit is not None:
            mark += f", exploit {row.exploit}"
        return Text(mark, style="bold" if mark in GRAVE else "")
    verdict = store.verdict(cve_id, branch)
    if verdict is None:
        return Text("—", style="dim")
    assert verdict.triage.reason is not None
    reason = verdict.triage.reason.replace("_", " ")
    if reason == "fixed" and verdict.fixed is not None:
        reason += f" in {_release(verdict.fixed)}"
    return Text(reason, style="dim")


def _gist(summary: str) -> str:
    """The first sentence of a summary: the claim, without the evidence for it."""
    return _SENTENCE.split(summary, maxsplit=1)[0]


def report(
    store: Store, groups: Sequence[Sequence[ReportRow]], branches: Sequence[str], limit: int
) -> None:
    """One line per CVE with what each branch says about it; ``groups`` come from listed()."""
    console = Console()
    for name in branches:
        mine = [row for group in groups for row in group if row.branch == name]
        shares = Counter(row.potential or UNASSESSED for row in mine if row.status == AFFECTED)
        uncertain = sum(row.status == UNCERTAIN for row in mine)
        if not shares and not uncertain:
            continue
        parts: list[str] = []
        if shares:
            marks = ", ".join(f"{n} {mark}" for mark, n in shares.items())
            parts.append(f"{sum(shares.values()):,} affected ({marks})")
        if uncertain:
            parts.append(f"{uncertain:,} uncertain")
        console.print(f"{name}: {', '.join(parts)}")
    table = Table(box=None, pad_edge=False, show_edge=False)
    table.add_column("CVE", no_wrap=True)
    for name in branches:
        table.add_column(Text(_header(name)), justify="center", no_wrap=True)
    table.add_column("Summary")
    for members in groups[:limit]:
        mine = {row.branch: row for row in members}
        # A Text cell keeps square brackets in a summary from reading as markup.
        lead = next((row for row in members if row.status == AFFECTED), members[0])
        table.add_row(
            members[0].cve_id,
            *[_cell(store, members[0].cve_id, name, mine.get(name)) for name in branches],
            Text(_gist(lead.summary)),
        )
    console.print(table)
    if len(groups) > limit:
        console.print(f"{len(groups) - limit:,} more; raise --limit to see them")


def _reach(verdict: VerdictRecord) -> str:
    """On which release a verdict was made, and which releases of the branch carry the bug."""
    made = f"Made on {verdict.revision}"
    if verdict.triage.status == AFFECTED:
        if verdict.fixed is None:
            return f"{made}, the last affected release; no release carries a complete fix yet."
        return f"{made}, the last affected release; the first fixed one is {verdict.fixed}."
    if verdict.triage.status == UNCERTAIN or verdict.fixed is None:
        return f"{made}. No release of the branch is known to be affected."
    if verdict.fixed == verdict.revision:
        return f"{made}. The first release already carries the fix."
    return (
        f"{made}. No release of the branch is affected; the fix is in every release from "
        f"{verdict.fixed} on."
    )


def _came(record: Round) -> str:
    """What one round of the work on an exploit came to."""
    claimed = (
        "the agent gave no last word"
        if record.claimed is None
        else f"the agent claimed {record.claimed}"
    )
    if record.starts > 1:
        claimed += f" (started {record.starts} times)"
    proved = (
        "nothing was run"
        if record.proved is None
        else f"a run proved {record.proved}"
        if record.proved != "none"
        else "no run proved a secret"
    )
    said = [f"{claimed}; {proved}, in {record.runs} runs"]
    if record.evaluated is not None:
        trusted = record.evaluated == "success"
        said.append(
            f"the evaluator {'believes the success' if trusted else 'does not believe it'}:"
            f" {record.verdict_note}"
        )
    if record.reflected is not None:
        again = record.reflected == "again"
        said.append(
            f"the reflection says {'another round is worth it' if again else 'no round will help'}:"
            f" {record.reflection_note}"
        )
    return "; ".join(said)


def show(store: Store, cve: str, branches: Sequence[str]) -> None:
    """Print a CVE and, for each branch, what was decided about it and on what grounds."""
    record = store.announcement(cve)
    assert record is not None, f"{cve} is not in the database"
    console = Console()
    console.print(f"{record.id}: {record.title}", style="bold", markup=False)
    console.print(f"Affected files: {', '.join(record.files) or 'none listed'}", markup=False)
    console.print(record.description, markup=False)
    for name in branches:
        verdict = store.verdict(cve, name)
        console.print(f"\n{name}", style="bold", markup=False)
        if verdict is None:
            console.print("  No verdict yet.", markup=False)
            continue
        triage = verdict.triage
        reason = f", {triage.reason}" if triage.reason else ""
        made = f"{triage.status}{reason}: {triage.confidence} confidence, by {verdict.decided_by} on {verdict.created_at}"
        console.print(f"  {made}", markup=False)
        console.print(f"  {_reach(verdict)}", markup=False)
        console.print(f"  {triage.summary}", markup=False)
        for item in triage.evidence:
            console.print(f"  - {item.ref}: {item.note}", markup=False)
        if verdict.session_id:
            console.print(f"  Session {verdict.session_id}", markup=False)
        for (judged, tag), judgment in store.judgments(name).items():
            if judged == cve:
                console.print(f"  Judged on {tag}: {judgment.triage.summary}", markup=False)
        assessment = store.lpe(cve, name)
        if assessment is not None:
            findings = assessment.findings
            console.print(
                f"  LPE potential {findings.potential}, assessed on {assessment.revision}:"
                f" {findings.summary}",
                markup=False,
            )
            console.print(f"  Preconditions: {findings.preconditions}", markup=False)
            for mitigation in findings.mitigations:
                console.print(f"  - Mitigation: {mitigation}", markup=False)
            for item in findings.evidence:
                console.print(f"  - {item.ref}: {item.note}", markup=False)
            if assessment.session_id:
                console.print(f"  Session {assessment.session_id}", markup=False)
        tried = store.exploits(name).get(cve)
        if tried is not None:
            rounds = "round" if tried.rounds == 1 else "rounds"
            proved = (
                "nothing was run"
                if not tried.runs
                else f"at best a run proved {tried.outcome}"
                if tried.outcome != "none"
                else "no run proved a secret"
            )
            console.print(
                f"  Exploit on {tried.revision}: {tried.status} after {tried.rounds} {rounds}"
                f" and {tried.runs} runs; {proved}. {tried.summary}",
                markup=False,
            )
            for record in store.rounds(cve, name):
                console.print(f"    Round {record.number}: {_came(record)}", markup=False)
            if tried.source:
                console.print(f"  Materials: {tried.materials}", markup=False)
            if tried.ideas:
                console.print(
                    f"  Ways added to the exploit knowledge: {', '.join(tried.ideas)}",
                    markup=False,
                )


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(
        prog="lpexpert", description="Triage upstream kernel CVEs against Android GKI branches."
    )
    root.add_argument("-c", "--config", type=Path, default=Path("lpexpert.toml"))
    root.add_argument("-v", "--verbose", action="store_true", help="show every agent task")
    commands = root.add_subparsers(
        dest="command",
        description="Without a command: analyze what is open, in the daemon's queue.",
    )
    commands.add_parser("update", help="mirror the CVE list and the kernel trees")
    fetching = commands.add_parser(
        "image", help="fetch the Cuttlefish image of a build, and say what it is"
    )
    fetching.add_argument(
        "build",
        type=int,
        nargs="*",
        metavar="N",
        help="builds of aosp_cf_arm64_only_phone-userdebug; none named: those of [device] images",
    )
    commands.add_parser("tasks", help="list the tasks handed in, and say whether the daemon runs")
    stopping = commands.add_parser("stop", help="stop tasks: those named, or every task not ended")
    stopping.add_argument("id", type=int, nargs="*", metavar="N")
    # The daemon and the process of a task are started by lpexpert alone.
    commands.add_parser("daemon", help=argparse.SUPPRESS)
    one = commands.add_parser("task", help=argparse.SUPPRESS)
    one.add_argument("id", type=int, metavar="N")
    run = commands.add_parser("analyze", help="triage what is still open on every branch")
    run.add_argument(
        "--limit", type=positive, metavar="N", help="at most N CVEs per branch go to the agent"
    )
    run.add_argument(
        "--cve",
        action="append",
        default=[],
        metavar="ID",
        help="analyze only this CVE, whatever verdict it has; repeat to name more",
    )
    listing = commands.add_parser(
        "report", help="list the CVEs that affect a branch, with their LPE potential"
    )
    listing.add_argument("--branch", action="append", metavar="NAME")
    listing.add_argument("--potential", choices=POTENTIALS)
    listing.add_argument(
        "--limit", type=int, default=50, metavar="N", help="rows to show; 0 for all"
    )
    listing.add_argument("--json", action="store_true", help="print every row as JSON instead")
    writing = commands.add_parser(
        "exploit", help="have an exploit written and proven for the CVEs that offer LPE"
    )
    writing.add_argument(
        "--limit", type=positive, metavar="N", help="at most N CVEs per branch get an exploit"
    )
    writing.add_argument(
        "--cve",
        action="append",
        default=[],
        metavar="ID",
        help="try only this CVE, whatever it has; repeat to name more",
    )
    one = commands.add_parser("show", help="print a CVE with its verdicts and assessments")
    one.add_argument("cve", metavar="ID")
    one.add_argument("--branch", action="append", metavar="NAME")
    return root


def worked(config: Config, store: Store, task: daemon.Task) -> int:
    """The work of one task, as the command that handed it in did it before there was a
    daemon: bring the sources up to date, then the stage. Returns how many attempts
    failed."""
    trees = KernelTrees(config.data_dir / "ack", config.kernel, store)
    update(config, store, trees)
    work = try_exploits if task.stage == daemon.EXPLOIT else assess
    return work(config, store, trees, task.cves, task.limit)


def run_task(config: Config, file: Path, id: int) -> int:
    """Run the task the daemon started this process for, alone: one task runs at a time,
    whatever became of the daemon. It runs under its own configuration, and no other."""
    store = Store(config.data_dir / "lpexpert.db")
    named = store.tasks.task(id)
    assert named.state == daemon.RUNNING, f"task {id} is {named.state}, not running"
    assert named.config == file, f"task {id} was handed in with {named.config}, not {file}"
    configure(named.verbose)
    return daemon.perform(
        store.tasks,
        id,
        daemon.place(config.data_dir) / daemon.RUNNER,
        lambda: worked(config, store, named),
    )


def handed(
    config: Config,
    store: Store,
    file: Path,
    command: str,
    cves: Sequence[str],
    limit: int | None,
    verbose: bool,
) -> int:
    """Put work in the daemon's queue, see to it that a daemon runs it, and show the task
    until it ends."""
    stage = daemon.EXPLOIT if command == "exploit" else daemon.ANALYZE
    task, new = store.tasks.hand_in(stage, cves, limit, verbose, file)
    if not new:
        print(f"Handed in already, as task {task.id}.", file=sys.stderr)
    where = daemon.place(config.data_dir)
    try:
        return daemon.follow(
            store.tasks, task.id, where, lambda: daemon.ensure(where, daemon.detached(where, file))
        )
    except KeyboardInterrupt:
        print(
            f"\nThe task goes on in the daemon: `lpexpert stop {task.id}` stops it.",
            file=sys.stderr,
        )
        return 130


def _when(stamp: str | None) -> str:
    """A moment the store keeps, as a column has room for it."""
    return "" if stamp is None else f"{datetime.fromisoformat(stamp):%m-%d %H:%M} UTC"


def listing(store: Store, where: Path) -> None:
    """Say whether a daemon runs, and list the tasks: those not ended, then the last five
    that ended."""
    console = Console()
    console.print("A daemon runs." if daemon.lives(where) else "No daemon runs.")
    table = Table(box=None, pad_edge=False, show_edge=False)
    table.add_column("ID", no_wrap=True, justify="right")
    table.add_column("State", no_wrap=True)
    table.add_column("Task")
    table.add_column("Handed in", no_wrap=True)
    table.add_column("Ended")
    for task in (*store.tasks.unfinished(), *store.tasks.ended(5)):
        ended = _when(task.ended_at)
        if task.note:
            # The first line of a note, as long as a line of the table has room for.
            said = task.note.splitlines()[0]
            said = said if len(said) <= 80 else f"{said[:79]}…"
            ended = f"{ended}: {said}" if ended else said
        table.add_row(str(task.id), task.state, str(task), _when(task.created_at), ended)
    console.print(table)


def stop(store: Store, where: Path, ids: Sequence[int]) -> int:
    """Stop tasks, those named or every task not ended. The daemon interrupts the process of
    one that runs; the others are dropped from the queue."""
    tasks = store.tasks
    try:
        chosen = [tasks.task(id) for id in ids] if ids else tasks.unfinished()
    except LookupError as error:
        print(f"lpexpert: {error}", file=sys.stderr)
        return 1
    for task in chosen:
        if not tasks.stop(task.id, "stopped"):
            print(f"Task {task.id}, {task}, ended already: {task.state}.")
        elif task.state == daemon.RUNNING and not daemon.lives(where):
            print(
                f"Task {task.id}, {task}, is stopped. Its process was started by a daemon"
                " that died since: it goes on until it ends, and nothing interrupts it."
            )
        else:
            print(f"Task {task.id}, {task}, is stopped.")
    return 0


def assess(
    config: Config, store: Store, trees: KernelTrees, cves: Sequence[str], limit: int | None
) -> int:
    """Triage what is open; return how many CVEs could not be assessed."""
    job = analysis.Job(
        analysis=config.analysis,
        backend=backend(config),
        runs=config.data_dir / "runs",
        store=store,
        trees=trees,
        cves=cves,
        limit=limit,
    )
    return analysis.run(job)


def try_exploits(
    config: Config, store: Store, trees: KernelTrees, cves: Sequence[str], limit: int | None
) -> int:
    """Have exploits written for what offers LPE; return how many were not taken to an end."""
    runner = Runner(config.data_dir / "runner")
    toolchain = Toolchain(config.data_dir / "toolchain")
    job = exploit.Job(
        settings=config.exploit,
        backend=backend(config),
        devices=qemu.devices(config.device, config.data_dir / "android", runner, toolchain),
        package=lambda binary: runner.package(binary, binary.with_name("exploit.apk")),
        toolchain=toolchain,
        runs=config.data_dir / "exploit-runs",
        store=store,
        trees=trees,
        materials=config.data_dir / "exploits",
        desk=config.data_dir / exploit.DESK,
        knowledge_settings=config.knowledge,
        cves=cves,
        limit=limit,
    )
    return exploit.run(job)


def main(argv: Sequence[str] | None = None) -> int:
    args = parser().parse_args(argv)
    config = load_config(args.config)
    store = Store(config.data_dir / "lpexpert.db")
    file = Path(args.config).resolve()
    where = daemon.place(config.data_dir)
    # The daemon logs as it always does, and the process of a task as the task was handed in.
    if args.command not in ("daemon", "task"):
        configure(args.verbose)
    try:
        if args.command == "report":
            branches = args.branch or list(config.kernel.branches)
            groups = listed(store, branches, args.potential)
            if args.json:
                print(json.dumps([asdict(row) for group in groups for row in group]))
            else:
                report(store, groups, branches, args.limit)
        elif args.command == "show":
            show(store, args.cve, args.branch or list(config.kernel.branches))
        elif args.command == "tasks":
            listing(store, where)
        elif args.command == "stop":
            return stop(store, where, args.id)
        elif args.command == "daemon":
            configure(False)
            return daemon.serve(store.tasks, where, config.daemon.hours())
        elif args.command == "task":
            return run_task(config, file, args.id)
        elif args.command == "update":
            trees = KernelTrees(config.data_dir / "ack", config.kernel, store)
            update(config, store, trees)
        elif args.command == "image":
            fetched(config, args.build)
        elif args.command is None:
            # Without a command: the analysis of what is open, every CVE of it.
            return handed(config, store, file, daemon.ANALYZE, (), None, args.verbose)
        else:
            return handed(config, store, file, args.command, args.cve, args.limit, args.verbose)
    except (GitError, OrchletError, daemon.DaemonError) as error:
        print(f"lpexpert: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0
