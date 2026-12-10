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
| Knowledge | The general ways of exploiting, and what runs showed of kernels, images, devices |
| Queue and daemon | Tasks wait in the database; a daemon runs them one at a time, each in a process of its own, and exits when none waits |
| Results | One SQLite database for CVE records, verdicts, assessments, and exploits |
| Configuration | `lpexpert.toml` for everything user-tunable |
| Logging | Rich console output |

- Orchlet orchestrates the agents, through lpexpert's own Claude backend.
- Every task brings the CVE records and the kernel trees up to date and then works through
  what is still open. Progress lives in the database, so an interrupted task just
  continues.

## Decisions

### Claude backend

`ClaudeBackend` lives in lpexpert and drives the local Claude Code CLI headlessly. The CLI
runs the agent loop and provides the tools; lpexpert owns orchestration, configuration, and
results.

The agent's working directory is its whole world. The Claude Code sandbox is part of the
backend, not an option to remember: nothing is written outside the working directories, there
is no network, and neither Bash nor the file tools read outside them, beyond what an agent is
lent. The agents that judge have no shell and run nothing. The agent that writes an exploit
has a shell that refuses nothing inside the sandbox, as the user asked, and is lent the
compiler of the host's to read and not to change; what it compiles runs on the device alone.
Worktrees and whatever else an agent needs are placed under its working directory.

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

### Device

Nothing is built for a device. The kernel of a release is the image Google built, Android is a
Cuttlefish image with the kernel spliced in, and it runs in QEMU under TCG, since the host is
x86 and has nothing that runs an arm64 guest.

The emulator is QEMU on a branch of lpexpert's own (`orchlet/qemu-ack` on GitHub), with changes
that make the guest faster. The guest may see nothing of them but time, and a guest that is right comes before one
that is fast: before the first run of a lab on an emulator, and again when the emulator's binary
changes, the lab checks the time of the guest under load, the counter, `CLOCK_MONOTONIC` and
the sleeps, and refuses the emulator when it is not sound.

### Exploit

For each CVE whose LPE potential on a branch is one of the configured ones, agents write an
exploit for the last affected release and prove it on a device, in rounds, each agent in a
session of its own:

1. **Exploit.** An agent works in the branch's worktree at that release, with the kernel's
   symbol table, configuration, and types as its compiler laid them out, the LPE assessment,
   what the rounds before left, and, when the same CVE was worked on on another branch, what
   that work left. It puts the exploit's C files in `exploit/` and ends its turns with
   requests to run; the harness compiles them, runs the result on the device, as an
   untrusted app or, when the agent asks for it as a development aid, as the shell user, and
   answers with what the exploit printed, how it ended, and the end of the kernel log. The
   agent goes on until it gives its last word, success or failure, and writes an account of the
   round.
2. **Evaluate.** When the agent says it succeeded, or the device saw a secret in one of the
   runs, an independent agent reads the exploit, the account, and what the device reported
   for each run, and judges whether the success is real, by whether the privilege comes from
   the bug the CVE names, which another bug may serve. It is: the CVE is done, with the
   exploit and its documents; and if the exploit used a reusable idea that the exploit
   knowledge does not hold yet, the evaluator records that idea for the review.
   It is not: the round goes to the reflection as a failure.
3. **Reflect.** After a failure, another independent agent reads what the rounds left: what
   was done poorly, what was not explored, which ideas are worth trying. If it judges that
   the CVE cannot be exploited, the CVE is done with a document saying why. Otherwise it
   writes a feedback document, and a new exploit agent starts the next round from the
   exploit and the documents of the rounds before.

None of the three writes the knowledge. Each records what a run showed, and what it would
change in the knowledge, in the raw knowledge of its CVE; when the round is judged, the
review, one agent for the whole project, writes the knowledge from what the rounds recorded.

The exploit agent is started at most `rounds` times for a CVE on a branch. When that is used
up without a success the CVE is failed, for now, and what every round left is gathered in
one place. Rounds are counted in the store, so a run that was interrupted is taken up where
it stopped, and starting `lpexpert exploit` again cannot get past the limit. A round that was
open when the run was interrupted goes on in the session of its last turn, with the exploit,
the documents and the runs as they were left.

Every agent writes its analysis into a markdown document and keeps its last message to one
JSON object, since the output of a turn is limited. The prompt says where the document goes
and the harness checks for it: an agent that ended without it is asked again in its own
session, and so is one whose turn failed, on the network or on its quota; one that fails
twice in a row is started again from scratch, at most `attempts` times. A turn that runs out
of time is cut and the session goes on from there. A step has no time budget unless one is configured: the number of times an
agent is started is the limit, and a round ends with its agent's last word.

The knowledge of the project is kept in its repository, under `knowledge/`, and is meant to
grow. `knowledge/exploit/` holds the general, reusable ways of exploiting ACK kernels, one
markdown document to an idea and an index that says in which order to read them. What running
code showed is kept in three layers, because three parts of a device change on their own.
`knowledge/kernel/<release>/` holds what the GKI kernel of one release fixes: its code paths,
its configuration, its layout. `knowledge/android/<image>/` holds what the Android image
fixes: its policy, what it lets an app read and call, what it ships.
`knowledge/device/<name>/` holds what the machine fixes that the two run on: for the
emulator, how long things take there, how often a race is won there, and what the test bed
gives away. The device is named in the configuration and is `emulator/lpexpert` by default;
an image is named by its target and its build. A fact of the image is thus written once, for
every kernel that runs in it, and one of the emulator is not taken for one of a phone. An
agent is lent the whole tree and told the four directories of its case: what was measured on
another release of its branch mostly holds on its own, and is checked in a run before it is
leaned on. Some documents are written by hand, from what public exploits show.

Agents record, and a review writes. An agent at work changes nothing in the knowledge. What a
run shows it puts into the raw knowledge, through a tool of lpexpert's, and the knowledge is
written from the raw knowledge by the review. The raw knowledge is uncensored on purpose: an
entry may name the CVE, the runs that showed it and what the exploit did, for it is read by
the agents of that CVE alone and by the review. Every entry says who wrote it — the role, the
CVE, the branch, the round — and where its facts belong, by the kernel release, the Android
image and the machine of its case, so that the review finds the runs behind it and the three
directories to write into. A change to a
document of the knowledge is a proposal: the agent reads the document as it is and sends a
diff, and the diff is kept with the document it was made from and changes nothing until the
review applies it. An agent reads the raw entries of its CVE, whoever of the three roles wrote
them, and may amend one; an amendment says who made it and what it changed.

The review is one agent for the whole project, and its session is reused, so that what it
learned of the knowledge's form is not learned again at every pass. A pass runs when a round
is judged: the entries the agents of the round left are put in its queue, and it takes them
one by one. It reads the runs behind an entry, decides which layer and which document it
belongs to, merges it with what is held, rewrites it in the knowledge's form, and writes it
through the same tool and under the same check as every write of the knowledge. For every
entry it says what it came to: the documents it went into, or why it was dropped. An entry
leaves the raw knowledge once reviewed, so that nothing piles up; what stays is a line in the
store saying who recorded it and what it became. A pass that fails costs the case nothing:
its entries wait for the next. The review also looks again at what it wrote: after a
configured number of documents have been made or revised, and once more when the work runs
out, it reads whole every document changed since the last look and corrects it.

A document of the knowledge is about its subject and nothing else, and that holds of every
layer alike. It is written for an agent that works on another bug, on another run, and
reads as true whoever measures it again. So it names no CVE, and nothing of the work that
produced it: no run, round or session, no stage of an exploit, no count of attempts, no
"the exploit", "the victim" or "the spray". A measurement says what was measured, as what and
with what, and what it came to, in a way another agent can repeat: "a thread that execs parks
for 100 to 420 ms while three passes of `mprotect` over 16384 VMAs hold the write lock", not
"runs 7 to 27 held the lock 197-424 ms". What one bug's exploit did step by step, how its
primitives were chained, and what came of trying, belongs to that CVE's notes and to its
entries of the raw knowledge, which only the agents of that CVE read, on whichever branch it
is taken up. When a way of exploiting is general, it is a document of `knowledge/exploit/`,
told so far as the idea goes.

The same CVE is taken up on one branch after another, and the later work does not begin
where the first did. When the work on a CVE has ended on another branch, every agent of its
case on this one finds what that work left in its working directory, under `earlier/<branch>/`:
the page that says how it ended and what every round came to, the exploit as its last round
left it, and the documents of its rounds. It is this project's own work on the same CVE, so
the rule against reading someone else's exploit does not hold of it, and an agent may build
on it; it is lent as the materials of that CVE and changes nothing in the knowledge. What was
measured on another kernel is not true of this one: the prompt says that the approach is to
be taken over, and that no address, offset or timing is, since those are in `lpx/` and had on
the device. The account of the round says what was taken from there and what had to change.
The evaluator and the reflection are told that the agent was given it: the first judges
whether the exploit reaches the bug in the kernel of this release, as it judges any other
and by the same rules; the second says what of the earlier work is still worth trying here.

The agent that writes works from an attacker's position. The exploit runs as an ordinary app,
`untrusted_app`, with no permission but the Internet and nothing else, and everything has to come
from there:
that is where a real attacker starts, and the stricter of the two places an exploit may start
on a test device, an app or an adb shell. The agent may also run it as the shell user, uid
2000, while it develops, to see what the kernel and the system give to code with room to look
around. That is a development aid and proves nothing: only what a run as an app proves is
judged. What the attacker knows beforehand is the kernel's
source, symbol table, configuration, and how its compiler laid out its types, the general ways
of the exploit knowledge, and what the web says about the bug; what an app can see and do on the
device it learns by running code there. The agents may search the web for what is known about
the bug and for the general ways of exploiting kernels, and may not read an exploit or a proof
of concept of the CVE at hand, not even to compare with: the exploit is the answer this work
is to find. What the project's own earlier work on the CVE left on another branch is the one
exception, lent under `earlier/`. The first round of a CVE reads the knowledge before the tree
and keeps what the web has on the bug in `notes/round-1/RESEARCH.md`. The test bed gives what
a device keeps: every run starts from one snapshot, so KASLR's slide is the same in every run,
and the report of a run shows the kernel log, where an oops prints addresses. The three prompts
say so, and that
an exploit with an address taken from a report is no success: it has not got past KASLR by
anything an app has. It may end its work with one to show what it does once it has an
address, and its document says so; the evaluator says how far the exploit gets without it.

The device holds two secrets before each run, new every time: one that only uid 0 can read
and one that only a process outside the app's SELinux domain can read. An exploit proves
privilege by printing them, and the device, not the agent, looks for them in what was
printed. A run as the shell user gets secrets of its own, on the same terms for that user: one
that only uid 0 can read and one that only a process outside the domain `shell` can read.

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

An exploit record belongs to the CVE and the branch and names the release the exploit
was tried on and how the work ended: `exploited` when an evaluator believed a success,
`unexploitable` when a reflection judged that no round would help, `failed` when the rounds
were used up. It says how many rounds and runs there were, the most a run proved, where the
exploit and the materials of every round are, and which documents of the exploit knowledge
came out of its work. A row per round says how often its agent was started, what it claimed,
what the device proved, and what the evaluator and the reflection decided. A CVE with a record is
left alone until it is named explicitly; one with rounds but no record is taken up again.

The raw knowledge is in the same file. A row per entry says who recorded it, for which CVE and
round, on which kernel release, image and machine, and what the review made of it; the text of
the entry is dropped once reviewed. A row per pass of the review says which session ran it and
which entries it took, and a pass is gone on with in the session of the one before it.

The queue is in the same file: a row per task says what was handed in, when, and how it ended.

### The queue and the daemon

Triage and exploits take hours, and more work arrives while they run. A command that hands
out work — `lpexpert analyze`, `lpexpert exploit`, or none — no longer runs the stage itself.
It puts a task in the queue, sees to it that a daemon lives and starts one when none does, and
shows the task's output until the task ends: as the command ran in front of the user before,
with the work going on in the daemon, so that work can be handed in at any time from another
terminal. The daemon takes tasks one at a time, in the order they were handed in. It exits when
none waits, and keeps receiving tasks while some are left.

A task is what one command would have done: the stage, its CVEs and its limit, under the
configuration file the command was given. One task runs at a time on the machine, since the cases
share the kernel trees, the labs and the store: the queue is there for convenience, not for
throughput.

Each task runs in a process of its own, which the daemon starts under the task's own
configuration file, whichever configuration started the daemon. The stage runs as the command
ran it, a stage that dies takes no daemon with it, and the daemon stays a small loop that
starts, watches and interrupts processes. What the daemon and its tasks print goes to one log,
`daemon.log`, and the command that follows a task prints the task's part of it.

A task is stopped through the database and a signal. `lpexpert stop`, given ids or nothing for
every task not ended, marks the tasks stopped; the daemon, which watches the task it runs,
interrupts its process as Ctrl-C did. The daemon itself is stopped by a signal like any process:
it interrupts its task, marks it stopped and exits, and the tasks that wait keep waiting. The
work of a stopped task goes on where it stopped when the same work is handed in again.

Three files are locked under the data directory, each by `flock`, which dies with its holder.
The daemon holds one for its life, so that there is never a second, and a client can tell whether
one lives. A second serializes the taking of tasks with the handing in, so that no task is
handed in just as the daemon finds nothing to do and exits. The process of a task holds the
third for its life, so that one task runs at a time whatever became of the daemon that started
it.

`[daemon] quiet` names the hours of each day in which no task runs, as tokens cost more then.
The daemon takes no task in them. A task that runs when they begin is interrupted and goes back
to the queue, to be taken again when they end: a round left open goes on where it stopped, in
the session of its last turn, so the turn in progress alone is lost. So the pause depends on no
session of whoever watches.
