# Changelog

Newest first.

## 2026-12-10

- The Android 17 image on a kernel of android16-6.12-2025-09 does not boot with SELinux
  enforcing, and why is written down under *Materials*: the image's own modules are built
  for 6.18, and without the SELinux class `memfd` system_server is refused the ashmem
  device by Android 17's policy. Permissive it boots. Each image stays with its series.
- What another machine needs is written down. The README has the requirements, how the
  emulator is built from `orchlet/qemu-ack` (built from a fresh clone on this day), the
  installation, and the commands. *Project setup* lists the programs that are run by name
  with what needs each, the room and the network, and no longer the orchlet checkout of one
  machine; the emulator is named by where it is published, not by the clone it was made in;
  the proxy is an example, not this machine's.
- `lpexpert image [N …]` fetches the Cuttlefish image and the host package of the builds
  named, or of those `[device] images` gives the branches when none is, and says what each
  is (its Android version, SDK, date, and the kernel it ships) from the build's `BUILD_INFO`
  and `kernel_version.txt`. Before, an image was had only from the first boot of a lab,
  inside a run that spends tokens, and what a build number stood for was found by hand.
- orchlet is taken from the archive of its repository on GitHub, at the commit this project
  is tried against (`c0726ac`), in `pyproject.toml` and in the configuration of pre-commit;
  the README links the repository. It was named by a path of one machine, so the project
  installed nowhere else.
- `.claude/`, where Claude Code keeps what is local to a machine, is ignored.
- The old knowledge sorted by hand into the three layers. The 72 documents under
  `knowledge/devices/` are gone: 89 stand under `knowledge/kernel/<release>/`, 21 under the
  two images of `knowledge/android/` and 24 under `knowledge/device/emulator/lpexpert/`. A
  fact stays in the directory of the release where it was measured, and a document of an
  image or of the machine says on which kernel it was measured. The text is the old text,
  cut and merged; the leads that point at another layer name its documents by their titles.
  The six documents that the run of CVE-2026-43284 on r32 left under the old layout are
  merged into the image's.
- A task runs under the configuration file it was handed in with. The daemon had started
  every process of a task under its own configuration, so that work handed in through a
  second file on the same data directory ran under the first. `task` keeps the file, by its
  absolute path; the same work under another file is other work; a process started under
  another file than its task's is refused.
- Two lessons: agents of the session that watches and the agent of a run share the rate
  limit of the account, and what is only on disk is one reboot from gone.

## 2026-12-09

- A queue and a daemon. `lpexpert`, `analyze` and `exploit` no longer run a stage
  themselves: each hands a task to the queue in the store (schema 8, table `task`), sees to
  it that a daemon lives and starts one when none does, and shows the task's output until it
  ends. The daemon runs one task at a time, in a process of its own, exits when nothing
  waits, takes over from a daemon that died, and is stopped by a signal like any process.
  `lpexpert tasks` lists the tasks; `lpexpert stop [N …]` stops tasks, the running one by
  interrupting its process as Ctrl-C did. `[daemon] quiet` names the hours of each day in
  which no task runs: a task that runs when they begin is interrupted and taken again when
  they end. Three locks and one log under `<data_dir>/daemon/`. Tried with processes of the
  operating system, the stages failing at once for want of a repository.
- The tally of what the agents of a branch spent counted nothing from 2026-12-06 on, since
  the CLI's stream went into `stdout.log`: it took the stream for one JSON object. It reads
  the result event at the end of the stream now. The logs of the runs since say nothing of
  the spend; the CLI's transcripts still do.
- The knowledge in three layers, recorded and reviewed. `knowledge/kernel/<release>/`,
  `android/<image>/` and `device/<name>/` (`[knowledge] device`, `emulator/lpexpert` by
  default) take the place of `knowledge/devices/<release>/`. An agent at work writes no
  document: it records what a run showed as an entry of the raw knowledge (`record`, kept in
  the store) and proposes a change to a document with `revise`; it reads and amends the
  entries of its CVE alone. One review, with a session it goes on with, takes the queue once
  a round is judged, writes the knowledge through `revise` and `remove`, and the entries leave
  the raw knowledge. After `[knowledge] check` documents changed, and when the work runs out,
  it reads again what it wrote. Schema 7: `knowledge_entry` and `knowledge_review`;
  `exploit_round` loses `ideas`; `exploit.ideas` names the documents the entries of a case
  went into. The documents under `knowledge/devices/` are sorted into the layers by hand, in
  the commit that follows.
- An entry says where its facts belong. Who recorded it is kept with the kernel release, the
  Android image and the machine of its case, and the review is told the three directories once
  for each case of a pass, before its entries. A first pass with the real CLI, on six entries
  recorded by hand, had named the image by its release and the machine by guess.
- What the agent and the evaluator of CVE-2026-43499 on android16-6.12-2025-09 (r35) left in
  the knowledge: two new ways of exploiting (`a-stale-pi-blocked-on-walked-by-a-change-of-policy.md`:
  a thread whose `pi_blocked_on` still names a waiter of a dead frame of its own is walked by a
  change of its policy from another thread, with a forged waiter;
  `the-cred-of-a-process-just-forked-through-a-sysctl-entry-that-prints-bits.md`: a sysctl
  entry whose handler prints what its `data` names, aimed at the list of tasks, gives the
  address of a cred without perf), ten documents of the device, and a correction in the unlink
  of a tree node: the second store lands at `V + 8`, or at `V + 16` when the word there is the
  node, and never at `V`. One section that told the steps of one exploit's run by their cost
  was cut.
- What the agent and the evaluator of CVE-2026-64560 on android16-6.12-2025-09 (r38) left in
  the knowledge: a new way of exploiting (`a-frame-held-from-user-mode.md`: where no call
  waits with bytes at the place of a dead stack object, a call that returns lays them and the
  thread spins until another thread, having read its count of involuntary switches, makes the
  walk), six documents of the device (the race of a pid lookup against a sighand lock won once
  in about 5,400 attempts; where the frames of two calls lie; what the test bed costs; a cred
  by `capset()`; what a thread with `fsuid` 0 reads; the context of the shell domain once
  permissive), and revisions of four documents of the exploit knowledge with a correction (a
  6.12 tree has no file of `randomize_kstack_offset` under `/proc/sys/kernel`). The setting of
  the race lost the parts that were one exploit's.

## 2026-12-08

- What the agent and the evaluator of CVE-2026-98260 on android16-6.12-2025-09 (r39) left in
  the knowledge, the first case lent the work of another kernel: a new way of exploiting
  (`spend-the-once-a-boot-warning-on-a-victim-reaped-before-its-free.md`: where a bug warns on
  the path that leaves the stale state, the first warning of a boot is drawn by a real round
  whose unlink runs while the stale object is still allocated), a document of the device (what
  an exec does to the timers of its thread, what the first warning of a boot costs, a reap
  through a timer that is still allocated), a correction of the tracepoints of the allocator
  (an event on `kmem_cache_alloc` reports nothing of `sock_kmalloc()`, which reports on
  `kmalloc`: what had looked like an event that falls silent), and revisions of three
  documents of the device and four of the exploit knowledge. One sentence that told a round of
  one exploit was cut.
- The same CVE on another kernel is lent the work done on the first. When a CVE was worked on
  on another branch and that work ended, every agent of its case on this one finds what it left
  under `earlier/<branch>/` in its working directory: the page that says how it ended and what
  every round came to, the exploit as its last round left it, and the documents of its rounds.
  It is the project's own work on the CVE, so the rule against reading another's exploit does
  not hold of it. The prompt tells the agent to take the approach over and no address, offset
  or timing, the evaluator and the reflection are told that the agent was given it, and
  nothing of it goes into the knowledge.
- What the agent and the evaluator of CVE-2026-64560 on android17-6.18-2026-09 (r2) left in
  the knowledge: eighteen documents of the device, told as what was measured and what it came
  to (the rate of a race between a pid lookup and a sighand lock against a non-leader exec,
  where the frames of two calls lie on the kernel stack of a thread, what a socket option
  that patches the text costs, the alias of the image), what was added to two and revised in
  six documents of the exploit knowledge. The document that was the recipe of the bug in the
  directory of the device and three that told the experiments of one exploit's loop were
  kept out; eleven that said the same thing as another are one document each.
- The knowledge speaks of no run of the work any more. A sweep with a wider net than the
  check found what the cleaning of 2026-12-07 left in eighteen documents: a count of runs, a
  total over a run, the steps of one exploit's round, times in seconds of a run. They say
  now what was measured and when.
- `revise` and `publish` refuse a count of runs too (`3 of 4 runs`, `2 runs`), the form the
  check did not see: how often something came off is said as a rate. A lesson says to search
  for the rule's own words once more, with a wider net than the check, after a cleaning by
  hand.

## 2026-12-07

- What the agent and the evaluator of CVE-2026-98260 on android17-6.18-2026-09 (r13), the
  first success on the general knowledge, left in it: two documents of the device (a
  single-threaded process takes the context of another domain when the policy is
  permissive; a qword that ends with the enforcing byte changes nothing else), what was
  added to the park of a thread in `exec_mmap`, to the test bed's document and to four
  documents of the exploit knowledge. Three documents of the device that told the chain of
  this CVE, step by step and without one number the gate could catch, were kept out.
- The knowledge is general again. The five exploit documents lose their section "This
  exploit as the example"; the device documents drop their run and round numbers, their
  dates of work and the roles of one exploit, and are told as what was measured and what
  it came to. The prompts say where the line is, and `revise` and `publish` refuse a
  document that names a CVE or a run or a round by its number.
- What the agent of CVE-2026-98260 on android17-6.18-2026-09 (r13) added to the knowledge in
  two rounds under glm-5.3: two documents of the device (how to park a thread in
  `exec_mmap` with a helper, and how a `kfree_rcu` block and SLUB's lists hand a freed
  slab back) and a correction of the third (the shell user cannot turn tracing on; numbers
  of the image; what recycling a slab page costs). No secret was read in those rounds, 62
  runs as the shell user and none as an app; the batch is run again from zero under glm-5.4.

## 2026-12-06

- The agent CLI now streams (`--output-format stream-json --verbose`) through `stream.py`,
  which drops the CLI's per-token `thinking_tokens` frames: a turn's events land in the
  attempt's `stdout.log` as they happen and stay readable, and the backend reads back only
  the closing `result` line.
- What the agent and the evaluator of CVE-2026-98260 on android16-6.12-2025-09 added to the
  knowledge: four documents of the device (`android16-6.12-2025-09_r39`), a way of exploiting
  (`a-victim-parked-on-a-lock-dies-when-the-exploit-says.md`) and revisions of five documents
  of the exploit knowledge. So for what the agent and the evaluator of CVE-2026-64560 on
  android17 added on 2026-12-05, committed then without an entry here.
- What the agent of CVE-2026-64560 on android16-6.12-2025-09 (r38) left of the device in the
  knowledge: `what-an-app-meets-on-this-device.md`. The five-CVE batch was reset afterwards
  for a rerun on another model; the exploit materials and their rows are gone from the store.

## 2026-12-05

- The documents of the devices say what the emulator as it is costs, beside what the emulator
  as it was cost, and which of what was measured then no longer holds.
- The emulator is faster: five commits on the branch `lpexpert` of the clone of QEMU. Under TCG
  without icount the counter is read without the big lock, a thread tries the lock a hundred
  times before it sleeps on it, and the thread of a cpu that halted waits 200 us for what wakes
  it. A busy thread on seven cpus is held for 5 to 50 us one part of the time in a hundred
  instead of 48, and a loop that reads the counter every 64 turns runs eight times as fast. Why
  the guest sees nothing of it but time, what it gave, and how it was checked, are written into
  the implementation.
- `bench/` measures an emulator against another: `holds.py`, what a guest thread sees of holds,
  and `costs.py`, what one operation costs in the guest.
- A lab checks the time of its guest on an emulator before its first run on it, and again when
  the emulator's binary is not the one it was checked with. `clockstress.c` runs for 60 seconds
  in the guest: the counter and `CLOCK_MONOTONIC` never go backwards, on a cpu nor from one cpu
  to another, no sleep ends before its moment, and the program ran as long as it was asked, by
  the clock of the guest and by that of the host.
- Unpack the links of a zip archive as links, and refuse an archive whose link leads out of it.
  The NDK links `clang` to the compiler of its version; the unpacker wrote the name of the
  target where the link belongs, so a toolchain fetched into an empty directory could compile
  nothing. The toolchain in use was unpacked another way, so nothing showed it until a benchmark
  run fetched the NDK into an empty directory.
- A test of a guest that answers no more went to adb itself: it started an adb server on the
  port of lpexpert and left it behind. The guest of that test connects nowhere now.
- Write down what was read in the source of QEMU about the emulator's speed and the plan to
  measure two changes of it, into the implementation.
- An exploit agent whose turn failed is asked again in its session, and its round starts from
  scratch only when the next turn fails too. Every failure started the round again and
  dropped what its runs had proved from its row; that a session goes on after a killed turn
  was shown by the first round taken up again.
- A turn that did not end runs only what it changed in `exploit/`. A cut compared the exploit
  with the round's beginning, so a turn cut after runs made one more of the same exploit.
- Say where the time of the vCPU threads goes under TCG, from `perf` over one race: 39 % in
  the generated code of the guest, 46 % in the code of the emulator (looking blocks up,
  walking page tables, system registers, pointer authentication) and 11 % in the kernel,
  mostly waking a thread that waits for a lock of the emulator. The holds a guest thread sees
  are that cost, not the scheduler of the host.
- Write what holds guest threads under TCG into the implementation: a busy guest thread is
  off its cpu most of the wall time in short holds, which the race of an exploit is won
  through, so such a race is easier on the test bed than on a phone. The host is to be quiet
  while a run measures or races.
- Keep a commit named by digits alone in the backport index. The index took every run of
  digits for a number and dropped it, but the abbreviation of a commit is digits alone once in
  about 180, and the landing of such a commit on a branch was wrong. A run of digits is now
  kept when the clone has a commit it spells; every branch is read whole again at the next
  update. The commits of the tests' fixture are dated, so that the case is always before the
  tests: it was one of the causes that made the suite fail now and then.
- A round that an earlier run left open goes on where that run stopped, in the session of its
  last turn and without a start more. The rerun of CVE-2026-64560 on android17 was killed by
  the limit of 18 hours of the script that launched it with round 1 open: 18 hours, 47 turns
  and 35 runs as an app, which a restart would have begun again from nothing. After every
  turn and every run a round is now kept with the materials and its row says its session and
  what the runs proved, and the next run puts the round back from there after checking the
  kernel tree out.
- Drop a lab only when another is built. Every boot made room for a lab, also when the lab
  of the release was there and used again: the run that was taken up again dropped the lab of
  `android16-6.12-2025-09_r40` for nothing, which costs six minutes when it is built again.
- Cut a turn after two hours instead of one. The limit is on a turn, which is several
  answers, and at an hour six of the 47 turns of a round in 18 hours were cut, each on a
  request in flight; the longest turn that ended by itself took 50 minutes.

## 2026-12-04

- Cut a turn after an hour instead of 900 seconds. With no time budget on a step the cut is
  only the guard against a turn that will never end, and the shorter limit threw away answers
  that were on their way: in a rerun five turns of an agent were cut in 97 minutes, three
  with nothing answered, and an answer of the gateway took 41 minutes once. The CLI itself
  waits 50 minutes for one answer.
- Run the binary itself, not its package, as the shell user. The first rerun asked twice
  for a run as the shell user and got `ENOEXEC` both times: the device was handed the
  package of the app for a run that needs the binary, and the shell of that user parsed
  an APK as a script. The agent took the shell user for closed on that device.

## 2026-12-03

- Write the first documents of two devices into the knowledge, `android16-6.12-2025-09_r40`
  and `android17-6.18-2026-09_r13`: what the app, the shell user and root may do, how the
  kernel is built and where it lies in memory, and what the test bed gives away with how
  fast it runs. They were measured on the labs rather than learned by agents, so that the
  first agent on a device starts with them: every path of `/dev` opened by each user, the
  sockets and the calls, the switches of the configuration and what they mean, KASAN built in
  and idle on a CPU without MTE, the slab caches, and what a syscall, a page fault, a context
  switch and a fork cost under TCG.
- Give the exploit agent the tools of a developer. Its shell refuses nothing inside the
  sandbox, as the user asked, and it is lent the compiler of the host's, read-only, to check
  what it wrote before a run. Rules on what a shell may run cost more than they kept: two
  agents took one refusal for a closed shell. The sandbox was measured again for this shell
  and showed `/tmp` readable from every working directory, with the notes of earlier rounds
  in it; the sandbox settings deny it now. The same probe showed the shell inheriting the
  CLI's credential from the environment, which stays open and is written down.
- Make the time budget of a step optional, with none by default. The user asked for it: the
  number of times an agent is started limits the work, and a budget cut rounds short. A step
  now ends with its agent's last word; a turn is still cut after `turn` seconds. Nothing ends
  a step whose agent never gives its last word, which a run left unattended should watch.
- Run the exploit as the shell user without restarting adbd. adbd gave up root for the run
  and took it back to collect, two restarts that cost twenty seconds of a thirty-second run
  and failed at times; one command of root's now hands the run to the shell user in the domain
  `shell`, by the `su` of a userdebug build and a change of context. A run of three seconds
  takes 9 instead of 12, and one that leaves a child behind 13 instead of 30.
- Give the runner app the Internet permission. Without it the kernel refuses an app every
  INET socket, as a probe of what an app may do on the lab showed, and a third of a kernel's
  attack surface needs sockets; any app is granted the permission for the asking. The prompts
  say that an app has no permission but the Internet.
- Let agents revise the knowledge through a tool that takes a hash and a diff: the revision
  is applied only while the document still has the hash the agent read, so that two agents
  revising one document cannot lose each other's work. The user asked for this for the
  evaluator, which may now correct a document of the knowledge that an exploit showed to be
  wrong, and for what agents learn about a device. The check and the write are one step,
  under a lock of the operating system that every writer takes in whatever process; a daemon
  was considered and not built. The tools are `read` and `revise` of an MCP server of
  lpexpert's, `python -I lpexpert/knowledge.py`, given to every agent of a round with the
  areas it may write.
- Move the knowledge into the repository, as `knowledge/`: the exploit college, now
  `knowledge/exploit/`, and `knowledge/devices/<release>/` for what agents learn about a
  device. The user wants it to keep growing, as what the project is for, and in git; it was
  under `<data_dir>`, ignored. `lpexpert.knowledge.Knowledge` lends a copy to every agent and
  publishes an evaluator's new document with a line in the index, made of its title and first
  paragraph. A device is named by its GKI release tag.
- End a run as the shell user when the exploit has ended, and not when everything it left
  behind has. adbd answers a command only once nothing holds what the command was given, and
  a child that the exploit left behind held its stdin: on the lab such a run never came back
  and ran into the limit of 300 s. The exploit gets no stdin now, the script waits for the
  note of its end, and what is left of its session is killed when root collects. Two tests
  run the two scripts under a shell of the host, with a shell script for the exploit.
- Send no agent to a public exploit of the CVE it works on. The first round had searched the
  CVE's id with `exploit`, and every agent could read a proof of concept so long as it copied
  none; the user wants the agents to have general knowledge, not the answer. The college now
  starts with eleven documents written by hand from four public Android exploits, general
  only, with an index; the first round reads it before the tree, and the three prompts say
  that an exploit or a proof of concept of the CVE at hand is left unread. An evaluator's
  document for the college is told so far as the idea goes: no offsets, counts or turns, no
  number of the CVE, no address of the web.
- Let the exploit agent run the exploit as the shell user while it develops, and judge only
  what a run as an app proves. The user asked for it: the exploit is easier to build where
  there is room to look around, and is to be shown to work as an app at the end. A turn ended
  with `{"run": true, "identity": "shell"}` runs it there; the report of the run, `RUNS.md`
  and `INDEX.md` say who ran; the store keeps what the runs of each user proved apart (schema
  6: `shell_runs` and `shell` on `exploit` and on `exploit_round`). The shell user gets
  secrets of its own, and the self-check of a device proves that they are closed to it.
- Say in the two prompts that judge a success that another bug may serve the CVE's, to
  reach it or to get what it needs, as long as the privilege comes from the bug the CVE
  names. The evaluator's question read as if any other bug in the exploit spoiled the
  success, and public work on CVE-2026-43284 reaches its bug through a second CVE.
- Take out of the prompt words that the commit before this left in twice: an edit anchored on
  the end of a bullet replaced it with text that began in the middle of that bullet. The tests
  of a prompt look for what it must say, not for what it says twice.
- Tell the exploit agent what its shell runs and that a refusal speaks of one command.
  A probe of 50 commands found the sandbox letting through what only reads the working
  directory and refusing everything else as a whole; two agents of CVE-2026-43499 took one
  refusal for a closed shell and gave up `grep` and `sed` for their rounds. The example for
  reading the kernel's types is a `grep` now: the `sed` it named is one the sandbox
  refuses.
- Give every agent of a CVE the kernel's types as its compiler laid them out, as
  `lpx/types.h`: `lpexpert.btf` reads the BTF in the kernel's image and lists every
  typedef, struct, union, and enum as C with each member's offset, and the device makes
  the listing once per lab. The agents had the source and counted offsets by hand; the
  reflection on the second round of CVE-2026-43499 found three offsets of `task_struct`
  wrong in the part of the exploit that had never run.
- Make 900 seconds the default turn limit of the exploit stage, the value every real run of
  the rounds was made with; 1800 was never run. In six real rounds the first turn always ran
  into the cut in one long think, and the agent took a minute or two to think again and go
  on, so a cut cost 35 to 800 seconds and a longer limit would not have brought the first run
  sooner.

- Tell the first round of a CVE how to word its searches: with `exploit`, then `github`, and
  again in other words when a query brings back nothing but the databases that repeat the
  description. The first round that searched first wrote that nothing was published for its
  CVE; an evaluator's first query for the same CVE, with `exploit` in it, found a public proof
  of concept on GitHub.

## 2026-12-02

- Say `nothing was kept` on a CVE's page for a round that left nothing, instead of a line
  that ends in a bare dot. The first run of the evaluator on a real agent, with the others
  stood in for, showed it.
- Have the first round of a CVE search the web before it reads the tree and write what it
  finds to `notes/round-1/RESEARCH.md`, which the rounds and the reviewers after it read.
  The exploit agents had the tools and, told to search early, never searched: a two-minute
  probe found on the web a public proof of concept for the first real CVE and write-ups of
  going from `untrusted_app` to root. The prompt also says that the search refuses queries
  sent together, which the probe met four times in five.
- Say in the three prompts what the test bed gives away and that it does not count. Every run
  starts from one snapshot, so the kernel is at the same addresses in every run, and a run's
  report shows the kernel log with the addresses of an oops; the reflection of the second real
  round proposed to take the slide of KASLR from there. An exploit with such an address has
  not got past KASLR by anything an app has and is no success; it may end its work with one
  to show what it does once it has an address, and the evaluator says how far it gets without.
- Tell the exploit agent to search the web early for how bugs like its own were exploited and
  how an app gets a kernel address past KASLR. The first two real rounds had the tools for it
  and never searched, and both ended with no kernel address.
- On a cut, run the exploit only when the agent has changed it since its round began. From
  the second round on `exploit/` holds the last round's exploit, and the first real cut in a
  second round ran it again, for a report nobody had asked for; the agent is told instead
  that `exploit/` held what it found there.
- A run that takes a CVE up again does not evaluate or reflect on a round that the store
  says was already evaluated or reflected on. It did, with a fresh agent each time, whenever
  a run stopped after a review and before the next round was over.
- Give every agent of a CVE the kernel's symbol table, its configuration, and a copy of the
  exploit college as it starts, not only the agent that writes the exploit. A run that took a
  CVE up again at a reflection found the tree as the last run had reset it, with none of them,
  and the reflection wrote that `lpx/` had not been there and that it had guessed from the
  tree's default configuration.
- Tell the exploit agent that an answer still being written when its turn is cut is lost,
  thinking included, and to think a little and then act. In the first real round the agent's
  first answer ran for more than 13 minutes to the cut and left nothing; a fourth of the
  round went with it.
- Say in the log when a turn is cut, and whose: it was the only thing a run did that lpexpert
  did not report, and the line orchlet prints for it reads as a failure.
- Let an exploit run for three minutes instead of one. The emulator is slow enough that a
  race got about a thousand attempts in a minute; the exploit agent of the first real round
  ran out of the minute and said so.
- Leave what init says of untracked processes out of a run's kernel log. The script that ends
  a run kills whatever the exploit left behind and init notes two lines for each; in the first
  real round they were all of the 80 lines the agent got, where a warning of the kernel had to
  show.
- Plan the orchestration of an exploit in rounds, with an evaluator and a reflection, documents
  every agent has to write, a limit on rounds and on restarts, and the exploit college.
- Count the time left after a cut, not before the turn that was cut: a reviewer gone on with
  was told it had the time of the whole step left. `show` says what a run proved in words
  that read for each outcome, and names the ideas added to the college.
- Say in the notes what the exploit stage does as built: the attacker's position, the web,
  the college as every agent reads it and only lpexpert writes, what the sandbox probes
  found for the command of each role, and the lessons of the day.
- Put the exploit agent in an attacker's position, in its prompt: it has what is known
  beforehand (the source, the symbol table, the configuration, the web) and what it can learn
  by running code on the device as an ordinary app, `untrusted_app`, with no permissions, no
  capabilities, and no shell; and it is told to work one step at a time from what an app can
  reach to the secrets. The evaluator judges whether the exploit starts there and gets
  everything itself, the reflection whether the agent established what an app can reach or
  only assumed it.
- Put the kernel tree back after every CVE: the agent that writes has a shell, and the tree
  is shared by every CVE of a release, so what its commands did to the tree was left for the
  next CVE to read. The tree is checked out again, clean, after each one.
- Give the evaluator and the reflection no shell: the sandbox of the CLI lets a few commands
  through without a rule, a shell redirect among them, so a reviewer with a shell could have
  written where its rules let no file tool write, the exploit included. They read with the
  file tools and write under `notes/` only.
- Let the agents of the exploit stage search the web: they get the CLI's `WebSearch` and
  `WebFetch` with the rule that lets them through, since a person would read about the bug
  and its subsystem before writing an exploit. The prompts forbid copying an exploit someone
  else wrote, ask the account to name what it read, and have the evaluator judge whether the
  exploit is the agent's own work. The agents that triage and assess keep no web tools;
  `[claude] tools` and `allowed_tools` can give them any.
- Give the evaluators the exploit college, `<data_dir>/exp-college`: one markdown document to
  a general, reusable way of exploiting ACK kernels, created when it does not exist. Every
  agent gets a copy to read. An evaluator that believes a success writes an idea the college
  does not hold under the round's notes and names it; lpexpert checks that every named
  document is written, keeps an idea whose name is taken under the next free name, and puts
  the documents into the college itself, so that no agent writes there. The ideas of an
  exploit that did not succeed are not the college's.
- Take up where a stopped run left a CVE: a round that had its last word is not made again,
  its exploit and documents are put back into the worktree from the materials, and the CVE
  goes on from the first step that is missing; a round that was cut short is started again,
  and the start counts against `attempts`, so that a run that keeps stopping cannot get
  past the limit. A CVE that fails before any round is kept gets its `INDEX.md` too.
- Start a step again from scratch when its agent fails: when an agent's CLI exits on an
  error the step begins again in a new session, with the worktree put back to where the step
  began (the exploit as the round before left it, and no half-written document), at most
  `attempts` times; then the CVE is `failed` and its record says which agent failed and how.
  An exploit agent that keeps answering with something other than the object asked for ends
  only its round: what its runs proved still counts.
- Keep what every round left with the materials and gather it on one page:
  `exploits/<CVE>/<branch>/round-N/` gets the exploit's files and the round's documents as
  each step of the round ends, `exploit/` the files as the last round left them, and
  `INDEX.md`, written by lpexpert, the status, a line per round with what the agent claimed
  and what the device proved, and a link to every document.
- Ask an agent for what it ended without: a last word that comes without its document gets
  the same session back with a message saying so, up to three times, and so does a message
  that is not the JSON object. An exploit agent whose time ran out without its last word
  gets one turn more for its account and its last word, also when the turn that was to give
  it was cut. After three tellings the round goes on without the document; an agent that
  never ends a turn properly leaves the CVE `failed`, with the reason.
- Take a CVE in rounds, with three agents: one writes the exploit, a second judges whether
  the success it claims is real, a third looks at a failure and says whether another round
  is worth trying. What the device said about every run is written to `notes/round-N/RUNS.md`
  from lpexpert's own records for the reviewers, and every agent writes its analysis into a
  markdown document. The stage ends in `exploited`, `unexploitable`, or `failed`; the store
  keeps what each round came to (schema 5), and `show` prints the rounds. The agent backend
  takes the directories an agent may write in: two for the exploit agent, one for the reviewers.
- Keep what a run came to however busy the exploit kept the device: the first real exploit
  made each poll of the wait take seconds, the wait overran its timeout, and the run's output
  and kernel log were lost while the guest was alive and the exploit still running. The wait
  is counted on the clock; a second script reads what the run left after killing everything
  that runs as the app; the kernel's messages are let on to the kernel's console during a
  run, so a panic leaves its last words in the lab; and the image's steady chatter is left
  out of the kernel log in the report.
- Ask for the next run the same way after a turn that was cut, when nothing has run yet:
  "to run the exploit", not "again".
- Cut a turn of the agent that does not end: in the first real exploit batch one turn ran
  for the whole hour of its attempt, thinking for 20 minutes at a stretch, and wrote nothing,
  and a retry ran a second hour from scratch. A turn now gets at most `turn` seconds (30);
  when it is cut, what is in `exploit/` is run and the next turn goes on in the same
  session. A try that runs out of time is not tried again, and the first prompt says how
  long the attempt is.
- Leave a branch alone when a named CVE was never affected by it: `lpexpert exploit --cve`
  stopped on the first such branch, and the branches after it, which had attempts to make,
  were never reached. What a run will do is settled before the first device boots.
- Turn off the memory the CLI keeps for its agents: one directory for every worktree of the
  kernel repository, so what an agent of one branch noted would have reached the agents of
  every branch after it, those that judge the LPE potential included.
- Say how to get the LPE assessment that a named CVE lacks: `lpexpert analyze --cve ID`.
- Let orchlet fingerprint what the exploit flow is given: a device holds an emulator, a
  hub, and a lock, none of which can be pickled, which ended the first real exploit run
  before its first attempt. A device is compared by what it is made of.
- Keep what an exploit printed before it died: its stdout is a pipe and C libraries buffer
  it, so lpexpert links a line-buffered stdout into every exploit; and keep no more than 64
  KiB of it.
- Run Android on a GKI release in QEMU and judge an exploit as a device, with `lpexpert
  exploit`: the official image of the last affected release boots from cold once (5 minutes),
  is checked that its two secrets hold, and is saved as a snapshot that every run starts from
  (15 to 64 seconds). The sensors HAL gets its host side, which feeds it only once it has
  asked.
- Splice a GKI release into a Cuttlefish image without compiling anything: the release's
  kernel and modules, its `boot.img` signed with Cuttlefish's key, and the rest Cuttlefish's.
- Build the disk of a device: the partitions Cuttlefish names, each one image, 1.9 GB on disk.
- Unpack the archives of Google's repository in one module, `archives`, for the SDK, the NDK,
  and a Cuttlefish build.
- Restore the `[exploit]` settings to the configuration file: the commit that added
  `lpe_timeout` dropped them by mistake.
- Give an LPE assessment a timeout of its own (`lpe_timeout`, 40 minutes): one took from 10 to
  27 minutes where a triage takes under one, and one was lost at 15.
- Ask the page of a build's artifact up to three times: the site answers 503 for a moment now
  and then, which left a release without a device.
- Link the exploit with bionic through the Android NDK, fetched and checked like the SDK:
  a binary linked with glibc dies at once as an app, at the `rseq` its start calls for.
- Probe the sandbox for the agent that has the file tools: a bare `Write` rule let it write
  on the host, so the rule names the working directory; an assignment in front of a command
  takes it out of the allowlist; `.git` can be neither written nor redirected to a fake git
  directory.
- Try an exploit for every CVE whose LPE potential asks for one, on the last affected
  release: an agent writes it and asks for a run at the end of a turn, and lpexpert alone
  compiles it, runs it on a device, decides what it proved from two secrets the device holds,
  and answers in the same conversation. The agent gets no program to run and may write only
  in its working directory.
- Show an exploit's outcome in `report`, next to the LPE potential, and in `show`.
- Keep what became of an exploit for a CVE on a branch: the release it was tried on, the most
  a run proved, the runs it took, and where its source is.
- Plan the rest before building it: judge whether a branch was ever affected and name its
  last affected release, run the exploit against the official image of that release in
  QEMU, and take the Android image from public prebuilt parts instead of building it.
- Read Google's GKI release lists on `update` and keep the releases of each configured branch
  in the database; stop when a listed tag is not in the clone at the commit the list names.
  The site served the list as JSON in the morning and as the page that shows it an hour
  later, so both shapes are read.
- Judge a branch release by release. A CVE is judged on the release before the first one that
  carries the whole fix, or on the newest one; a judgment that a release is not affected is
  checked against every older release. The verdict names the revision it was made on, the last
  affected release, and the first fixed one, and what an agent decided about a release is kept
  so that it holds wherever the code, the listed commits, and the cited configuration are the
  same. The agents of a branch work on one release at a time in the branch's worktree.
- Report the releases a verdict is about: a branch's column names the last affected release
  next to the LPE potential, and the release the fix is in when the branch is not affected;
  `show` names the release of each verdict, each judgment, and each assessment.
- Probe the agent sandbox again now that the host has passwordless sudo: `sudo` is refused
  however it is reached, a file outside the working directory is not there to be read, and a
  write to one does not reach the host.
- Plan the device and the exploit stage: what is spliced from which public build, how the
  guest is booted and snapshotted, how an exploit runs as an app, and how the harness decides
  whether it proved privilege.
- Fetch the artifacts of an official GKI build: the page of an artifact says where it is, a
  failed download leaves nothing behind, and a file that is there is not fetched again.
- Add the runner app: an APK with no permissions that starts the exploit shipped as its
  native library and keeps what it prints. The Android SDK it needs is fetched from
  Google and checked against the repository's SHA-1.

## 2026-12-01

- Tell low and none apart by what a local attacker with more access than an app would gain;
  the two definitions overlapped, and one CVE was rated either way between runs.
- Quote the GKI configuration in the agent prompts: an agent looks a symbol up instead of
  reading the file, and nothing is built in a worktree.
- Record what a verdict and an LPE assessment cost, and what a first pass adds up to.
- Report one line per CVE with a column per branch, which shows its LPE potential or why the
  branch is not affected; list uncertain verdicts too.
- Take up an affected verdict that lost its LPE assessment on the next run, before new work.
- Keep an agent session on disk only on request: each is about half a megabyte.
- Add the command line: `update`, `analyze`, `report`, and `show`, with rich logging and a
  usage tally per branch.
- Triage with the history first and with agents for the rest; assess LPE on affected
  branches; let a verdict hold for branches with the same code and cited configuration.
- Keep an ACK clone with a worktree per branch, and index which commits are backports of
  which; frozen branches take fixes as cherry-picks under their own hashes.
- Load CVE announcements from a mirror of the lore archive; only new commits are read.
- Store CVE records, verdicts, and LPE assessments in one SQLite database.
- The Claude backend's sandbox check no longer waits for the caller's stdin.
- Load `lpexpert.toml` into validated settings; the shipped file records the defaults.
- Added `ClaudeBackend`: the headless Claude Code CLI as an orchlet backend, sandboxed by
  default and checked before it is used.
- Set up the project: hatchling packaging with a src layout, Python 3.14 venv workflow,
  ruff, Pyright strict, pre-commit hooks.
- Declared `orchlet` (local checkout) and `rich` as dependencies.
- Added the docs: architecture, implementation notes, lessons.
