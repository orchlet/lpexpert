# Lessons

- A test run hung for minutes: the harness had handed the command an open socket as stdin,
  and a probe that read it to the end never returned. Give every subprocess that takes no
  input `stdin=DEVNULL`, and redirect stdin when running tests.
- A validated-looking config loader accepted everything: `TypeAdapter(Annotated[Dataclass,
  ConfigDict(extra="forbid")])` type-checks, but pydantic 2.14 neither applies the config
  to plain dataclasses nor accepts dicts for them in strict mode. A test with a misspelled
  key caught it; `BaseModel` with `model_config` is the form that works.
- A "read-only" Bash allowlist was not read-only: Claude Code matches command prefixes, so
  `git log --output=<file>` wrote files and `git grep --open-files-in-pager=<cmd>` ran
  commands while every rule said read-only. Probe a security property from inside the agent,
  with an attack-shaped command, before relying on it.
- `! <command>` inside a Claude Code session has no TTY, so `sudo` cannot ask for a password
  and nothing happens. Ask for it to be run in a real terminal instead.
- `Import "orchlet" could not be resolved` from the Pyright CLI although `.venv` is
  correct: the CLI resolves imports through `python3` on `PATH`, not through the
  interpreter that launched it. Activate the venv first, or pass `--pythonpath`.
- A git command without a repository runs in whatever directory the process has, which for
  lpexpert is its own checkout: `git remote add origin <url>` meant for a fresh clone went
  to the project's repository and failed only because that one already had an `origin`. A
  test that starts from nothing caught it. Give every git call its repository, through
  `lpexpert.git`.
- A rule that sounds right can be too loose on real data: "a commit of the branch names X,
  so the branch carries X" made a `Fixes:` tag count as a fix, and would have re-run the
  agent for every affected CVE at each start. State a rule by what it must guarantee, then
  write the test for the case where the loose reading breaks that.
- A real run on code Pyright has not passed is a wasted run. It had already reported the
  `UnboundLocalError` (a local named after a module-level function) that killed the first
  four agent tasks. Run the checks before spending agents, not after.
- orchlet compares what a flow or a task receives by fingerprinting it, so a flow may only
  receive data. Handing it the agent definitions aborted the runtime; the definitions are
  built inside the flow from the backend and the settings instead.
- An option that names things narrows. `--cve ID` added the CVE to everything that was open
  instead of analyzing it alone, and queued ten thousand agent runs; it was stopped after
  42 seconds.
- Measure one real agent run before building around it. The first prompt made a CVE in a
  driver the tree does not have take 24 to 27 tool calls, and at that rate the first pass
  was out of reach. Facts that are known before the agent starts are cheaper than any
  instruction to be thorough.
- A rich table cell parses square brackets as markup, and a CVE summary is full of them:
  `[with brackets]` vanished from the report. Hand the cell a `Text`.
- Python's `re` accepts only fixed-width look-behind, also when each alternative has its
  own fixed width; put the alternation in a normal group.
- An agent's effort comes from the user's Claude Code settings, not from the code that runs
  it: the same prompt thought for nine minutes at `xhigh` and three at `medium`, and reached
  a shallower conclusion. Measure a prompt at the effort that will be in force, and name the
  effort with every cost figure.
- SQL in a string is unchecked until it runs: a column named `commit` made every statement
  on its table fail, and neither the type checker nor the linter saw it. The test that
  opens the store did.
- A site can change the shape of what it serves within hours: the GKI release list came as
  JSON in the morning and wrapped in its page later, with the same URL and status. Find the
  data by what marks it, and keep a sample of each shape in a test.
- A walk multiplies a lookup. Where a commit lands was worked out again for every release of
  every CVE, two million queries, with an uncached `git show` at each step; 300 CVEs looked
  instant in a profile and 20,000 crawled for minutes. Profile at the full size before trusting
  a loop, and cache what it asks for again and again.
- `set - dict.keys()` builds a set of every key first. With 110,000 cached spellings that cost
  more than the lookup itself; test membership element by element.
- A module rewritten in one go lost two details a diff would have shown, a table alias and the
  default of `min()`, and the tests caught both. Run them after each rewrite, not after the
  batch.
- `pkill -f` ended the shell that ran it, twice: the pattern was in that shell's own command
  line. Kill by the pid a program has written down.
- Two definitions that both fit make a rating wander between runs. "Reachable by privileged
  code only" sat under none while "only with access an app lacks" sat under low, so one CVE
  came out either way; separate ratings by one question at a time.
- A rule without a directory is the whole disk. `Write` in the allowlist let an agent create
  a file anywhere its user could, on the host: the file tools are not sandboxed, only Bash
  is. Name the directory in the rule (`Write(//<dir>/**)`), and probe each new tool from
  inside the agent before the first real run.
- A script an agent may run is a program it can replace, and a compiler is a program runner
  (`-fplugin`, `-wrapper`, `-specs`). Neither belongs in a sandbox that shares a user with
  the host. Let the agent create files and have the harness act on them.
- A file to poll needs a wait, and the CLI blocks a standalone `sleep` past a few seconds.
  A conversation of turns, each ending in a request, needed nothing the backend did not
  already have.
- A pointer the agent can rewrite is configuration it controls. The `.git` file of a linked
  worktree names the git directory, and the configuration there can make `git diff` run a
  program. Walk the attack through by hand first: it showed what the probes had to aim at,
  and that two layers, the sandbox and the file tools, each refuse `.git`.
- `session=None` handed to orchlet is not "no session": an agent definition then fails with
  "requires a session policy". The default is `FreshSession()`, and a later turn passes
  `FixedSession(id)`.
- Run a hello world through the whole path before building the rest of it. The first exploit,
  a static glibc binary, died at once as an app: the seccomp filter of an app kills it at the
  `rseq` its start calls for. A probe that printed each syscall before making it named the
  one in a single run.
- A host side that only writes never sees what its guest sends back. The sensors HAL
  deadlocked and a boot hung every third time: the hub had fed its port from the moment the
  emulator started, the port was a terminal in cooked mode until the HAL made it raw, and
  the terminal ate bytes of what waited. The echo of the cooked terminal sat in the socket's
  send queue, unread because nothing read it. Read both directions, and give a guest nothing
  before it asks.
- Check the first contact, not only the steady state. `connect` began with `adb disconnect`,
  which fails when there is nothing to disconnect; by hand every session had connected
  first, so the device came up whenever it was watched and never unattended. A step that
  makes a state clean must find it clean already.
- An oracle is only as good as its test on the image. A file of the app's own under
  `/data/local/tmp` stood for "outside the app's domain", and the app read it; of thirty
  file types tried there, one was closed to `untrusted_app` and open to `shell`. The first
  boot of a release now runs a probe that must fail to read both secrets, and a root shell
  cannot `runcon` its way into an app to check more.
- A step that sits minutes into a boot costs minutes a try. On a failure keep the subject
  alive and take code to run against it from a file: what had taken a reboot apiece took
  seconds, and the same session finished the steps after the one that failed.
- A template with `%` of its own is no format string, and a string that becomes source is
  still a string. A C template with `printf("%s")` in it broke `%`-formatting; a newline
  inside a Python string split a Java literal. Fill templates with `replace`, and compile
  whatever is generated before the device does.
- Two drivers on one port, one lab: the second emulator could not bind the adb port and said
  so at once, which is right. But start the next attempt only once the last is gone, and keep
  the PID of every chain started in the background.
- To cut one block out of a file, cut that block, not everything after an anchor. A commit
  staged from "the file up to this line" dropped a section that lay after the one it meant
  to leave out. Check every intermediate version with `git show` against the file it came
  from before going on, and repair by a new commit.
- A stand-in that is easier to handle than the real thing hides what a framework needs. The
  fake device, a bag of lists, went through orchlet's fingerprint of flow inputs; the real
  one holds a lock and could not be pickled, and the first real run died before its first
  attempt. Fingerprint a real object once in a test, and run the whole command once.
- A backend adds context of its own, and some of it crosses sessions. The CLI keeps a memory
  directory per repository, shared by every worktree, and loads it into each fresh session:
  an agent that noted something about one CVE would have handed it to the agents of every
  other. That a flag (`--bare`) turns it off was read as if it were in force. Put a marker
  into everything a backend may load, and ask a fresh agent for it.
- A retry is not harmless because it is a policy. The retry of a turn that ran out of time
  started the same turn again from scratch, for the same hour, so `timeout` meant two hours
  and two agents' work. Retry only what a retry can mend, and give a try no more time than
  is left.
- An option that narrows must not fail where it does not apply. `--cve` stopped with an
  assertion on the first branch the CVE had never been affected by, and the branches after
  it were never reached. Settle everything a run will do before it starts any of it.
- An agent that is not told its time spends all of it. Told to establish what an app can
  reach, one turn read and thought for an hour, up to 85k tokens in a single answer, and
  wrote no file. Say how long the attempt is, and let the harness end a turn itself.
- The newest file is not the one being watched. A retry had started a second session, and
  an hour of it was read as the continuation of the first. Follow a run by its events, and
  know how many tries a task has had before reading its transcript.
- A loop that counts its turns is not bounded in time. Under a busy exploit each poll of the
  wait took seconds, sixty of them overran the host's timeout, and the run's output and kernel
  log were lost while the guest was alive. Count time on the clock, read what a run left in a
  step of its own, and say what failed: "the guest went away" was adb gone offline.
- Verify a failure path with the failure. "The guest went away, its console ends with:" had
  never seen a guest go away: the console it read was the serial shell's, which carries no
  kernel message, and the first real report ended with nothing at all.
- A rule that scopes one tool does not scope the others. A reviewer's file tools were limited
  to one directory, and its shell let it write anywhere in the worktree without any rule: the
  CLI classes a command as harmless without seeing its redirect, and the sandbox lets a write
  into the working directory through. Give an agent no tool it has no use for, and probe the
  command of each role as the code builds it, not one built by hand.
- A probe launched by hand is not the probe of the code. One run without the working
  directory the backend sets asked for writes outside the rules, and they were refused: it
  read as the rules failing for two probes. Build the command with the code and run that.
- The end of a path is where a test starts from nothing. The page that gathers a CVE's
  materials was written for a CVE that had rounds; the first to fail before any round had no
  directory for it, and only a test that began from what a stopped run leaves found it.
- A cut that is only a cut. A turn that ran out of time was the end of a round with nothing
  said; the turn asked for its last word and was cut in the middle of writing it. When the
  time of a step is up, give the agent the turn that was meant to end it.
- Read what an agent was given, not only what it did. The exploit of the first real round
  left processes behind, the script that ends a run kills them, and init notes two lines for
  each: they were all of the 80 lines of kernel log the agent got, where the one warning that
  proved the race won had to show, and the agent spent a run on finding that out. A report is
  part of the harness: after a real run, read it as the agent got it.
- A stand-in that reads nothing of what it is given cannot show that it was given nothing.
  The tests of a run that takes a CVE up again had the stand-in reviewer look only at what
  the round had left, and the first real one handed the reflection a tree without the symbol
  table and the configuration: the reflection wrote that it had had to guess. Have a stand-in
  read everything the prompt promises.
- Stopping inside a step is one case; stopping after one is another. The tests of a run that
  takes a CVE up again all stopped inside an evaluation or a reflection, so none showed that
  a round already reviewed was reviewed again, at the price of a fresh agent each time. For a
  path that resumes, name every place a run can stop and test each.
- The first round is not like the rest. "On a cut, run what is in `exploit/`" was written for
  a first round, where the directory is empty until the agent writes in it; from the second
  round on it holds the last round's exploit, and the first real cut in a second round ran
  that one for a report nobody had asked for. For anything that happens in every round, ask
  what it meets in the second, and after a run that went well: the same rule ran the exploit
  again for every cut after the first, since it compared with the round's beginning and not
  with the turn's.
- Say what a test bed gives away before an agent finds it. Every run restored one snapshot, so
  KASLR's slide never changed, and the kernel log of a report printed addresses: the second
  real reflection put the two together and proposed an exploit with the slide written into it.
  An oracle that looks for a secret cannot see where the exploit's knowledge came from; the
  rule and the agent that judges have to.
- A tool an agent has is not a tool an agent uses. Three rounds had `WebSearch` and, told to
  search early in the third, never called it once, and each ended where the tree ends; a
  two-minute probe found on the web what they lacked. Put what has to come first first, as
  the first thing the prompt asks; and try the tool the way an agent will: five queries sent
  at once had four refused.
- Knowledge that an agent has to dig out of its materials is time spent and errors
  made. The exploit agents had the kernel's source and its configuration and counted
  struct offsets by hand; the reflection on the second round of CVE-2026-43499 found three
  offsets of `task_struct` wrong, in the part of the exploit that had never run. The kernel
  says its layouts itself, in the BTF its image carries. Before a long run, ask what the
  prompt makes the agent derive, and whether something on disk already says it.
- Text with braces of its own is no format string either. A `sed` address in a prompt
  template raised `KeyError: '/,/^'` at the first turn, and 43 tests failed at once. In a
  template filled with `format`, double every brace of the literal text.
- The example a prompt gives is a command the agent will run: run it first as the agent
  will. The prompt told the agent to print a type with a `sed` addressed by a regular
  expression, which the sandbox refuses; a probe of 50 commands through the backend's own
  command showed it, and that two agents had read a refusal as the end of their shell.
- A prompt that has an agent look up what is published about the task it is tested on hands
  over the answer, whatever it says of copying: reading a solution is having it. Keep what is
  general in knowledge written by hand from public work, check its kernel facts against the
  tree, and keep the solutions of the tasks out of every prompt and document an agent reads.
- A shared document needs its check and its write in one step. To read a hash and to write
  later is to lose whatever was written in between, however carefully the hash is compared: a
  lock of the operating system, held from the comparison to the rename, makes the two one
  step across every process, and the hash tells the loser that it lost. A daemon would have
  serialized the same requests at the price of a process to start, to watch and to lose.
- A Python in isolated mode finds the package that is installed, not the one under test: the
  editable installation points at one checkout, so a module added in a worktree was not there,
  and a server of the project's failed to start. Run a server as the file it is when it needs
  nothing else of the package.
- A sandbox measured for one shell is not measured for a freer one. With a shell that ran
  only what read the working directory, every probe passed; the same sandbox with a shell
  that refuses nothing listed `/tmp`, read-only, where the runs keep their scratch: the notes
  of earlier rounds and the public exploits the user had sent. A rule on a command hides
  nothing and is paid by the agent, who reads one refusal as the end of its shell. Measure
  again for every freedom an agent gains, and keep whatever an agent must not read out of
  every place its shell can reach.
- A stand-in that takes anything shows nothing about what it is given. The device of the tests
  asserted that it got an ELF file and got one for both users, since the packager of the tests
  copies the binary; the real packager makes an APK, which the first rerun handed to the shell
  user twice, and `ENOEXEC` was the result on the device alone. Give a stand-in the shape of
  what it is given, and run each new road once on the real thing before a long run takes it.
- A limit meant for a hang was set from the time of one answer, and it bounds a turn of many
  answers. "An hour lets a slow answer land and meets only a turn that is hung" was written
  without counting the cuts, and six of the 47 turns of the next round were cut, each on a
  request in flight. Count what a limit cuts on the run that follows, and compare it with the
  longest passage that ended by itself.
- A limit outside the system is a limit of the system. The script that launches a run had a
  limit of 18 hours, from the days when a CVE took four; with no time budget a round ran 18
  hours, the limit killed the run with the round open, the process of the agent was left
  behind, and 18 hours of work stood in a tree that the next run would have cleaned. When a
  budget is taken out of the configuration, look for the one the launcher still has.
- What a run leaves is not what the next run finds. Every path that takes a CVE up again was
  tested with a round that had ended, or with the tree as a run had cleaned it, and with the
  tree as it stands: the next run checks the kernel out first, which removes everything the
  agents left in it. Keep what must survive with the materials as the round goes, and read
  what a run does before its first agent before relying on the tree.
- A test that fails now and then is a bug with a clock in it. The commits of the fixture
  were made at the time of the test, so that their hashes differed in every run, and once in
  180 the follow-up was abbreviated to digits alone, which the index dropped as a number. Date
  what a test makes, so that a failure by luck becomes a failure every time, and look for the
  property that the data of the rare run has.
- The host is part of the test bed. A guest thread under TCG is held off its cpu thousands of
  times a second, and a race that needs a hold is won by them: loops of the suite ran on the
  host while an agent measured its race and wrote what it saw into the knowledge of the
  device. Keep the host quiet while a run measures or races, and read what a run measured
  with the load of the host at the time in mind.
- A premise about another program is tested the day it is written. "A session whose CLI
  exited on an error cannot be gone on with" stood in the code from the first version, and
  the first round taken up again, forty rounds later, went on in a session whose turn had
  been killed. The round of CVE-2026-64560 on android17 then lost the row of what its runs
  had proved to one failed turn, which asking again in the session would have survived.
- A process is found by what it is. The script that stops a run took the first child of the
  first child of the launcher; when the order of the children changed, the interrupt went to
  the CLI of the agent instead of lpexpert, and the run went on with a new agent. Look the
  process up by its command line, and say which one was signalled.
- A road is driven on the real thing before it is trusted. The toolchain in use was unpacked by
  another tool when it was first needed, and the unpacker of the project met the real archive
  for the first time on 2026-12-05: it had written the name of a link's target where the link
  belongs, so a toolchain fetched into an empty directory could compile nothing. Fetch into an
  empty directory, build a lab from nothing, take a clone fresh: each road once, by the code
  that will take it.
- What is slow is measured before it is read. "TCG is slow" stood for the cause, and a QEMU
  built for release was tried and gained nothing. The cause was found by measuring what holds a
  thread at one, two, four and seven busy cpus: the translation costs the same 2 to 3 ns a turn
  at every count, and what grew with the count was the big lock, taken for every read of the
  counter. Measure at several loads first; what grows with the count of threads is a lock, and
  what does not is the work itself.
- A check shows that it ran. The check of the time of the guest was content with a line of zero
  violations. A clock that jumps ahead ends every loop of the program at once, and nothing is
  violated: the check now asks the clock of the guest how long the program ran and the clock of
  the host how long the call took.
- A crash of a test is read before the device is blamed. Five runs of the time check in six
  ended in a fault on an emulator, and the fault was a 1.6 MB array on the stack of a thread,
  which is under 1 MiB; the address of the fault, read with `llvm-addr2line`, named the
  function. Resolve where a test crashed before looking for the fault in what it tests.
- A benchmark measures itself first. The compiler turned a loop into a sum and ran nothing;
  threads that added to one counter measured the cache lines of the host, eight times slower
  than the guest; the first 40 seconds after a snapshot is restored are Android's own work; a
  thread that was never created left the test waiting for good. One thread counts for itself
  alone, what the loops read is volatile, and the guest settles before anything is measured.
- A copy of a build is not the build. A copy of the directory QEMU was built in failed on
  `efi-virtio.rom`, which lies in `qemu-bundle` beside the binary, and a cold boot failed
  without `qemu-img`. Copy a build whole, or link beside the copy what it looks up.
- "What a run showed about the device, with the run that showed it" was read as it sounds:
  the agents kept the run numbers, and with them the steps of their own exploit, in the
  device documents; in the exploit documents a section "This exploit as the example" told
  how one bug was taken to the secrets. The knowledge then held the answers of the CVEs that
  were to be run again. A rule for what goes into shared text has to say where the line is
  with an example of each side, and the few parts that need no judgement are checked where
  the text is written.
- A pattern is tested against what is left after the cleaning it was written for. The gate of
  the knowledge refused `run 7` and `Round 2`, and the documents cleaned by hand the day
  before still said "won in 3 of 4 runs", "over the run", "of one run": a number before the
  word, which the pattern did not see. A sweep made for the rule, not for the pattern, found
  fifty-seven lines in eighteen documents. After a cleaning by hand, search for the rule's own
  words once more with a wider net than the check.
- A daemon is three locks and a table before it is a loop. The queue is the truth, a lock
  says who lives, and every change of a task's state is made on the state it is made from:
  the command that hands in, the daemon and the process of a task each write their own states
  and never overwrite another's. The exit of the daemon and the hand-in of a task are the one
  pair that has to be under one lock, or a task is handed in just as the daemon finds nothing
  to do.
- A stand-in has to take the time it is given. The fake of a task's process answered a wait
  of the grace at once, and the test that a process deaf to the interrupt is killed after the
  grace passed in nine milliseconds; the fake slept for the time it was asked to wait, and
  the rest of the daemon's timing was tried for what it was.
- The next change of a window of the day has to lie in the future. Asked at six in the
  evening when the quiet hours change next, the code answered with two in the afternoon of
  the same day, a moment past: a task started after the hours would have been interrupted at
  once and taken again, for ever. And a task that starts while the hours hold already is
  interrupted at once, for the daemon looked a moment before. Both were found by a clock of
  the test that stepped on the boundary.
- A time with an offset does not compare with one without: the hours of the day of the quiet
  hours are kept with their offset, and the clock they are compared with is moved to it, not
  stripped of it. In a test module, a name from `datetime` is not the module `time`.
- A lock taken in a test and never let go hangs the next test that takes it, with a single
  thread asleep and nothing in the log: the test run stood for ten minutes. Let a lock go in
  the test that takes it, and end a test with what it may have left: its tasks stopped, its
  daemons gone.
- `limit` is a word of SQL: a column so named is a syntax error wherever it is named.
- The agents of a run and the agents of whoever watches it share one account, and the
  account's rate limit. Six agents of the session that watches, started at once while the
  agent of a run worked, brought HTTP 429 on the first of them. Few agents at a time on one
  token, and none that the run does not need.
- What is only on disk is one reboot from gone. The worktree and the staging were under
  `/tmp`, the host of the virtual machine rebooted, and the boot emptied `/tmp`: hours of work
  that was not committed were rebuilt from the transcripts of the agents, which record every
  call they made. Keep the worktree and the scratch under the home directory, and commit to
  the branch as each step lands.
- A task is what a command would have done, and the configuration file the command was given
  is part of it: a daemon that had started every task under its own configuration would have
  run the work handed in through a second file of the same data directory under the first.
  Found the day before the first real use, when two such files were about to be used.
- A commit hook exports `GIT_INDEX_FILE`, the index of the commit being made. A dependency
  taken by git and installed by the hook (pre-commit builds the environment of pyright, and
  pip clones the dependency) inherits it: the checkout of the clone wrote the dependency's
  index over the index of the worktree, and the commit failed on objects that were not there.
  Nothing else was touched: the index was rebuilt from the last commit. A dependency that is
  not on PyPI is named by the archive of its commit.
- Two official builds of two series are not made to run together, and what stops them is
  not the module ABI alone. Userspace asks the kernel for a feature by name (here libcutils
  looks for the SELinux policy capability `memfd_class`) and, told no, takes a path that the
  policy no longer allows: system_server opened the ashmem device and was refused. Try the
  mix once permissive to see whether anything else stops it, then keep each image with its
  series.
