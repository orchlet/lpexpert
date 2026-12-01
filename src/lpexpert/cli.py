"""The command line: bring the sources up to date, analyze what is open, report."""

import argparse
import json
import sys
from collections import Counter
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path

from orchlet.errors import OrchletError
from rich.console import Console
from rich.table import Table
from rich.text import Text

from . import analysis, lore
from .claude import ClaudeBackend
from .config import Config, load_config
from .git import GitError
from .kernel import KernelTrees
from .logging import configure
from .store import Potential, ReportRow, Store

MIRROR = "lore/linux-cve-announce.git"
POTENTIALS: tuple[Potential, ...] = ("high", "medium", "low", "unknown", "none")
UNASSESSED = "not assessed"


def positive(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be positive")
    return value


def update(config: Config, store: Store, trees: KernelTrees) -> None:
    """Bring the CVE records and the kernel trees up to date."""
    lore.sync(config.data_dir / MIRROR, config.lore, store)
    trees.update()


def affected(store: Store, branches: Sequence[str], potential: Potential | None) -> list[ReportRow]:
    """The affected CVEs on ``branches``, those with the most LPE potential first."""
    rows = [row for row in store.affected(branches) if potential in (None, row.potential)]
    rank = {name: n for n, name in enumerate((*POTENTIALS, None))}
    return sorted(rows, key=lambda row: rank[row.potential])


def report(rows: Sequence[ReportRow], branches: Sequence[str], limit: int) -> None:
    console = Console()
    for name in branches:
        shares = Counter(row.potential or UNASSESSED for row in rows if row.branch == name)
        if shares:
            listed = ", ".join(f"{n} {mark}" for mark, n in shares.items())
            console.print(f"{name}: {sum(shares.values()):,} affected ({listed})")
    table = Table(box=None, pad_edge=False, show_edge=False)
    several = len(branches) > 1
    if several:
        table.add_column("Branch")
    table.add_column("CVE", no_wrap=True)
    table.add_column("LPE", no_wrap=True)
    table.add_column("Summary")
    for row in rows[:limit]:
        # A Text cell keeps square brackets in a summary from reading as markup.
        cells = [row.cve_id, row.potential or "", Text(row.summary)]
        table.add_row(*([row.branch, *cells] if several else cells))
    console.print(table)
    if len(rows) > limit:
        console.print(f"{len(rows) - limit:,} more; raise --limit to see them")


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
        console.print(f"  {triage.summary}", markup=False)
        for item in triage.evidence:
            console.print(f"  - {item.ref}: {item.note}", markup=False)
        if verdict.session_id:
            console.print(f"  Session {verdict.session_id}", markup=False)
        assessment = store.lpe(cve, name)
        if assessment is not None:
            findings = assessment.findings
            console.print(f"  LPE potential {findings.potential}: {findings.summary}", markup=False)
            console.print(f"  Preconditions: {findings.preconditions}", markup=False)
            for mitigation in findings.mitigations:
                console.print(f"  - Mitigation: {mitigation}", markup=False)
            for item in findings.evidence:
                console.print(f"  - {item.ref}: {item.note}", markup=False)
            if assessment.session_id:
                console.print(f"  Session {assessment.session_id}", markup=False)


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(
        prog="lpexpert", description="Triage upstream kernel CVEs against Android GKI branches."
    )
    root.add_argument("-c", "--config", type=Path, default=Path("lpexpert.toml"))
    root.add_argument("-v", "--verbose", action="store_true", help="show every agent task")
    commands = root.add_subparsers(
        dest="command", description="Without a command: update, then analyze."
    )
    commands.add_parser("update", help="mirror the CVE list and the kernel trees")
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
    listing = commands.add_parser("report", help="list the affected CVEs and their LPE potential")
    listing.add_argument("--branch", action="append", metavar="NAME")
    listing.add_argument("--potential", choices=POTENTIALS)
    listing.add_argument(
        "--limit", type=int, default=50, metavar="N", help="rows to show; 0 for all"
    )
    listing.add_argument("--json", action="store_true", help="print every row as JSON instead")
    one = commands.add_parser("show", help="print a CVE with its verdicts and assessments")
    one.add_argument("cve", metavar="ID")
    one.add_argument("--branch", action="append", metavar="NAME")
    return root


def main(argv: Sequence[str] | None = None) -> int:
    args = parser().parse_args(argv)
    configure(args.verbose)
    config = load_config(args.config)
    store = Store(config.data_dir / "lpexpert.db")
    try:
        if args.command == "report":
            branches = args.branch or list(config.kernel.branches)
            rows = affected(store, branches, args.potential)
            if args.json:
                print(json.dumps([asdict(row) for row in rows]))
            else:
                report(rows, branches, args.limit)
        elif args.command == "show":
            show(store, args.cve, args.branch or list(config.kernel.branches))
        else:
            trees = KernelTrees(config.data_dir / "ack", config.kernel, store)
            update(config, store, trees)
            if args.command != "update":
                job = analysis.Job(
                    analysis=config.analysis,
                    backend=lambda worktree: ClaudeBackend(config.claude, cwd=worktree),
                    runs=config.data_dir / "runs",
                    store=store,
                    trees=trees,
                    cves=args.cve,
                    limit=args.limit,
                )
                if failed := analysis.run(job):
                    print(f"{failed} assessments failed; run again to retry them", file=sys.stderr)
                    return 1
    except (GitError, OrchletError) as error:
        print(f"lpexpert: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0
