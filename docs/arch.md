# Architecture

## Goal

Upstream Linux kernel CVEs keep accumulating, and every one must be triaged for the
downstream Android kernel. lpexpert has agents decide, for each upstream CVE, whether the
Android GKI kernels built from the configured ACK branches were ever affected, whether the
bugs that were offer local privilege escalation, and it has an agent write an exploit for
the ones that do and prove it in an emulator.

## Terms

| Term | Meaning |
| --- | --- |
| Upstream kernel | Linux kernel |
| Downstream kernel | Android Common Kernel (ACK) |
| GKI kernel | Kernel built from an ACK branch |
| Release | A GKI kernel that Google built from a release tag (`<branch>_rN`) and published |
| Ever affected | At least one release of a branch carries the bug |
| Last affected release | The newest release of a branch that carries the bug |
| LPE | Local privilege escalation |

## Pipeline

1. **Collect.** Mirror linux-cve-announce and turn each announcement into a CVE record: the
   ID, whether it is rejected, the title, the description, the introduced and fixed
   versions with their commits, and the affected files.
2. **Prepare kernel trees.** Keep a local ACK clone with one git worktree per configured
   branch, updated on every start, and the list of the official releases of each branch.
3. **Triage.** For each CVE and branch, decide whether a release of the branch was ever
   affected, and which one was the last. The decision is based on the Android arm64
   default configuration, that is, the configuration GKI uses.
4. **Assess LPE.** For every CVE a branch was ever affected by, a second agent judges
   whether the bug offers local privilege escalation on a device running the last affected
   release.
5. **Exploit.** For every CVE with LPE potential, a third agent writes an exploit and
   proves it against the official image of the last affected release, running Android in
   QEMU.

## Building blocks

| Block | Responsibility |
| --- | --- |
| CVE source | Mirror the list and parse announcements |
| Kernel trees | Update the ACK clone, its worktrees, and the release lists |
| Triage | git where it already knows the answer, an agent everywhere else |
| LPE assessment | An agent per affected CVE and branch |
| GKI builds | Download the artifacts of an official release build |
| Device | Boot Android on a GKI release in QEMU and run a program in it as an app |
| Exploit | An agent per CVE with LPE potential, in a loop with the device |
| Results | One SQLite database for CVE records, verdicts, assessments, and exploits |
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

Google publishes, for each kernel series, the list of its releases with the commit of each
tag and the number of the build that made its kernel. lpexpert keeps that list with the
clone and checks that every tag of it resolves to the commit it names. The kernel of a
release is the artifact Google built, and lpexpert downloads it; it builds no kernel.

### Triage

A device stays on the release it shipped with, so a CVE matters as long as any release of a
branch carries it, not only while the tip does. The question is therefore whether the branch
was ever affected, and the answer names the last release that was.

The history finds that release without an agent. A commit of a branch is in every release
from the first one that contains it on. The fix of a CVE is in a release when every commit
of at least one kernel series that fixed the bug is, and the release before the first one
that is, is the last release without the fix. The verdict is made there, on that release,
and not on the tip. When the first release of a branch already carries the fix, no release
was ever affected.

A judgment that a release is not affected says nothing about an older one with other code, so
it is checked against every older release: where the affected files, the configuration it
cites, and the commits the announcement lists are the same, it holds, and where they differ,
the older release is judged too. That is what makes the verdict say whether the branch was
ever affected and not only whether its newest release is.

On that release the history settles a triage without an agent in one more case: the bug was
introduced in a series later than the branch's, none of the affected files is in the
release, and no commit of the release carries or cites a commit that introduced the bug.
The last two conditions matter because ACK backports features from later series.

Everything else goes to an agent: the GKI configuration may not build the code, the code
may be here only through a backport, or the fix of another series may be only half here.

A judgment is made for one revision and holds for another, a release of another branch or an
older release of the same branch, when every affected file has the same content in both,
every configuration value the judgment cites is the same, and the commits the announcement
lists are in both or in neither. A judgment that reasons about any other commit is made anew.
The same code under the same configuration is affected the same way. This is also what
keeps a verdict when a new release comes out: a release changes few files, so most verdicts
hold for it without an agent.

The agent gets the CVE record, which affected files are in the tree, what the history
already knows about the listed commits and in which release a missing one lands, and the GKI
configuration. It is asked to settle the verdict in as few steps as it can, because an
agent verdict costs minutes where the history costs milliseconds. It answers with a status,
a reason, a confidence, a summary, and evidence; an affected verdict cites the configuration
symbol that builds the code.

The agents of one branch work through one release at a time: the branch's worktree is
checked out at the release, every CVE judged there is assessed, and the worktree moves on.

### LPE assessment

For each CVE a branch was ever affected by, a second agent in a fresh session judges
whether an unprivileged local attacker could escalate privileges on a device running the
last affected release: how the bug is reached, what the bug class allows, and which GKI
mitigations stand in the way. The result is a potential rating, from high to none, with
preconditions, mitigations, and evidence.

### Exploit

For each CVE whose LPE potential on a branch is one of the configured ones, a third agent
writes an exploit for the last affected release and proves it on a device. The agent works
in the branch's worktree at that release, with the kernel's symbol table and configuration,
one CVE at a time. It never touches the device: it puts the exploit's C files in a directory
and ends its turn with a request to run. The harness compiles them, runs the result on the
device as an untrusted app, and answers with what the exploit printed, how it ended, and the
end of the kernel log; the same conversation goes on until the agent gives its last word.
Each turn has a limit of its own: one that is still going when it runs out is cut, the
harness runs whatever the agent has in the directory by then, and the conversation goes on
from there, since an agent can think for twenty minutes at a stretch and a turn that never
ends would take the whole attempt.

The device holds two secrets before each run, new every time: one that only uid 0 can read
and one that only a process outside the app's SELinux domain can read. An exploit proves
privilege by printing them, and the device, not the agent, looks for them in what was
printed.

### Results

One SQLite file in the data directory. A verdict belongs to the CVE record it was made
from and to the branch, names the revision it was made on, the last affected release, and
the first release that carries the fix. It is redone when the record changes and when the
last release without the fix moves: an affected verdict made on the newest release is
looked at again when the next release comes out without the fix. A release does not change
after it is published, so nothing else re-opens a verdict.

What an agent decided about one release is kept on its own, by CVE, branch, and release. It
outlives the verdict it went into: it is what lets the next run place a verdict without asking
again, on that release and wherever it holds. An LPE assessment belongs to the release it was
made for. It is taken over for another release, or another branch, when what it rests on is
the same there, and made anew otherwise.

A verdict records who made it: the history, an agent, or an agent on another revision. An
affected verdict whose LPE assessment is missing, because its run stopped or the assessment
failed, is the first thing the next run takes up.

An exploit record belongs to the CVE and the branch and names the release the exploit was
tried on: the most a run proved, how many runs it took, and where the source is kept. A CVE
with a record is left alone until it is named explicitly.

An uncertain verdict stays as it is until a new release moves the one it was made on or a
person settles it, so the report lists those CVEs too, after the affected ones.
