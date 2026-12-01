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

### Triage

The upstream fix commit is the first thing to check. When it is an ancestor of the branch,
the branch is not affected and no agent is needed. Everything else goes to an agent: the
fix may be missing because the branch has not merged that stable release, it may be present
as an Android backport with another hash, the code may never have been in this branch, or
the GKI configuration may not build it.

Frozen ACK branches take security fixes as single `UPSTREAM:` cherry-picks instead of
stable merges, so an absent upstream commit says nothing on its own.

The agent gets the CVE record and what git already knows about the listed commits in the
branch, and answers with a status, a reason, a confidence, a summary, and evidence.

### LPE assessment

For each affected CVE and branch, a second agent in a fresh session judges whether an
unprivileged local attacker could escalate privileges on a device running that GKI kernel:
how the bug is reached, what the bug class allows, and which GKI mitigations stand in the
way. The result is a potential rating with preconditions, mitigations, and evidence.

### Results

One SQLite file in the data directory. A verdict belongs to the CVE record it was made
from and to the branch, and is redone when the record changes. Affected and uncertain
verdicts stay open, because new commits in the branch can settle them. Writing a verdict
drops the LPE assessment of the one it replaces.
