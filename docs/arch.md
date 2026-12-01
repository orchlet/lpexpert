# Architecture

## Goal

Upstream Linux kernel CVEs keep accumulating, and every one must be triaged for the
downstream Android kernel. lpexpert has agents decide, for each upstream CVE, whether the
Android GKI kernels built from the configured ACK branches are affected, and whether the
ones that are offer local privilege escalation.

## Terms

| Term | Meaning |
| --- | --- |
| Upstream kernel | Linux kernel |
| Downstream kernel | Android Common Kernel (ACK) |
| GKI kernel | Kernel built from an ACK branch; each release (`rN`) has its own tag |
| LPE | Local privilege escalation |

## Pipeline

1. **Collect.** Mirror linux-cve-announce and turn each announcement into a CVE record: the
   ID, whether it is rejected, the title, the description, the introduced and fixed
   versions with their commits, and the affected files.
2. **Prepare kernel trees.** Keep a local ACK clone with one git worktree per configured
   branch, updated on every start.
3. **Triage.** For each CVE and branch, decide whether the branch is affected. The decision
   is based on the Android arm64 default configuration, that is, the configuration GKI
   uses.
4. **Assess LPE.** For every affected CVE and branch, a second agent judges whether the bug
   offers local privilege escalation on a device running that GKI kernel.

## Building blocks

| Block | Responsibility |
| --- | --- |
| CVE source | Mirror the list and parse announcements |
| Kernel trees | Update the ACK clone and its worktrees |
| Triage | git where it already knows the answer, an agent everywhere else |
| LPE assessment | An agent per affected CVE and branch |
| Results | One SQLite database for CVE records, verdicts, and assessments |
| Configuration | `lpexpert.toml` for everything user-tunable |
| Logging | Rich console output |

- Orchlet orchestrates the agents, through lpexpert's own Claude backend.
- Every start brings the CVE records and the kernel trees up to date and then works through
  what is still open. Progress lives in the database, so an interrupted run just
  continues.

## Decisions

### Claude backend

`ClaudeBackend` lives in lpexpert and drives the local Claude Code CLI headlessly. The CLI
runs the agent loop and provides the tools; lpexpert owns orchestration, configuration, and
results.

The agent's working directory is its whole world. The Claude Code sandbox is part of the
backend, not an option to remember: Bash runs only the configured git commands, writes
nothing outside the working directory, has no network, and neither Bash nor the file tools
read outside the working directories. Worktrees and whatever else an agent needs are placed
under its working directory.

Every agent task gets a timeout, because the CLI retries silently while the API is
unreachable.

### Configuration

One TOML file, `lpexpert.toml`. Unknown keys and wrong types are errors at load time. Each
block adds its table when it is implemented.

### CVE source

The lore archive is the list of record: the kernel documentation names it as the list of
all assigned CVEs. lpexpert mirrors its git epoch,
`https://lore.kernel.org/linux-cve-announce/0`. Every commit of that mirror adds exactly
one message, so a sync is a `git fetch` followed by reading the commits after the head
seen last time. When a CVE has several announcements, the latest decides whether it is
rejected.

### Kernel trees

One bare clone of ACK holds only the configured branches and their release tags
(`<branch>_rN`). Each branch is checked out into its own worktree, which is reset to the
branch tip on every update. An agent works inside exactly one worktree.

Frozen ACK branches take fixes as single `UPSTREAM:` and `BACKPORT:` cherry-picks instead of
stable merges, so the upstream commit itself is rarely in the branch. Every ACK backport
names the commit it backports, so lpexpert keeps an index of that: for each commit of the
clone, the commits its message names.

### Triage

The history settles a triage without an agent in two cases.

- The branch carries a complete fix: every commit of at least one series that fixed the bug
  is in the branch, as itself or as a backport, and no other series' fix is only half here.
- The bug was introduced in a series later than the branch's, none of the affected files is
  in the branch, and no commit of the branch carries or cites a commit that introduced the
  bug. The last two conditions matter because ACK backports features from later series.

Everything else goes to an agent: the code may never have been in this branch, it may be
here only through a backport, the fix may be incomplete, or the GKI configuration may not
build it.

Branches of one kernel, such as the android16 snapshots, share most of their code. A verdict
an agent made on one branch holds for another when every affected file has the same content
and every configuration value the verdict cites is the same, and the verdict rests on nothing
else except commits the announcement lists. The other branch gets that verdict, and its LPE
assessment, without an agent.

The agent gets the CVE record, which affected files are in the tree, what the history
already knows about the listed commits, and the GKI configuration. It is asked to settle the
verdict in as few steps as it can, because an agent verdict costs minutes where the history
costs milliseconds. It answers with a status, a reason, a confidence, a summary, and
evidence; an affected verdict cites the configuration symbol that builds the code.

### LPE assessment

For each affected CVE and branch, a second agent in a fresh session judges whether an
unprivileged local attacker could escalate privileges on a device running that GKI kernel:
how the bug is reached, what the bug class allows, and which GKI mitigations stand in the
way. The result is a potential rating, from high to none, with preconditions, mitigations,
and evidence.

### Results

One SQLite file in the data directory. A verdict belongs to the CVE record it was made
from and to the branch, and is redone when the record changes. Affected and uncertain
verdicts stay open, because new commits in the branch can settle them; the history re-checks
them on every start, and nothing else re-opens a verdict an agent made. Writing a verdict
drops the LPE assessment of the one it replaces.

A verdict records who made it: the history, an agent, or an agent on another branch. An
affected verdict whose LPE assessment is missing, because its run stopped or the assessment
failed, is the first thing the next run takes up.

An uncertain verdict stays as it is until new commits settle it through the history or a
person settles it, so the report lists those CVEs too, after the affected ones.
