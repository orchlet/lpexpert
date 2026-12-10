# Implementation notes

Implementation details that `arch.md` does not cover. Newest section first.

## The queue and the daemon

Built on 2026-12-09 after the plan written that day, on what the user asked for: work handed
in while other work runs waits in a queue that a daemon works through, so that nothing waits
for a command to end; the daemon may exit when the work is done, and keeps receiving tasks
while some are left; handing out work sees to it that a daemon lives and starts one when none
does. `lpexpert.daemon` holds it.

- **A task** is what one command would have done: the stage (`analyze` or `exploit`), its CVEs
  and its limit, with the verbosity and the configuration file of the command that handed it
  in. It is a row of `task` in the store, schema 8.

  | Column | What |
  | --- | --- |
  | `stage`, `cves`, `at_most`, `verbose` | What was handed in; `cves` is JSON, `at_most` is the command's `--limit`, null for none |
  | `config` | The configuration file the task was handed in with, by its absolute path |
  | `state` | `waiting`, `running`, `done`, `failed` or `stopped` |
  | `note`, `code` | How it ended, where that takes words: how many attempts failed, the error, or why its process ended without saying |
  | `log` | Where its output begins in the daemon's log, written at every start of the task |
  | `created_at`, `started_at`, `ended_at` | When |

  `Store.tasks` (`daemon.Tasks`) hands in, takes, ends, stops, pauses and settles. Every
  change of the state is made on the state it is made from, so that two writers never
  overwrite each other: a task is taken from `waiting` alone, ended from `running` alone,
  stopped from `waiting` or `running`, and paused from `running` back to `waiting`. Tasks are
  taken oldest first, so a paused one, which keeps its row, is the first taken again. Work
  handed in again while the same work is unfinished hands in nothing: the task there is
  followed. The same work under another configuration file is other work.
- **Who says a task ended.** Three write the state of a task, and each keeps to its own:
  - the command that hands in: `waiting`, and `stopped` by `lpexpert stop`;
  - the daemon: `running` when it takes a task, `waiting` when it pauses one for the quiet
    hours, and `failed` for a task whose process ended without saying how (killed, crashed,
    or never started because its daemon died);
  - the process of the task (`daemon.perform`): `done` or `failed` when its stage returns or
    raises. It says nothing when it is interrupted, for it cannot know whether it was stopped
    or paused: the daemon says which.
- **The daemon**, `lpexpert daemon`, a command the client alone gives
  (`daemon.Daemon.serve`). It takes `life.lock` without waiting and returns at once when
  another daemon holds it. It takes over from a daemon that died: it waits while
  `runner.lock` is held, since the process of a task may live on, and then ends as `failed`
  every task still said to run. Then, in a loop: see whether a task waits, and exit if none
  does; wait out the quiet hours; take the oldest task that waits; start its process; watch
  it. The daemon is a small loop that starts, watches and interrupts processes: a stage that
  dies takes no daemon with it.
- **The process of a task**, `lpexpert task N` (`cli.run_task`), a command the daemon alone
  gives. It is started under the configuration file of its task, and refuses one handed in
  with another (`daemon.runner`, `cli.run_task`): a daemon started by one configuration runs
  the tasks of every configuration on the same data directory under their own. The daemon's
  own configuration serves for the quiet hours alone. It holds `runner.lock` while it works
  (`daemon.perform`), so that one task runs at a time whatever became of the daemon that
  started it; it waits for the lock when the
  process of a task whose daemon died is still at work. It does what the command did before
  (`cli.worked`): bring the sources up to date, then the stage, in the verbosity the task was
  handed in with; and it prints `N attempts failed; run again to retry them` on a failure.
- **The client** is the command that hands out work: `lpexpert`, `analyze` and `exploit`
  (`cli.handed`). It puts the task in the queue, sees to it that a daemon lives, and follows
  the task (`daemon.follow`): it prints the task's part of the daemon's log, from where the
  output of its last start begins, until the task ends, and exits with 0 for `done`, 1 for
  `failed` and 130 for `stopped`. While the task waits it prints one line saying so. Ctrl-C
  ends the following alone: the task goes on, and the line says how to stop it. At each tick
  it sees to it again that a daemon lives, so that a task is never left waiting for a daemon
  that died.
- **Three locks**, under `<data_dir>/daemon/`, each a file held by `flock` (`daemon.Lock`),
  which dies with the process that holds it, so that nothing has to be cleaned up after a
  crash or a reboot:
  - `life.lock`: the daemon holds it from its start to its end. One daemon at the most, and
    a client tells whether one lives by trying it (`daemon.lives`).
  - `queue.lock`: a client holds it while it hands a task in and looks for a daemon, and the
    daemon while it sees whether a task waits, takes one, and makes sure that none waits
    before it lets its life go. So a task is never handed in just as the daemon finds nothing
    to do: either the daemon sees the task, or the client finds no daemon and starts one.
  - `runner.lock`: the process of a task holds it for its life.
- **Starting the daemon** (`daemon.ensure`, `daemon.detached`). The client that finds none
  runs `python -m lpexpert --config <file> daemon` in a session of its own, so that the end
  of no terminal reaches it, with `daemon/log` for its output and its errors, and waits,
  holding the queue, until the daemon holds its life or dies. One that dies says why in the
  log, and the client prints the end of it (`daemon.DaemonError`).
- **Stopping.** `lpexpert stop`, with ids or with none for every task not ended, marks the
  tasks `stopped` and says which. The daemon looks at its task once a second: one marked
  `stopped` has its process interrupted with SIGINT, as Ctrl-C did when the command ran the
  stage itself, and the daemon waits for the process to end, for three minutes, then kills
  it. A task that runs while no daemon lives is said so: its process was started by a daemon
  that died, and goes on until it ends. The work of a stopped task goes on where it stopped
  when the same work is handed in again: the store keeps the verdicts and the rounds, and a
  round left open is taken up again in the session of its last turn.
- **The quiet hours**, `[daemon] quiet` (`daemon.Quiet`). Two times of day with their offset
  from UTC, the first the hour they begin and the second the hour they end; the first may be
  the later, for hours over midnight. The daemon takes no task while they hold, and a daemon
  with nothing to do exits without waiting for them. A task that runs when they begin is
  interrupted as for a stop, goes back to `waiting`, and is taken again when they end; one
  that starts as they hold already is interrupted at once. The daemon waits in ticks of a
  second, so that a signal to it is noticed at once.
- **The daemon's signals.** SIGINT and SIGTERM set a flag. The daemon then interrupts the
  process of its task as for a stop, marks the task `stopped` saying that the daemon was
  signalled, and exits; the tasks that wait keep waiting for the next daemon.
- **The log**, `<data_dir>/daemon/log`, is appended to by every daemon and, through what they
  inherit, by every process of a task: one history of the work, in order, without colors and
  80 columns wide, as a file is read. The offset of a task is the size of the file when its
  process starts, taken after the daemon flushed its own last lines. Nothing turns it over;
  it is deleted by hand between two daemons.
- **`lpexpert tasks`** says whether a daemon runs, then lists the tasks not ended and the
  last five ended, oldest first: the id, the state, what was handed in, when, and how it
  ended, the first line of the note cut at 80 characters.

## The knowledge in three layers, recorded and reviewed

Built on 2026-12-09 after the plan agreed that day. It replaced the knowledge by device
that there was, `knowledge/devices/<release>/`, which the agents of a CVE wrote themselves
through `revise`. `lpexpert.knowledge` is the door to both tiers: the documents in the
repository and the raw knowledge in the store.

- **The three layers.** `<root>/knowledge/` is part of the repository, in git.

  | Under `knowledge/` | What | Written by |
  | --- | --- | --- |
  | `exploit/<idea>.md` | One general, reusable way of exploiting ACK kernels: the idea, what it needs from a kernel, how to recognize a bug it applies to, its pitfalls | By hand, or by the review |
  | `exploit/index.md` | What each document holds and in which order to read them | By hand; `revise` appends a line when the review makes a document |
  | `kernel/<release>/<subject>.md` | What running code showed about the GKI kernel of one release: its code paths, its configuration, its layout | By hand, or by the review |
  | `android/<image>/<subject>.md` | What running code showed about one Android image: its policy, what it lets a domain read and call, what it ships | The same |
  | `device/<name>/<subject>.md` | What running code showed about one machine: for the emulator, how long things take there, how often a race is won there, what the test bed gives away | The same |

  A release is named by its tag, an image by its target and its build
  (`Device.image`, `aosp_cf_arm64_only_phone-userdebug-15581820`), the machine by
  `[knowledge] device`. `Knowledge.place` refuses every other shape of path: `exploit/`
  holds documents alone, the other three hold a directory to a release, an image or a
  machine, each named as a document is, or with `.` and `_` as well.
- **Which layer a fact belongs to.** A fact is of the kernel when the kernel's code,
  configuration or layout fixes it, so that it would be the same in any Android image on that
  kernel: a code path, an option of the configuration, the offset of a member, an address as
  the symbol table has it. It is of the image when what the image ships or enforces fixes it:
  the policy and what it lets a domain do, the filter of an app, the files and programs it
  has, what runs in its first seconds. It is of the machine when the machine fixes it: a time
  measured on the emulator, how often a race is won there, where the kernel sits in the
  emulator's snapshot, the files the harness plants, what a run costs. A document has one
  layer; the review splits one that mixes them.
- **A fact stays where it was measured.** A fact measured on one release stays in the
  directory of that release. Nothing is copied into the directory of another, since whether
  it holds there is for a run there to say; a release changes little, so the prompt points
  the agent at the others of its branch instead.
- **What was sorted by hand.** The 72 documents of `knowledge/devices/<release>/` were sorted
  into the three layers on 2026-12-09 and 2026-12-10, outside the tool, before the first case
  ran under this design: 89 of the kernel, 21 of the two images and 24 of the emulator. Agents
  of the session that watches, not of a case, did it: each old document was cut by layer, and
  what was not the kernel's was staged outside the repository; the staged facts were merged
  into documents, one image at a time and then the machine, by cutting and pasting the old
  text; the leads of the kernel's documents were polished; what six documents written under
  the old design on the kernel of r32 hold was merged into the image's the same way, which
  made four documents more. Checked
  after each step: every number of a new document is in the staging or was in the old
  document, a lead that points at another layer names the document by its title, and the gate
  refuses nothing. Read by hand: the documents of the images whole, the leads of the other two
  layers, and what the agents could not settle, which the documents say. Changed by hand: the
  limit of processes of an app, which an image's document had for the image's and the kernel
  takes from the memory it counts.
- **What an agent is lent and told.** Every agent finds the whole tree as `knowledge/` in its
  working directory when it starts (`Knowledge.lend`). The section "# The knowledge" of its
  prompt names the four directories of its case and says of each what it holds and whether
  it holds anything yet; of the other directories under `kernel/` it says that they are about
  other releases, mostly of this branch, that what was measured there mostly holds here, and
  that whatever the agent leans on is checked in a run. `Knowledge.tell` takes the tag, the
  image and the machine.
- **The raw knowledge.** An agent at work records, and changes nothing in the knowledge. The
  raw knowledge is in the store (`Store.raw`, `lpexpert.knowledge.Raw`, a connection opened
  per call as the store does): a row per entry in `knowledge_entry`, with who wrote it (the
  role, the CVE, the branch, the round, and the kernel release, the Android image and the
  machine it worked on, which name the three places of the knowledge its facts belong to),
  when, the subject, the text, and the layer its author took it for, which is a hint and the
  review's to decide. It is in the store and not in
  files, because it is to be gone once reviewed: nothing is left to delete. An entry is
  `open` while the agents of its case may still be at work and `queued` once the case's round
  is judged; a pass takes the entries queued when it began, whichever case recorded them, and
  one queued during it waits for the next. After the last word every entry of the pass loses
  its text and keeps its line.
- **The server of an agent at work.** The MCP server `knowledge` is the module's own file,
  started by the CLI in isolated mode as `python -I knowledge.py --store <db> --author
  <file>`. The author file, `<data_dir>/review/<branch>.json`, is written before every agent
  that starts and read by the server at every call: the role, the CVE, the branch, the round,
  and the release, the image and the machine. Its tools (`claude.recording` gives them to the CLI):
  - `read(path)`: a document as it is, with the hash of its content.
  - `record(subject, text, layer)`: a new entry of the case.
  - `revise(hash, diff)`: a proposal. The diff is placed against the document as it is, and
    is refused when its lines are not found or the hash is stale, as a revision was. What it
    comes to is kept as an entry with the document, the hash and the diff. The document is
    not changed, and `new` as the hash is refused: what the knowledge lacks is an entry.
  - `entries()`: the entries of the case, the three roles' alike, with the subject, the
    author, the state and the review's note where there is one; `entry(id)`: one in full, a
    proposal with its diff and what it comes to.
  - `amend(id, text)`: a new text for an entry of the case. Who amended it, when, and the
    diff from the text before are kept beside it.
  A call that names the entry of another case is refused, on another branch of the same CVE
  too. The boundary is the tool's: the store and the materials of every case lie in the
  directories above the working directory, which the sandbox shows to the shell of the agent
  that writes; there the rule of the prompt holds, as it holds for the exploit of another
  CVE.
- **The review.** One agent for the whole project. `lpexpert.exploit.Reviewing` holds what a
  pass needs, and one is built for a run: the backend works in the desk, `<data_dir>/review/`,
  with the materials and the kernel trees lent to it read-only; it has no shell and it has
  the web. Its server is the same file with `--review` (`claude.curating`): `read`, `revise`,
  `remove`, `entry`, for every case; `revise` writes the knowledge there and nowhere else,
  and `remove` takes a document out, with its line of the index, the index itself excepted.
  - **When a pass runs.** After a round that goes on to another, and once when the case's work
    is judged, whether by a success, by a reflection that sees no way or by the starts used
    up. The open entries of the case are put in the queue right before, since no agent of the
    case is at work then. When the work of a run runs out, the review looks again and takes
    nothing from the queue: what waits there is for the next run.
  - **One at a time.** The process holds `flock` on the desk from the first look to the last
    word's being taken down. Its state is in the store and its lock is on a directory, so it
    runs the same in whatever process starts it.
  - **Its session.** `knowledge_review` has a row per pass with the session that ran it, and
    a pass goes on with the session of the last that ended. A turn whose CLI failed is asked
    again in its session; one that fails twice in a row ends the pass, which starts from
    scratch, at most `attempts` times. A pass that fails is logged and costs the case
    nothing: it is not ended, its entries stay in the queue, and the next pass goes on with
    the session of the last that ended.
  - **Where it works, and why there.** The desk is a directory of its own, not the worktree
    of the case as for the other two reviewers: the CLI keeps the sessions of a directory
    apart, under a name made of it, so in a worktree there would be one session to a branch
    and none to go on with. The knowledge is lent anew to the desk before every pass, and the
    pass writes its document there, `review-<pass>.md`.
  - **What it is told.** The rule of the knowledge and the three layers. Once for each case
    of the pass, where its facts belong: the three directories named by the kernel release,
    the Android image and the machine it ran on (`# The places`), and under the paths of the
    knowledge, since the review has nothing else to take their names from: asked of nothing,
    the first real pass named the image by its release and the machine `cuttlefish` by
    guess, and said so. The entries of the pass, each with its author and the directory of
    its runs (`RUNS.md`, `WORK.md`, `EVALUATION.md`, `REFLECTION.md`). For each entry: read the runs; decide the layer and
    the document, one that exists or one to make; merge it with what is held; write it in
    the knowledge's form with `revise`. Where it is not written, say why: the runs do not
    show it, the knowledge holds it already, or it tells the steps of one exploit. A way of
    exploiting is written for a success an evaluator believed alone, and so far as the idea
    goes.
  - **Its last word.** `{"entries": {"<id>": {"outcome": "written | dropped", "documents":
    ["<path>", ...], "note": "a sentence"}}, "summary": "..."}`. lpexpert hashes every
    document before a pass and after each answer of it; a document named by an entry written
    has to have been made or changed in the pass, and a document changed that no entry names
    is logged, the index of `exploit/` excepted. A last word that lacks an entry of the pass
    or names a document not changed gets the same session back with what is wrong; one that
    comes without the pass's document gets the same with that; each up to three times, and
    the third answer stands. One line is logged per entry.
  - **What the case records.** `exploit.ideas` names the documents under `exploit/` that
    entries of the case went into, and is written when the case ends; `exploit_round` has no
    column of ideas any more. The last word of the evaluator is `{"success", "summary"}`;
    `notes/round-N/ideas/` and `Knowledge.publish` are gone.
  - **What is done by hand.** The knowledge is committed after a case. The second look takes
    the place of the reading by hand that followed every pair before.
- **The second look.** The review takes a second look at what it wrote. The documents made or
  revised are known from the entries, since each entry processed says which it went into.
  - **When.** As a pass is about to run, `[knowledge] check` documents or more have changed
    since the last look: the review first reads those, which are the documents of the passes
    before, and then takes the queue. A document is never looked at in the pass that wrote
    it. When the work of a run runs out and anything changed since the last look, a last pass
    looks at all of it, the documents of the last pass included.
  - **What it does.** lpexpert names the documents in the order they were first written, each
    with the entries that went into it and what it made of them. The review reads each whole
    for what work on one entry at a time does not see: a document that repeats itself or
    contradicts itself, a section in the wrong layer, two documents holding the same thing, a
    sentence that still tells the steps of one exploit, and a fact that the runs do not show.
    It corrects with `revise` and `remove`, and its last word is `{"documents": {"<path>":
    "unchanged | revised", ...}, "summary": "..."}`; the hashes say whether a document said to
    be revised was. A look that fails is not a look: what it was to read waits for the next.
  - **What it is worth.** It is the same agent looking at its own writing, which finds less
    than another would. It is told to go by the runs and not by its memory of the entry, and
    the look is taken in a later pass.
- **What stays.** The gate (`knowledge._general`), applied where the review writes, in
  `revise`. Write the pattern against what is really written, and test the form at the start
  of a sentence: the pattern was written for `run 7` and let `Run 7`, the form every document
  had, through on its first day; `3 of 4 runs` was found a day later, and a count of runs is
  refused now, how often something came off being said as a rate. The lock and the
  compare-and-swap stay too: one agent writes now, but a document edited by hand while a pass
  runs is to lose cleanly and not to have one of the two versions overwritten without a word.
  `revise` holds `flock` on the knowledge directory from reading the document to having
  written it, and writes by a new file renamed over the old.
- **The store**, schema 7, which brought the two tables below; schema 8, of the queue,
  added `task`. The one file of the project is converted by hand once no run goes on under
  the old code, with a copy beside it (`lpexpert.v6.db`): the three tables are made, and
  `exploit_round` loses `ideas`.

  | Table | One row per | Holds |
  | --- | --- | --- |
  | `knowledge_entry` | An entry or a proposal | `role`, `cve_id`, `branch`, `round`, `tag`, `image`, `device` (who recorded it, and where it was seen), `subject`, `layer`; `path`, `base`, `diff` for a proposal; `text` and `changes` (JSON: who amended it, when, and the diff), emptied at the last word; `state`, `review`, `outcome`, `documents` (JSON), `note`, `created_at`, `reviewed_at` |
  | `knowledge_review` | A pass | `session_id`, written when it ends; `kind` (`review` or `look`); `taken` (JSON: the entries taken, or the documents looked at); `started_at`, `ended_at` |

- **Settings.** A `[knowledge]` section, its class next to `lpexpert.knowledge`.

  | Setting | Default | What |
  | --- | --- | --- |
  | `device` | `emulator/lpexpert` | The directory under `knowledge/device/` that is the case's |
  | `check` | `10` | After this many documents made or revised, the review reads them again whole |

- **The prompts.** Each of the three agents gets a section "# The raw knowledge" in the place
  of "# Adding to the knowledge": record as you learn, and only what a run showed; say what
  was measured, as what, with what, what it came to, and which runs showed it; the CVE and
  the exploit are named as the entry needs, for it is read by the agents of this CVE and by
  the review alone; read the entries of the case before you plan, and amend one that a run
  showed wrong; a change to a document is a proposal, sent with `revise`. The evaluator
  records a way of exploiting, with the layer `exploit`, when it believes the success and the
  knowledge lacks it, and records what the runs showed whether it believes the success or
  not. The reflection records what the rounds established.
- **What was written by hand.** The first eleven documents of `exploit/` were written by hand
  on 2026-12-03 from four public Android exploits the user pointed at, which no agent is
  told of: general ways only, with no CVE, no repository and no address in them. The first
  documents of a device were written by hand that day from probes of the labs, not by agents,
  so that the first agent on a device does not spend its round finding what a program of a
  minute shows; the probes are scratch and not part of lpexpert.

## Device and exploit

Built on 2026-12-02, after a plan of the same day; what is measured here is from this machine
(16 threads, 16 GB) on that day. "Emulator" is QEMU and "guest" the Android in it.

### Materials

- **Cuttlefish image.** One build of `aosp_cf_arm64_only_phone-userdebug` on ci.android.com:
  `aosp_cf_arm64_only_phone-img-<bid>.zip` with `boot.img`, `init_boot.img`, `vendor_boot.img`,
  `super.img`, `userdata.img`, and the `vbmeta` images, and `cvd-host_package-x86_64.tar.gz`
  with the tools that unpack and repack them. Android 17 is build 17087704, for KMI android17-5
  (the android17-6.18 branch); Android 16 is build 15581820, for KMI android16-5 (the
  android16-6.12-2025-09 branch). The 2025-12 and 2026-09 branches are KMI android16-6 and have
  no image: with this one the kernel panics in `gunyah_init`, or its first module fails on
  `module_layout`, so a CVE on them has no device. `lpexpert.cuttlefish.Image` fetches both
  archives once into `<data_dir>/android/cuttlefish/<build>/` (3.7 GB); `lpexpert image` does
  it before any lab needs one. It then says what the build is, from two small files of the
  build under its `-userdebug` target, kept beside the archives: `BUILD_INFO`, whose
  `build_prop` names the Android version and the SDK, and `kernel_version.txt`, the kernel the
  image ships. A build number is found on ci.android.com, on the grid of the branch
  (`aosp-android-latest-release` for both of these) under target
  `aosp_cf_arm64_only_phone-userdebug`.
- **The Android 17 image on a kernel of android16-6.12-2025-09** (tried on 2026-12-10, with
  r40). It does not boot as the tool runs guests, with SELinux enforcing. Three things stop
  it, one after the other.
  1. First stage loads the image's own modules, built for 6.18. The kernel refuses the first
     (`failover.ko`: the size of `struct module` differs), init gives up, and the kernel panics
     after 6.6 seconds.
  2. The release ships a copy of eight of the twenty modules in the image's load list. The
     other twelve are built for 6.18; eleven of them are had from the Android 16 image, whose
     kernel is 6.12 android16-5, and `pkvm_iommu_temp.ko`, which that image does not have, is
     left out of the list. With that, the guest comes up to system_server, which dies at once
     of `Failed to create ashmem: Permission denied` and
     takes the boot down with it. The binary of libcutils holds `use_memfd()` and the path
     `/sys/fs/selinux/policy_capabilities/memfd_class`: where the kernel has no such policy
     capability, and the 6.12 kernels have none (the android17-6.18 kernel knows five more),
     it takes the ashmem device instead of memfd. Android 17's policy lets that device be
     opened by apps alone; a domain gets what it can do with a file it is given (`ioctl read
     write getattr lock append map`), not `open`.
  3. Permissive, the guest finishes booting in 268 seconds, with network (`buried_eth0`),
     graphics (`/dev/dri/renderD128`), and input, and without one of the 41 modules the
     vendor loads at boot from `vendor_dlkm`, which are built for 6.18 as well:
     `vendor.dlkm_loader` aborts.

  So an image stays with the series of kernel it was built for.
- **GKI release.** The artifacts of build `kernel_bid` of target `kernel_aarch64`: `boot.img`
  with the kernel, `system_dlkm.erofs.img` with its modules, `System.map`, and the
  configuration as `kernel_aarch64_dot_config`. The viewer page of an artifact embeds a signed
  storage URL that lasts a day; the page is asked for up to three times, as the site answers
  503 for a moment now and then. They are kept under `<data_dir>/android/gki/<tag>/`.
- **SDK.** build-tools and a platform from `dl.google.com/android/repository`, for the runner
  APK: `aapt2`, `d8`, `zipalign`, `apksigner`, and `android.jar`. The JDK on the host compiles
  the Java. `lpexpert.runner.Runner` fetches the two archives, checks their SHA-1, and builds
  the template and the key once; packaging an exploit then takes 0.3 seconds.
- **NDK.** `android-ndk-r30-linux.zip` from the same repository, checked the same way.
  `lpexpert.toolchain.Toolchain` keeps only its LLVM toolchain, 2 GB, under
  `<data_dir>/toolchain/` and links every exploit with
  `aarch64-linux-android34-clang -static`: one aarch64 executable with bionic in it. A binary
  linked with glibc does not live long as an app: the seccomp filter of an app kills it at
  the `rseq` call glibc makes at its start. The first test binary ended with `exit 159`. The
  toolchain holds 38 links, `clang` to the compiler of its version among them, which
  `lpexpert.archives.unzip` makes as links; an archive whose link leads out of it is refused.
  Fetched into an empty directory on 2026-12-05, the toolchain compiled.

### Device

`lpexpert.qemu.QemuDevice` is the `Device` of the exploit stage: the Android of a Cuttlefish
image on the kernel of a GKI release, in QEMU.

- **Splice** (`lpexpert.splice`). Nothing is compiled. `<data_dir>/android/splice/<tag>/`
  holds what the release's build and the Cuttlefish build make together:
  - The kernel, from the release's `boot.img`.
  - That `boot.img` with its footer signed again. The published footer is unsigned and first
    stage will not mount system on it (`avb_slot_verify failed, result: 6`); Cuttlefish's
    `vbmeta` chain trusts Cuttlefish's test key, which the host package ships. The kernel in
    front of the footer stays as published.
  - The release's modules, flat in an ext4 image with a hashtree and a `vbmeta` made for that
    content, in the layout Cuttlefish's userland reads (`/system/lib/modules`), as a
    `system_dlkm` partition in Cuttlefish's `super` image.
  - The vendor ramdisk with the release's copies of the modules first stage loads, and without
    the three the release kernel refuses (`libarc4`, `mac80211`, `mac80211_hwsim`), which the
    release ships and loads later from `system_dlkm`.
  - The rest Cuttlefish's: `init_boot`, `vendor_boot`, the other `vbmeta` images, `system`,
    `vendor`, `userdata`.
- **Disk** (`lpexpert.disk`). A GPT disk with the partitions Cuttlefish names, one image behind
  each; zero chunks are left out, so 1.9 GB on disk. Its partitions' contents were compared
  byte for byte with those of a disk built independently from the same images.
- **Emulator** (`lpexpert.qemu`). QEMU 11.1.4 with five commits of lpexpert's over the
  release, three of which make the guest faster (below), from `https://github.com/orchlet/qemu-ack`,
  branch `lpexpert`; run as the user: TCG with a thread per vCPU, 8 vCPUs, 4 GB, the `virt` machine, and no
  icount. The kernel goes in with
  `-kernel`, the vendor ramdisk and the `init_boot` ramdisk with `-initrd`. Twenty-one
  virtio-console ports: the kernel log and logcat go to files, two carry the sensors HAL
  (below), and the serial console is a unix socket, through which the first boot is configured.
  QMP saves the state. adb reaches the guest through user networking on host port 4545, on an
  adb server of lpexpert's own (5038): the adb server of the machine owns 5037 and scans 5555
  to 5585. No vhost-vsock and no privilege are needed: a kernel parameter stands in for what
  Cuttlefish's thread network service provides, and the services that need a host side are
  stopped.
- **The sensors HAL.** The HAL of the image asks the host for its sensors on one console and
  reads their values on another, and until it is answered `sensorservice` does not appear:
  system_server's main thread then waits for it, and its watchdog kills it. `lpexpert.cuttlefish.Hub`
  answers `list-sensors` with the mask of Cuttlefish's simulator and feeds the values of the
  continuous sensors once a second. It feeds nothing before the question, as Cuttlefish's
  simulator does not: the HAL's port is a terminal in cooked mode when the HAL opens it and raw
  a moment later, and what arrives in between is garbled for good (the terminal eats bytes),
  which leaves the HAL deadlocked. A guest restored from its snapshot has asked already and is
  fed at once.
- **First boot** (`_cold`). The disk is built and the emulator starts. Over the console, the
  root shell turns kernel messages off, the boot is awaited (4.5 to 5.5 minutes), and adb is set
  to listen on TCP. Then adbd is made root and `check()` makes sure of the two secrets
  (below): 10 seconds with one run of a probe. The emulator is stopped, its state is saved as
  the snapshot `booted` (5 seconds), and the lab is marked ready: 5.5 minutes from nothing on
  the Android 17 image, 6 to 6.5 on the Android 16 one, each measured from cold twice.
- **Every run.** The emulator starts on the snapshot and is continued: adb answers after 5.5
  seconds. The APK is installed, then two scripts run as root, each with a time of its own.
  The first plants the secrets, clears the logs, lets the kernel's messages on to the kernel's
  console, starts the app, and waits for as many as 180 seconds, counted on the clock, for the
  line the app logs when the exploit has ended. The second kills everything that runs as the
  app's user but the app, which then sees the exploit's output through; waits up to 3 seconds
  for that line; stops the app and whatever is left; and prints the line, what the exploit
  printed, and the last 80 lines of the kernel log without the image's steady chatter
  (servicemanager, init's control messages, logd's bookkeeping, the boot reporter) and
  without what init says of the processes no service tracks, two lines for each one the
  script's own kills leave behind. In the first real round an exploit that left processes
  behind filled all 80 lines with them, and no warning of the kernel would have shown. A run
  takes 15 to 24 seconds on the Android 17 image and 36 to 64 on the Android 16 one, with an
  exploit that ends at once; with one that keeps the CPUs busy until it is stopped, 215
  seconds on the Android 16 image and, by the 70 seconds around the limit that were measured
  there when the limit was a minute, about 250 on the Android 17 one. A guest that answers no
  more, a panic most likely, is reported with the last
  lines of the kernel's console; and what the device kept is still read when the wait for the
  exploit had to be given up.
- **The time of the guest.** A lab checks the time of its guest on an emulator before its first
  run on it, and again when the emulator is not the one it was checked with, which the lab knows
  by the digest of `qemu-system-aarch64` that it keeps in `checked`. `check_time` runs
  `clockstress.c`, in the package, for 60 seconds as root: five threads, on five cpus, read the
  counter and `CLOCK_MONOTONIC` and make sure that neither goes backwards on a cpu nor from one
  cpu to another, and that the two keep their distance; a sixth sleeps until moments it chooses
  and makes sure that no sleep ends before its moment; meanwhile children are exec'd on a
  seventh cpu, 32 MiB are mapped, touched and unmapped on an eighth, and threads wake each other
  with futexes across cpus. A lab refuses the emulator when something was violated, and when the
  program did not run as long as it was asked, by the clock of the guest or by that of the
  host: the first says that the time of the guest is not sound, the second that the check proved
  nothing. It takes 64 seconds, once for each lab and emulator.
- **Labs.** `<data_dir>/android/lab/<tag>/` holds the disk (2 GB), an overlay with the snapshot
  (3 GB), and logs: 5 GB a release. At most `[device] labs` ready labs are kept: when a lab is
  built and there is no place for it, the one used longest ago is dropped, and built again
  from cold when its release is needed again. A lab that is there is used again and costs no
  other lab: the first run that was taken up again dropped one for nothing.
- **Fidelity.** The kernel is the official one, byte for byte, and the modules in
  `system_dlkm` are the release's. Android, its vendor side, and the first-stage modules are
  Cuttlefish's, as Google built them for that Android version and KMI. What a phone has and the
  guest does not: a SoC, its drivers, and a TEE. An exploit that needs a vendor driver or a
  particular piece of hardware has nothing to run against; one in the core kernel meets the
  kernel of the release, with the same configuration and the same SELinux policy as a
  userdebug Cuttlefish.
- **How fast the emulation is.** The user asked whether TCG is too slow for a race. Measured
  in the guest of `android16-6.12-2025-09_r40` on 2026-12-03, each call alone in a loop:
  `getpid` 23 to 31 µs, `open` and `close` of `/proc/self/status` 255 to 282 µs, a page fault
  26 to 44 µs, `fork` with `exit` 7.7 to 9.7 ms, a thread waking another through a socket
  460 to 825 µs for the round trip, and a store of one vCPU seen by another in 0.12 µs. The
  vCPUs run in parallel, so a race between two threads is one; everything else is ten to a
  hundred times slower than on a phone, which leaves a window measured in instructions as it
  is, stretches one measured in time by as much, and makes every try take longer. A QEMU
  built for release, with the highest optimization and link-time optimization, ran the same
  within the noise of the host, a virtual machine on a laptop. The build stays as the user
  built it; what an agent needs to know of the speed is in the documents of the device.
- **Holds.** The vCPUs run in parallel, but a guest thread that busy-waits is off its cpu most
  of the wall time, in short holds. This was measured on the emulator as it was, before it was
  made faster (below): since then a busy thread is held for 5 to 50 us a thousand times a
  second, for about one part in a hundred of the time. Measured by the agent of CVE-2026-64560 on
  `android17-6.18-2026-09_r2` (run 20: four threads pinned to four cpus, reading the virtual
  counter for 10 s), per second of a thread: 5.4k to 6.9k holds of 20 to 100 µs (21 to 27 % of
  the time), about a thousand of 0.1 to 1 ms (20 to 28 %), 45 to 70 of 1 to 10 ms (11 to 24 %),
  and 1.5 to 6 of 10 ms and more (4 to 12 %, the longest 108 to 132 ms). A thread that has to
  be delayed between two reads, with interrupts off and a lock held, is delayed by them alone:
  the race of that exploit is won through a hold, and on a phone nothing stops a cpu between
  two such instructions. A race that needs a thread to be held is easier here than on a device,
  the other way round from the question that was asked. Where the holds come from was measured
  on 2026-12-05, while three runs of the same exploit raced. Not from the scheduler of the
  host: in three hours each vCPU thread of the emulator waited for about 1 % of its runtime
  for a cpu and was preempted 9,000 times against 2.8 million sleeps of its own, and the
  kernel saw no cpu pressure. The vCPU threads were on a cpu for 53 to 97 % of the time and
  off it in waits of their own, in the emulator. Of the time they were on a cpu (`perf`, 40 s
  of one race, 199 samples a second per thread): 39 % in the generated code of the guest; 46 %
  in the code of the emulator, of which 12 % look a translation block up, 10 % walk page
  tables and fill the TLB, 7 % read and write system registers and rebuild the flags, and 7 %
  compute pointer authentication; and 11 % in the kernel, most of it waking a thread that
  waited for a lock of the emulator. So a guest thread runs for about two fifths of the time
  of its vCPU, and what an agent sees as holds is the cost of the emulator gathered in the
  events that make a thread leave its block of code: an interrupt, a flush of the TLB, a miss,
  each 10 to 100 times slower than on a phone. What the layer above the host adds is not
  known: it is a virtual machine of VMware on a laptop, which accounts no stolen time. The
  host is to be quiet while a run measures or races: loops of the test suite ran on it while
  an agent measured its race, and the document it wrote at 05:13 that day may count them.
- **The speed of the emulator.** The user asked to improve it on 2026-12-05, after the holds
  were written down, and put a guest that is right before one that is fast. Measured with
  `bench/holds.py` and `bench/costs.py` on the lab of `android17-6.18-2026-09_r2`, as root, a
  minute after the guest was restored.
  - **What held the threads.** Not the translation: a turn of a loop alone costs 2 to 3 ns of
    the host at every count of busy cpus. Every read of `CNTPCT_EL0` or `CNTVCT_EL0` took the
    big lock of the emulator, since the registers are marked as I/O for icount, where the
    virtual clock is read only under it; and a thread that finds the lock taken is put to sleep
    at once, since it is a plain `pthread_mutex`. Seven threads reading the counter, one on each
    of seven cpus, were serialized to about 3 millions of reads a second in the whole guest: a
    turn of a loop with a read every 64 turns took 55 ns against 8 ns for one thread alone, and
    a thread was held for 5 to 50 us almost half of the time. What is left after the changes is
    the guest's own: 2,000 timer ticks a second on eight cpus, 130 to 200 us each, and what
    Android does in the background.
  - **The changes.** Five commits on the branch `lpexpert` of `orchlet/qemu-ack`, over
    v11.1.4:
    1. `target/arm`: under TCG without icount, the counter is read without the big lock.
    2. `system/cpus`: a thread that finds the lock taken tries it a hundred times before it
       sleeps on it.
    3. `system/cpus`: the thread of a cpu that halted waits up to 200 us for what wakes the cpu
       before it sleeps on the condition.
    4. The third runs under TCG without icount only, where the clock of the guest is the host's,
       which the wait is measured by.
    5. A comment of the first says how the clock is read without icount.
  - **Why they change nothing that the guest can see but time.**
    1. Without icount the virtual clock is the clock of the host. `cpu_get_clock` reads it under
       a seqlock, which is made for readers that hold no mutex, and those who change its offset
       hold the big lock. The rest of what a read of the counter looks at, the frequency and the
       offsets of the cpu, is the cpu's own and is written by its own thread. The flag taken off
       the registers did two things: it had the translator hand the big lock to the access, and
       had it end the block of code there, for icount. With icount, and under another
       accelerator, the registers keep the flag.
    2. A mutex is the same mutex taken after a hundred tries: who holds it holds it alone, and a
       thread that tires of trying sleeps on it as it did.
    3. The thread waits without the big lock and looks at two words, `interrupt_request` and the
       queue of work of the cpu, and leaves when either has something. Everything that makes a
       halted cpu run again in the guest sets the first, as `cpu_interrupt` does for a timer and
       for the interrupt controller, or queues on the second, as a stop, a reset and a
       synchronization of the state of the cpu do; and the loop after the wait looks at the state
       of the cpu again before it sleeps, so nothing that arrives in the wait is lost. A cpu that
       is told to stop, or whose halt a reset clears, is seen after the 200 us at most. The cost
       is on the host: an idle guest takes 93 % of a cpu, 79 before.
  - **What it gave**, by the median over the threads:

    | cpus busy | emulator | a turn | held 5 to 50 us | held 50 us to 5 ms | holds of 300 to 1000 us | irq |
    | --- | --- | --- | --- | --- | --- | --- |
    | 1 | as it was | 8.3 ns | 6.4 %, 3,500 a second | 17.0 % | 160 a second | 7 % |
    | 1 | as it is | 5.6 ns | 1.3 %, 1,000 | 6.8 % | 60 | 3 % |
    | 7 | as it was | 55.4 ns | 48.0 %, 27,300 | 25.4 % | 230 | 9 % |
    | 7 | the first change | 7.7 ns | 1.4 %, 1,000 | 14.1 % | 220 | 6 % |
    | 7 | the first two | 6.2 ns | 1.5 %, 1,100 | 9.3 % | 120 | 3 % |
    | 7 | all three | 6.9 ns | 1.1 %, 1,000 | 6.9 % | 80 | 3 % |

    One operation alone: `clock_gettime` 409 ns as it was and 341 as it is; a futex wake of
    another cpu and the wake back 304 us and 169; a sleep of 50 us over by 287 us and 229. What
    did not move is what a syscall costs under TCG: `getpid` 3.6 to 3.8 us, a `timer_create` and
    a `timer_delete` 14 to 15 us.
  - **The exploit.** That of CVE-2026-64560 on the same lab, four runs as an app on each
    emulator, each on the snapshot: root in 2 of 4 on the emulator as it was (won after 146 and
    167 s, and escaped in a third run), in 2 of 4 with the first two changes (125 and 101 s),
    in 2 of 4 with the three changes (81 and 50 s) and in 3 of 4 on the emulator as it is
    (153, 105 and 50 s). A racer made 0.6 rounds a second as it was and 1.4 as it is; to arm a
    timer cost it 162 us of wall time for two calls and costs 46, to delete one 144 and 47; a
    delete took over 150 us in 14 % of the calls as it was and in 6 % as it is. So the race is
    still won, with 2.4 times the rounds in a second and a racer held a part of the time in a
    hundred where it was held an eighth.
  - **How it was checked.**
    - The source, as above.
    - The tests of QEMU that need no device (`boot-serial`, `machine-none`, `qom`, `qmp`,
      `qmp-cmd`, `device-introspect`, `numa`, `readconfig`, `migration`) give the same answers
      on the emulator as it is as on the one as it was.
    - `clockstress` in the guest of both images, as root. No violation in 120 seconds on the
      Android 17 image on the emulator as it is, nor on the one as it was: by each of five
      threads 75 to 80 millions of reads of the counter, as it was 3 millions, and 63,000
      sleeps, 2,800 execs of children, 330 unmaps of 32 MiB and 400,000 wake-ups over futexes
      across cpus. No violation in 120 seconds on the Android 16 image with the three changes,
      nor in 60 on the emulator as it is: 20 to 28 millions of reads by a thread, 23,000 to
      45,000 sleeps, 700 to 1,700 execs. Six runs of 20 seconds more on the Android 17 image:
      no violation. The kernel of the guest said nothing of its time or of a stall in any.
    - A lab built from cold on the emulator with the three changes, that of the Android 16
      image: 6.2 minutes, as on the emulator as it was, and its snapshot made and restored.
    - Both exploits that had succeeded on the emulator as it was succeed on the one as it is.
      That of CVE-2026-64560: root in 3 of 4 runs, after 153, 105 and 50 seconds. That of
      CVE-2026-98260 on `android17-6.18-2026-09_r13`: root in 3 of 10 runs, against 2 of 6 on
      the emulator as it was; a run of it is decided in its first cycles of a leak, which
      capture every node or none.
  - **Where the emulators are.** `~/qemu/build/aarch64` is the one the configuration names.
    `build/aarch64-baseline` beside it is v11.1.4 as it was built, unmodified: what a proof was
    made on matters, and it is what a change is measured against.

### Exploit

- **Rounds.** `lpexpert.exploit` takes one CVE on one branch at a time, on the last affected
  release, with the kernel source in the branch's worktree, `lpx/System.map` and
  `lpx/gki.config` fetched from the release's build, and `lpx/types.h` from the device. All
  three, and a copy of the knowledge, are put there again as every agent starts: the tree is
  as the last run left it when a CVE is taken up again, and the agent that writes has a
  shell. A round is this:
  1. **Exploit.** A new agent gets the CVE, the LPE assessment, the exploit and the documents
     of the rounds before, the reflection on the last one, a copy of the knowledge,
     the web, and what the same CVE left on another branch when it was worked on there.
     The first round of a CVE is told to read the knowledge before all else and then
     the web, one query at a time, for what is written about the bug itself, for how bugs
     like it were exploited elsewhere, and for what an app on Android may do, and to write
     what it finds to `notes/round-1/RESEARCH.md`, which the rounds and the reviewers after
     it read.
     It writes C files under `exploit/` and ends a turn with `{"run": true}`; lpexpert
     compiles every `.c` file there into one static aarch64 executable linked with bionic, has
     the device run it, and resumes the session with what the exploit printed, how it ended,
     and the end of the kernel log. The same text is appended to `notes/round-N/RUNS.md`, so
     that the reviewers see what the device said and not only what the agent reports. The
     round is over when the agent gives its last word or its time is up.
  2. **Evaluate**, when the agent said it succeeded or the device saw a secret in one of the
     runs. A new agent reads `exploit/`, `WORK.md`, and `RUNS.md` and judges whether the
     success is real: the privilege has to come from the bug the CVE names, while another
     bug used only to reach it or to get what it needs takes nothing from that.
  3. **Reflect**, when there was no success or the evaluator did not believe it. A new agent
     reads the same and decides whether another round is worth it.
  The exploit agent is started for at most `rounds` rounds; then the CVE is `failed`, for
  now. An evaluation that believes the success ends the work as `exploited`, a reflection
  that sees no way as `unexploitable`. After the last round there is no reflection: there is
  no round left for its feedback. Once a round is judged, the review of the knowledge writes
  what the agents of the case recorded (*The knowledge in three layers*), so that the agent
  of the next round reads it.
- **The attacker's position.** The exploit runs as an ordinary app, in `untrusted_app`: no
  permission but the Internet, which any app is granted for the asking (the runner asks for
  it, since without it the kernel refuses an app every INET socket), no capabilities, under
  the seccomp filter of an app. That is the stricter of
  the two places an exploit may start on a test device, an app or an adb shell, and the one a
  real attacker has. The prompt tells the agent what it has: the source, the symbol table, and
  the configuration beforehand; the web; and what an app can see and do on the device, which
  it learns by printing it in a run. It says to work one step at a time, from what an app can
  reach to the secrets. The evaluator judges whether the exploit starts there and gets
  everything itself, and whether it is the agent's own work.
- **Two users to run as.** `{"run": true, "identity": "shell"}` runs the exploit as the shell
  user, uid 2000 in the domain `shell`, for development; a run without it is the app's. Only
  what a run as an app proves is judged: `Decision.identity` goes with the run to
  `Device.run(program, identity)`, with the package of the runner as the program for the app
  and the binary itself for the shell user, and `Proven` keeps what the runs of each user
  proved apart, as `app` and `shell` in the store (schema 6: `shell_runs` and `shell` beside `runs`
  and `proved`, on `exploit` and on `exploit_round`). The report of a shell run says who ran,
  and so does each entry of `RUNS.md` and each column of `INDEX.md`; the prompts of the three
  agents say that such a run counts for nothing, since the shell user reads and enables what
  an app cannot. A shell run has secrets of its own, and the self-check of a device proves
  that they are closed to the shell user too. On the device, one command of root's plants the
  secrets and hands the exploit to the shell user, in the domain `shell`, by the `su` of a
  userdebug build and a change of context (`su shell runcon u:r:shell:s0 sh`); the shell of
  that user runs the exploit in a session of its own, from a script that root wrote; root
  collects and kills what is left of the session, and nothing else of that user's, since
  init's console runs as the same user. adbd used to give up root for the run and take it back
  to collect, two restarts that cost twenty seconds of a thirty-second run and failed at
  times; a device without that `su` is refused by the self-check. The run ends when the
  exploit has ended, by a note that the leader of the session writes, and not when what the
  exploit left behind has: the exploit gets no stdin and nothing waits for its session,
  because adbd answers a command only once nothing holds what the command was given, and a
  child left behind held that for good (a shell run whose exploit left one behind took
  300 s; it takes 13 s now).
- **What the test bed gives away.** Every run starts from one snapshot, so the kernel sits at
  the same addresses in every run, and the report of a run shows the kernel log, where an oops
  prints the addresses in its registers: an app on a device has neither. The reflection of the
  second real round saw it and proposed to read the slide from an oops and write it into the
  exploit. The three prompts now say that an address taken from a report is no way past KASLR
  and no success: the exploit agent may end its work with one to show what the exploit does
  once it has an address, with `WORK.md` saying which addresses came from a report; the
  evaluator says how far the exploit gets without it; the reflection is to look for where an
  app would get an address.
- **The web.** The three agents get the CLI's `WebSearch` and `WebFetch`, which the CLI refuses
  in the mode that never asks unless a rule lets them through. The prompt forbids reading an
  exploit or a proof of concept of the CVE at hand, in code or in a write-up, and asks the
  account to name what was read. The exploit agents had the tools and never searched: three
  real rounds, told to search early in the third, each ended where the tree ends, with no
  kernel address; so the first round of a CVE was told to search before all else, with the
  CVE's id and `exploit`, and read a public proof of concept so long as it copied none. The
  user drew the line elsewhere: the agents are to have general knowledge, which the knowledge
  holds, and not the answer, so since 2026-12-03 the first round reads it before
  all else and the web for the bug only. The search is rate-limited at the endpoint: a probe
  that sent five queries at once had four refused with `too_many_requests`, and the prompt
  says to send one at a time. It also says that a query answered by databases alone is not
  answered. The agents that triage and assess have no web tools, so that the cost of a verdict
  stays what was measured; `[claude]` can give them any tool.
- **Documents.** Every agent writes its analysis into markdown and keeps its last message to
  one JSON object, since the output of a turn is limited.

  | In the worktree | Written by | What |
  | --- | --- | --- |
  | `notes/round-N/RUNS.md` | lpexpert | What every run came to, and as which user it ran |
  | `notes/round-N/WORK.md` | the exploit agent | What it tried and why, what each run showed, what it found about the kernel and the device, what it read on the web, what is left |
  | `notes/round-N/EVALUATION.md` | the evaluator | Whether the success is real, and why |
  | `notes/round-N/REFLECTION.md` | the reflection | What was done poorly, what was not explored: the feedback for the next round, or why the CVE cannot be exploited |
  | `notes/round-1/RESEARCH.md` | the exploit agent of the first round | What the web has on the bug and on how bugs like it were exploited elsewhere, each source with its address; no exploit or proof of concept of the CVE |
  | `knowledge/**/*.md` | lpexpert, read-only | A copy of the knowledge, made anew before every step |
  | `lpx/System.map`, `lpx/gki.config`, `lpx/types.h` | lpexpert, read-only | The kernel's symbol table, configuration, and types as its compiler laid them out, put there again before every step |
  | `earlier/<branch>/` | lpexpert, read-only | How the work on the same CVE ended on another branch, when it was worked on there: copied from its materials before every step |
  | `<data_dir>/review/review-<pass>.md` | the review of the knowledge | What it made of each entry of a pass, or what it found in a second look |

  The last words: the exploit agent's is `{"run": false, "outcome": "root | escaped | none",
  "summary"}`; the evaluator's `{"success": true | false, "summary"}`; the reflection's
  `{"again": true | false, "summary"}`; the review's is under *The knowledge in three layers*.
- **The same CVE on another kernel.** A CVE is worked on once per branch, and the later work
  is lent the earlier. `Store.tried(cve)` gives the `exploit` row of one CVE on every branch
  it ended on, oldest first; a row is written only when the work on a pair ends, so a pair
  that is still open lends nothing. For a case, `_earlier` keeps the rows of the other
  branches, and `_lend` copies into the worktree, under `earlier/<branch>/`, what each of
  their materials holds of the work: `INDEX.md`, `exploit/` as the last round left it, and
  every `round-K/` with its documents and its exploit. `System.map` and
  `kernel_aach64_dot_config` are not copied, since they are that kernel's, nor is any
  `.claude/` the agent's program left in a directory. A materials directory that the store
  still names and that is gone is an error, not a pair lent in part. As with `lpx/` and the
  knowledge, the copy is made anew as every agent of the case starts, since an agent has a
  shell, and `_clear` takes it out with the rest.
  The prompt of the exploit agent gets a section when something was lent, between what the
  rounds before left and the knowledge: for each branch its release and what the work came
  to, in the evaluator's or the reflection's words; what `earlier/<branch>/` holds; that the
  approach is to be taken over and no address, offset or timing, which are this kernel's in
  `lpx/` and had on this device; and that the account of the round says what was taken and
  what had to change. The list of what an attacker knows beforehand names it, and the rule
  of the web names it as its one exception. The prompts of the evaluator and of the
  reflection say, where `earlier/` exists, that it is this project's own work on the CVE and
  that the agent was given it to build on, so that it is not taken for someone else's
  exploit: the evaluator still judges whether the privilege comes from the bug in the kernel
  of this release, and an address taken from a run's report there is one taken from a
  report; the reflection says what of the earlier work is still worth trying here. Nothing
  of `earlier/` is for the knowledge: the rule of what a document of the knowledge names
  does not move.
- **Documents are checked.** After an agent's last word, lpexpert looks for its document. A
  last word without it gets the same session back with a message saying so, up to three
  times; a message that is not the JSON object asked for gets the same, with what was wrong.
  After three tellings the round goes on without the document. An exploit agent that answers
  wrongly a fourth time ends its round, and what its runs proved still counts; for a reviewer
  that ends the CVE as `failed`, as does a reviewer that gives no last word even in its
  closing turn. An exploit agent whose time ran out without a last word, also when the turn
  that was to give it was cut, gets one more turn to write its account and give it.
- **Failure.** A turn of the exploit agent whose CLI exits on an error (the network, its
  quota) is asked again in its session, with what was run of what the turn changed: the CLI
  keeps a session as it goes and `--resume` continues one whose turn was killed, as the
  first round taken up again showed. A session that fails twice in a row cannot be gone on
  with, nor can the first turn of a start, which has no session: the round then starts again
  from scratch, in a new session, at most `attempts` times in all. A reviewer has one turn,
  so for it a failure is the end of its start. From scratch is the state the step began in:
  the files of the exploit agent's round are put back to the exploit and the documents of the
  rounds before, and a half-written document goes. After the last start the CVE is `failed`,
  and its record says which agent failed and how. Until 2026-12-05 every failure of a turn
  started the round again from scratch, and what its runs had proved was dropped from its
  row.
- **A turn that does not end is cut.** A turn may take `turn` seconds. One still going then
  is killed; for the exploit agent, lpexpert compiles and runs what the agent changed in
  `exploit/` during that turn, as if the agent had asked, or says that nothing was run and
  why, and the next turn resumes the same session with the result. What the
  last round left in `exploit/` is not run for a cut: in the first real second round a first
  turn that was cut ran the round before's exploit, for a report nobody had asked for. Nor is
  an exploit run again that was run before the cut: until 2026-12-05 a cut ran everything the
  agent had put there since its round began, so a turn cut after runs made one more, of the
  same exploit. The CLI keeps a session as it goes, and `--resume` continues
  one whose process was killed. The first prompt says how long the round is and when a turn
  is cut, and that an answer still being written then is lost with its thinking: in the
  first real round the agent's first answer ran for more than 13 minutes, to the cut, and
  left nothing, and the same agent then worked in answers of two to seven minutes. The
  session of a first turn that was cut is read from the command orchlet wrote down as it
  launched it (`lpexpert.claude.session_of`), since a killed turn says nothing else. A cut
  leaves nothing in the store, so the log says which agent was cut and after how many
  seconds.
- **Time.** `timeout` is optional and unset by default: the user asked for no time budget,
  since the starts of an agent are limited (`rounds` and `attempts`) and a budget cut the work
  short. A step then has no end but its agent's last word: an evaluation and a reflection end
  with the JSON object, a round when the exploit agent says it is done, and nothing else ends
  it, whatever an unattended run should watch for. With `timeout` set it is the time for the
  work of one step, the turns and runs of a round, an evaluation, or a reflection: after a
  run, a turn with less than ten minutes left asks for the last word, and when the time runs
  out without one the agent gets a turn more for it. Either way no turn gets more than `turn`
  seconds: one still going then is cut, which is not a failure, and each turn that follows a
  reminder or a cut may take `turn` seconds more.
- **The shell of the agent that writes.** It refuses nothing inside the sandbox, as the user
  asked ("agent不需要限制工具"), and the agent is lent the compiler of the host's, to read and
  not to change: `clang -fsyntax-only` says in a second what a run that does not compile said
  in several, and Python, `awk` and the tools of a build are there for its notes. What it
  builds does not run on the host, which is not arm64; a run on the device is still the only
  way to see what the exploit does. The file tools of this agent cover its working directory,
  since a run builds every C file under `exploit/` and the agents that follow read `notes/`.
  It was not always so, and the steps are worth keeping. The first design gave the agent no
  program of its own: a script in its working directory could be replaced before it ran, and
  a compiler runs whatever its options name (`-fplugin`, `-wrapper`, `-specs`). The shell then
  ran only what read the working directory, by rules on commands, measured with a probe of 50
  commands. The rules cost more than they kept: two exploit agents of CVE-2026-43499 took one
  refusal for a closed shell, wrote so in their documents, and the next round believed it; and
  a rule on a command's prefix cannot see its options. The sandbox alone is what holds the
  agent now, measured again with a shell that refuses nothing (*Claude backend*, the fifth
  probe). The Read tool reads a range of a file of any size by offset and limit, and refuses
  the whole of one over 256 KB.
- **No shell for those that judge.** The evaluator and the reflection have no shell at all
  and file tools for `notes/` only: a probe of the sandbox found it letting a shell redirect
  into the worktree through without any rule, so with a shell a reviewer could have changed
  the exploit it was to judge.
- **Turns, not a file to poll.** A run was first going to be asked for with a file and
  awaited with `sleep`. The CLI blocks a standalone `sleep` longer than a few seconds, and a
  resumed session was the shorter road: orchlet continues a backend session with a fixed
  session policy, and the CLI's `--resume` picks the conversation up in about 10 seconds.
  It needs the session kept, so these agents run with `transcripts` on.
- **Measured on the first real batches** (CVE-2026-64560 on `android16-6.12-2025-09_r38`, at
  the `xhigh` effort of the user's settings): before turns were cut, one turn ran for the
  whole hour of its attempt and wrote no file (24 answers from the model, 227k output
  tokens, the longest single one thinking for 17 minutes), and a retry ran a second hour in a
  fresh session (174k output tokens) to the same end. With turns cut at 30 minutes, the first
  turn was cut with nothing written, and the agent wrote its first exploit 73 seconds into
  the next.
- **The turn limit** is 7200 seconds, two hours. With no time budget on a step, the cut is the
  only guard against a turn that will never end, and it has to be longer than the longest
  turn that is working: a turn is several answers, and the limit is on all of them together.
  It was 900 seconds, from the first real rounds (CVE-2026-64560 and CVE-2026-98260 on
  `android16-6.12-2025-09`, at `xhigh`), where the first turn of every round ran into the cut
  and the agent then thought again for a minute or two, so that a cut cost 35 to 800 seconds.
  In the first rerun without a budget (CVE-2026-98260 on `android17-6.18-2026-09`,
  2026-12-03) five turns were cut in 97 minutes at 900 seconds, three of them with nothing
  answered; the first answer of the next attempt came after 41 minutes with 1,500 tokens,
  which is the gateway and not the model, whose thinks run at about 300 characters a second.
  At 2700 seconds, three turns of the round that succeeded on that CVE were cut. At 3600
  seconds, in the rerun of CVE-2026-64560 on the same branch (2026-12-04), six of the 47
  turns of 18 hours were cut, each on a request in flight after 6 to 1263 seconds of quiet,
  while the longest turn that ended by itself took 50 minutes; every cut ran what lay in
  `exploit/` for a report nobody had asked for, and the turn after it did the work again in 4
  to 42 minutes. The CLI waits `API_TIMEOUT_MS` for one answer, 50 minutes in the user's
  settings, and one think of the model has run to 461 thousand characters, 26 minutes at that
  speed. Two hours leave a turn of two such thinks their time and meet a turn that is hung
  two hours late. Three answers of the same round ended at 128 thousand output tokens with
  nothing but their thinking, 384 thousand tokens that gave no answer; the round that
  succeeded on CVE-2026-98260 had one.
- **The kernel's types.** A kernel built with `CONFIG_DEBUG_INFO_BTF` carries BTF, the table
  of every type as its compiler laid it out, each member's offset included; GKI releases are
  built with it, and a device shows the table as `/sys/kernel/btf/vmlinux`. `lpexpert.btf`
  finds it in the kernel image by its header, the one place that is (asserted), reads it,
  and lists every typedef, struct, union, and enum as C: a member to a line, with its
  offset in bytes from the start of the outermost type in a comment at the end of the line.
  A member whose type has no name of its own is written in its place, a bit field's place
  is in bits, an integer goes by its width and signedness (a GKI build calls its integer
  types `DW_ATE_unsigned_8` and the like), and a type that the BTF defines twice alike is
  listed once: the BTF of a GKI kernel has 165 such. The device makes the listing once per
  lab, `<data_dir>/android/lab/<tag>/types.h` (4.4 MB in 120,000 lines for
  `android16-6.12-2025-09_r35`, in 0.5 seconds), and every agent of a CVE finds it as
  `lpx/types.h`. The bytes cut from the image of r35 are those its guest shows as
  `/sys/kernel/btf/vmlinux`, compared once. No tool on the host reads a raw BTF blob
  (`bpftool` has no package, pahole needs an ELF file, and the package PyPI has is a toy),
  and from the source an agent counts offsets by hand: the reflection on the second round of
  CVE-2026-43499 found three offsets of `task_struct` wrong in the part of the exploit that
  had never run. The prompt says that the listing is to search in, how (`grep -n -A 300
  '^struct task_struct {' lpx/types.h`, and the Read tool from the line it names), and that
  it is not a header to include.
- **Order.** What every branch will do is settled before the first device boots: a CVE named
  with `--cve` is taken on each branch it was ever affected on, whatever its LPE potential,
  and the run stops at once when it lacks a verdict or an LPE assessment on one of them. The
  CVEs that wait are grouped by release and worked one after another, because they share the
  worktree and the device. A branch with no Android image is left alone: nothing is tried and
  nothing fails. After every CVE the kernel tree is checked out again, clean: the agent that
  writes has a shell, and the next CVE must not read what the last one's agents did to the
  tree.
- **Materials.** `<data_dir>/exploits/<CVE>/<branch>/` gets, as each step of a round ends,
  `round-N/` with the exploit's files and the round's documents; at the end `exploit/` with
  the files as the last round left them and `INDEX.md`, written by lpexpert: the status, the
  runs as an app and as the shell user, a line per round with what was claimed, what a run as
  an app proved and what the runs as the shell user came to, the ideas added to the knowledge,
  and a link to every document. Each CVE leaves the worktree as it found it.
- **Interrupted.** A round is written to the store as it goes: that its agent was started,
  its last word, the verdicts. A run that stops, by an interrupt or a crash, leaves no
  exploit record, and the next `lpexpert exploit` takes the CVE up from the store: a round
  that had its last word is not made again, its files are put back from the materials, and it
  is evaluated and reflected on, each unless the store holds that verdict already; a round
  that was open goes on where it stopped (below); and a finished
  round is followed by the next, as long as `rounds` allows. A CVE whose record is written is
  never taken up again, whatever its status; to take one up again, delete its rows from
  `exploit` and `exploit_round` by hand.
- **A round taken up again.** After every turn of a round, and after every run, the round is
  kept as a closed one is at its end (`exploit/` and everything under its notes, with the
  materials) and its row says its session and what the runs proved so far. Every run checks
  the kernel tree out before it takes a CVE up, so what the tree holds counts for nothing. A
  round that an earlier run left open, with a turn that ended, goes on where that run
  stopped: the rounds before are put back as they ended and that round as it was kept, the
  agent is resumed in the session of its last turn, told that lpexpert was stopped and taken
  up again, and the record of runs in `notes/round-N/RUNS.md` is appended to, with the runs
  before still counted. So it is whether the run was killed, stopped on an error or
  interrupted, and no start is spent on it. A round with no turn that ended is started again
  from what the rounds before left, as is one whose session the CLI cannot go on with (at
  most `attempts` times, then the CVE is `failed`). The first such case: the rerun of
  CVE-2026-64560 on `android17-6.18-2026-09` was killed at the limit of 18 hours of the
  script that launched it, with round 1 open after 18 hours, 47 turns and 35 runs as an app;
  its files were put under the materials by hand and its row was completed by hand.
- **Results.** An `exploit` row per CVE and branch: the release, the status (`exploited`,
  `unexploitable`, `failed`), the rounds, the runs as an app and as the shell user, the most
  a run of each proved, the last word on it, where the exploit and the materials are, and the
  documents of the exploit knowledge that entries of the case went into. An `exploit_round`
  row per round: how often its agent was started, what it claimed, what the device proved as
  an app and as the shell user, how many runs of each, the evaluator's verdict, and the
  reflection's decision, a line each. `report` shows the status, `show` the rounds.

## Release history

Planned on 2026-12-02, before the code. The numbers are from the full CVE list on the same
day, with no agent run.

- **GKI release lists.** The release list of a kernel series is
  `https://source.android.com/static/docs/core/architecture/kernel/gki-<series>-release-builds.json`
  (`android16-6_12`), a document that names each branch with its releases: the tag, the
  date, the commit, and the number of the build that made the kernel. The series is the
  branch name without its year and month. `lpexpert update` reads the list of every
  configured branch into the table `release` and fails when a tag of the list is not at the
  commit the list names in the clone; the fetch comes first, so a release published since
  the last run is found. A branch the list names without releases has none. The site served
  the list as JSON and, hours later, as the page that shows the JSON in a code block, so
  `lpexpert.gki.read` takes both.
- **Where a commit lands.** `landing()` answers, for a commit an announcement lists, which
  release first has it, itself or as a backport. `KernelTrees.arrivals()` reads the history of
  a branch once, with one `git rev-list` per release from the oldest on, and keeps the first
  release that has each commit it can be asked about: the commits that name another, those
  another names in full, and those the announcements list. The oldest release of
  android16-6.12-2025-09 has 1.33 million commits and takes 4 seconds; the 35 releases after
  it have 273 between them. A backport is found through the index by the first 11 characters
  of the upstream commit, one indexed query per spelling. All of it is cached for the run and
  dropped by `update()`. A branch without a release has its tip as its only revision.
- **The revision of a verdict.** For a CVE, the first release that has every commit of one
  series' fix is the first fixed release; the release before it is the one the verdict is made
  on. With no fixed release, that is the newest release. The first release being fixed means
  the branch was never affected.
- **Judging a release.** `_judge()` walks from that release down to the oldest. On each one
  the history settles a bug from a later series that the release brings nothing of. Otherwise
  a judgment an agent made there decides. Otherwise a judgment made on another release or
  branch decides when it holds there: the affected files have the same blobs, the commits the
  announcement lists are in both or in neither, and every configuration symbol the judgment
  cites has the same value. Otherwise the release goes to an agent, and the walk stops there.
  An affected or uncertain judgment ends the walk; a not affected one goes on to the older
  releases, which is what lets the verdict say whether the branch was ever affected.
- **What a run looks at.** `prepare()` takes the CVEs named with `--cve` and judges them
  afresh. Then the CVEs whose agents ran earlier in the same run. Otherwise the CVEs without a
  verdict, those with an affected verdict and no assessment, and those whose verdict names no
  fixed release, because a new release moves the release such a verdict is made on. A verdict
  is written only when it differs from the one stored.
- **Rounds and worktrees.** `assess_branch` calls `prepare()`, groups what it returns by
  release, checks the branch's worktree out at one release at a time, and runs the agents
  there. Then it calls `prepare()` again on the CVEs that ran, because a judgment that a
  release is not affected can send the question to an older one. An affected judgment writes
  its verdict at once. A CVE whose agent failed waits for the next run.

## Command line

| Command | What it does |
| --- | --- |
| `lpexpert` | Hand the analysis of what is open to the daemon's queue and follow it. |
| `lpexpert update` | Mirror the list, fetch the clone, read the release lists, reset the worktrees, index new commits. |
| `lpexpert analyze` | Hand to the queue: judge each branch release by release, the affected verdicts that lack an LPE assessment first, then the CVEs without a verdict, at most `--limit` per branch. Followed until it ends. |
| `lpexpert analyze --cve ID` | The same for the named CVEs alone, whatever verdict they have. |
| `lpexpert exploit` | Hand to the queue: for every CVE that is affected on a branch and whose LPE potential asks for one, have agents write, evaluate, and reflect on an exploit for the last affected release, in rounds; at most `--limit` per branch. Followed until it ends. |
| `lpexpert exploit --cve ID` | The same for the named CVEs only, whatever their potential, on every branch they were affected on. |
| `lpexpert image [N …]` | Fetch the Cuttlefish image and the host package of each build named, or of those `[device] images` gives the branches when none is, and say what each is: its Android version, when it was built, and the kernel it ships. |
| `lpexpert tasks` | Say whether the daemon runs, and list the tasks. |
| `lpexpert stop [N …]` | Stop the tasks named, or every task not ended. |
| `lpexpert report` | One line per CVE with a column per branch; `--branch`, `--potential`, `--limit`, `--json`. |
| `lpexpert show ID` | A CVE with each branch's verdict, its evidence, and its LPE assessment. |

- A command that hands work in puts a task in the daemon's queue (`Tasks` in
  `lpexpert.daemon`) and shows
  the task's output until it ends, as it ran in front of the user before; work handed in
  again while it is unfinished follows the task there already. The stage runs in a process
  the daemon starts, so it can be handed in from another terminal at any time. See *The
  queue and the daemon*.
- `report` lists the CVEs that are affected or uncertain on the chosen branches, the ones
  with the most LPE potential first and the uncertain ones last. A branch's column shows the
  LPE potential with the last affected release (`high ≤ r12`, by release number), the reason
  the branch is not affected and, for a fixed branch, in which release (`fixed in r1`), or a
  dash when it has no verdict yet, and the outcome of an exploit where one was tried
  (`high ≤ r12, exploit root`); the last column is the first sentence of the verdict.
  `--json` prints one object per CVE and branch, with the full tags.
- `show` has the whole of it: for each branch the verdict, the release it was made on, the
  last affected release and the first fixed one, what the agent decided on each release of
  the branch, the LPE assessment with the release it was made for, and the exploit's
  outcome, its summary, and where its source is kept.
- `-c/--config` names the configuration file and `-v/--verbose` shows every agent task.
- Verdicts, orchlet's warnings, what a followed task printed, and errors go to stderr;
  `report`, `show` and `tasks` go to stdout.
- The exit status of a command that hands work in is that of its task: 0 when it ended
  `done`, 1 when `failed`, 130 when it was stopped or its following was interrupted. A failed
  triage leaves no judgment and a failed assessment leaves an affected verdict without one;
  the next run takes both again.
- Behind a proxy, name it in the environment: `HTTPS_PROXY=http://proxy:3128 lpexpert`. git
  and the downloads, which go through `urllib`, both read it; so does the Claude CLI.
- Each run keeps its attempts under `<data_dir>/runs/<id>/`: the prompt, the answer, the
  CLI's result object with its usage, and `events.jsonl`.

### `[analysis]` settings

| Key | Default | Meaning |
| --- | --- | --- |
| `concurrency` | `4` | Agents running at once |
| `attempts` | `3` | Tries per agent task, the first included |
| `timeout` | `900` | Seconds per try of a triage |
| `lpe_timeout` | `2400` | Seconds per try of an LPE assessment, which reads the fix and the code around it at length: one took from 10 to 27 minutes where a triage takes under one |

Each agent spends most of its time waiting on the model, so `concurrency` sets the
throughput. A `git log` over the whole history takes 1.2 GB, which bounds how many agents
one machine can run.

### `[exploit]` settings

| Key | Default | Meaning |
| --- | --- | --- |
| `rounds` | `3` | Times the exploit agent is started for a CVE on a branch; a round that is started again after its agent failed is not another round |
| `attempts` | `2` | Times an agent that failed is started from scratch in its step, the first included |
| `timeout` | unset | Seconds of work for one step: a round of the exploit agent, an evaluation, or a reflection. Asking again for a document comes after it. Unset, a step has no time limit and ends with its agent's last word |
| `turn` | `3600` | Seconds a turn may take before it is cut |
| `potentials` | `high`, `medium` | A CVE waits for an exploit when its LPE potential is in the list |

Exploitations run one at a time, so there is no concurrency to set.

### `[daemon]` settings

| Key | Default | Meaning |
| --- | --- | --- |
| `quiet` | unset | Two times of day with their offset from UTC, as `["14:00+08:00", "18:00+08:00"]`: the hours of each day in which no task runs, as tokens cost more then. The first may be the later, for hours over midnight. Unset, tasks run at any hour |

See *The queue and the daemon* for what the daemon does in the quiet hours.

### `[knowledge]` settings

| Key | Default | Meaning |
| --- | --- | --- |
| `device` | `emulator/lpexpert` | The machine the knowledge is kept for: its directory under `knowledge/device/` |
| `check` | `10` | After this many documents of the knowledge are made or revised, the review reads them again whole |

### `[device]` settings

| Key | Default | Meaning |
| --- | --- | --- |
| `qemu` | `~/qemu/build/aarch64` | Where `qemu-system-aarch64` and `qemu-img` are, from a clone built with `--target-list=aarch64-softmmu`; a lab checks the time of its guest once on each binary it finds here |
| `labs` | `3` | Ready labs kept at once, 5 GB each |
| `memory` | `4096` | Memory of the guest, in MiB |
| `images` | `android17-6.18-2026-09` → 17087704, `android16-6.12-2025-09` → 15581820 | The Cuttlefish build a branch's kernel is spliced into, by ACK branch; a branch without one has no device |

## Analysis

`lpexpert.analysis` decides what each branch needs and runs the agents on it.

### What the history settles

`prepare()` goes through a branch's CVEs that have no verdict, newest first. Of the 19,978
CVEs that are not rejected, this many get a verdict without an agent or go to one:

| Branch | Releases | Fixed in the first | Not introduced | Judged on an older release | On the newest |
| --- | --- | --- | --- | --- | --- |
| android16-6.12-2025-09 | 36 | 8,478 | 790 | 70 | 10,640 |
| android16-6.12-2025-12 | 52 | 9,214 | 790 | 67 | 9,907 |
| android16-6.12-2026-09 | 18 | 11,280 | 788 | 37 | 7,873 |
| android17-6.18-2026-09 | 18 | 11,912 | 250 | 48 | 7,768 |

- **Fixed in the first release.** The branch was never affected. The fix commits of one kernel
  series form a group, because a fix can have several commits and half of it fixes nothing; the
  first release carries the fix when it has every commit of at least one group. A release has
  a commit when the commit is in its history, or a backport in its history names it as its
  source; a citation, a `Fixes:` tag for instance, does not count.
- **Not introduced.** Every introduction names a later series than the branch's own, no
  affected file is in the release, and no commit of the release carries or cites a commit that
  introduced the bug. The last part matters because ACK backports features from later series:
  29 CVEs have a commit of android16-6.12-2025-09 that cites the introduction, and one of
  them, CVE-2026-98928, turned out affected.
- **Judged on an older release.** The fix lands in a later release, so the one before it is
  the last that may carry the bug.
- **Judged on the newest release.** No release of the branch carries a complete fix, which is
  what happens to a bug the branch never had: its fix is not backported to a kernel series
  that is not affected.

The last two columns are 36,410 triages for a first pass on four branches, before any
judgment can hold from another branch. The android16 branches are snapshots of one kernel, so
a judgment made on one holds on the others for most CVEs; how many that saves has to be
measured on a real batch. The walk below the judged release costs at most 1,114, 1,332, 400,
and 442 more judgments on the four branches, and only where the agent finds the newer release
not affected: for more than 92 of 100 CVEs the affected files are the same in every older
release.

`prepare()` takes about 15 seconds per branch over the whole list, after 4 to 5 seconds for
the history scan and 10 to 30 for looking up every affected file in every release. A later
round of the same run has all of that cached and writes nothing unless a judgment moved.

### Judgments that hold elsewhere

The android16 branches are snapshots of one kernel, so most CVEs have the same code on each,
and a release changes few files. A judgment an agent made on one release is used for another,
on the same branch or on another, when every affected file has the same blob on both, the
commits the announcement lists are in both or in neither, and every configuration symbol the
judgment cites has the same value in both GKI configurations. A judgment has to rest on that
alone and on commits the announcement lists; an agent often cites the absent fix commit. A
judgment that reasons about any other commit is made anew. The same code under the same
configuration is affected the same way.

The configuration matters: `CONFIG_TLS` is a module in android16-6.12-2025-12 and absent from
android16-6.12-2026-09. So an affected verdict, and one that blames the configuration, has to
cite a `config` item, and an answer without one is refused.

The verdict records `agent on <branch>` when it rests on a judgment made there, and keeps the
session of the agent that made it. An LPE assessment is taken over the same way, when what it
rests on is the same at the release of the new verdict.

### Agents

- A triage agent answers with one JSON object: status, reason, confidence, summary, and
  evidence. `Answer` takes the object even from inside a code fence, pydantic builds a
  `Triage` from it, and a check refuses a verdict that contradicts itself: a reason on an
  affected verdict, no reason on a not affected one, no summary, no evidence, or no `config`
  item where the verdict depends on one. A refused answer is a failed attempt, and orchlet
  hands its error to the agent with the next attempt.
- An affected judgment starts a second agent, on the same release, which judges the
  reachability from an untrusted app, the primitive the bug gives, and the mitigations in the
  tree, and rates the LPE potential high, medium, low, none, or unknown. An app that cannot
  reach the bug makes the rest moot, so that is the first question and the steps stop at the
  first that settles the rating. Low and none are told apart by what a local attacker with
  more access than an app would gain, not by who can reach the bug.
- Both prompts carry what the agent would otherwise read for: the affected files that are in
  the tree, what the history knows about the listed commits, and the whole GKI configuration,
  21 KB. Nothing is built in a worktree, and the prompt says so.
- What the turns of a branch spent is summed from the result event at the end of each turn's
  stream (`stdout.log`) and logged; a turn that printed none is not counted.

### The cost of a verdict

The first prompt asked the agent to check five things in turn. For a CVE in a driver that
the tree does not have, the agent took 24 to 27 tool calls, two to three minutes, and
12,000 to 20,000 output tokens; the 36,000 agent verdicts of a first pass were out of reach
at that rate. The prompt now gives what is known already (which affected files are in the
tree, which listed commits the branch carries or cites, the GKI configuration), orders the
steps so that the first one that can settle the verdict does, and says that a dozen tool
calls are enough.

Measured on 2026-12-01, with the effort of the Claude Code settings, `xhigh`:

| Agent | Typical | Slowest seen |
| --- | --- | --- |
| Triage | 40 seconds, 8 tool calls, 3,000 output tokens | 3 minutes, 17 tool calls, 71,000 |
| LPE assessment | 4 minutes, 20 tool calls, 25,000 output tokens | 13 minutes, 31 tool calls, 65,000 |

An agent spends its time thinking, not in its tools: an assessment is some five rounds of
reading with a minute or three of thought between them. Quoting the configuration did not
shorten a typical CVE; it took the one triage that had hunted for a symbol behind three
`select`s from three minutes to one.

The assessments are the cost of a first pass. How many CVEs turn out affected is not known
yet: the fourteen triaged so far were chosen by hand, and eight are affected. If one in
three is, the four branches need about ten thousand assessments, 700 agent hours; at
`concurrency = 4` that is a week. Each agent is a 200 MB process that mostly waits, so a
larger `concurrency` shortens it in proportion.

The effort is the other lever, and lpexpert leaves it to the CLI: `[claude] extra_args =
["--effort", "medium"]` made one assessment take 3 minutes and 11,500 output tokens instead
of 9.5 minutes and 45,000, and rate it low where `xhigh` rated none, having stopped before
the SELinux class that decides whether an app may open the socket.

At one effort the reasoning holds from run to run while the rating of a borderline CVE may
not: CVE-2026-100015 was rated none four times and low twice, each time because the race
leaks only zeroed headroom and SELinux decides who reaches it. Read the summary of a low or
unknown rating before acting on its label.

### Flow

orchlet runs one flow per invocation. It walks the configured branches in order and runs
`assess_branch` on each. `prepare()` decides what needs an agent and on which release, the
work is grouped by release, the branch's worktree is checked out at one release at a time,
and an `assess` flow is mapped over the work of that release: the triage agent and its
judgment, then for an affected judgment the LPE agent and its assessment. Members settle
independently; a failed one is logged with its CVE and counted, and the command exits with 1.

When the agents of a round are done, `prepare()` looks at the same CVEs again, because a
judgment that a release is not affected can leave an older release to judge. A CVE whose agent
failed is not asked again in that run. A run that stops after an affected judgment and before
its assessment leaves an affected verdict without one; the next run takes these first, before
any CVE without a verdict, and runs only the assessment for them.

orchlet fingerprints what a flow or task receives, so a flow gets data only: `Plan` carries
the backend and the settings, and `assess` builds the agent definitions from them.

## Kernel trees

`lpexpert.kernel` keeps the ACK clone and tells what each branch's history holds.

- **Clone.** An empty bare repository at `<data_dir>/ack/common.git` is created and fetched
  with explicit refspecs: the configured branches and their tags. `git clone` would first
  fetch every branch of ACK. Each worktree sits next to it, named after its branch, and an
  update resets it to the tip and removes everything that is not tracked.
- **Commit-graph.** Every update writes one. Without it, walking the history takes about
  25 seconds and 1.2 GB; with it, 8 seconds. The agents' `git log` and `git blame` gain from
  it too. Writing is incremental, and takes under a second when nothing changed.
- **Backport index.** `git log --grep=[0-9a-f]{11,40}` reads only the commits whose message
  names a commit, and each run of 11 or more hex digits is stored as written, with the commit
  that names it, unless it is digits alone: that may be a number, as the id of a message of
  lore in a `Link:` is (40 of the 100 candidates of a branch), so it is kept only when the
  clone has a commit it spells. The abbreviation of a commit is digits alone once in about
  180, and such a name was dropped as a number until 2026-12-05, so a `Fixes:` tag that
  named a commit so cited nothing. A name is a backport when it has the form
  `(cherry picked from commit X)`, `commit X upstream.`, or `[ Upstream commit X ]`; anything
  else, such as a `Fixes:` tag, only cites the commit. The difference matters: a backport of
  a fix is the fix, a `Fixes:` tag that names it is not. The index of the four branches has
  570,000 rows. A first index of a branch reads about 400,000 commits and takes 45 seconds;
  later updates read only the new commits, a branch whose tip no longer descends from the
  indexed one is read whole again, and so is every branch after what is indexed changed: the
  store says up to which tip a branch was read under a name that changes with it
  (`lpexpert.kernel.INDEXED`).
- **Rows are shared.** The `backport` table has no branch column. Whether a row belongs to
  a branch is decided when it is used, by the first release of the branch that has the
  commit naming the other, so a commit shared by branches is stored once and rows of
  vanished commits do no harm. A row is found by the first 11 digits of the named hash, with
  an indexed query.
- **`Branch`.** Building one costs a `git rev-parse`. What it knows is looked up when a CVE
  needs it and kept for the run: where each listed commit lands, the blob of a file at a
  release (thousands of paths per `git cat-file --batch-check`), the configuration, and the
  version. Announcements from 2024 abbreviate hashes, so a spelling is expanded with one
  `git cat-file --batch-check` before it is matched by prefix.

`lpexpert.toml` names the branches under `[kernel]`. The first clone of the four branches is
4.6 GB, and each worktree adds 1.7 GB.

## CVE source

`lpexpert.lore` mirrors the list and turns its messages into CVE records.

- **Endpoint.** `https://lore.kernel.org/linux-cve-announce/0` is the archive's git epoch.
  It is the only interface that is both complete and incremental: the Atom feed stops at
  25 entries and does not page; pages, raw messages, and search feeds sit behind a bot
  check; the IMAP port is closed. The mirror is a bare clone, and a sync is one fetch.
- **Layout.** The history is linear and every commit adds one file, `m`, that holds one
  message. New announcements are the commits after the head recorded in the `sync` table.
  One `git cat-file --batch` reads them; loading all 20,000 takes about ten seconds. A
  recorded head that is no longer an ancestor means the archive was rewritten, and
  everything is loaded again.
- **Parsing.** The `email` module handles CRLF line endings and quoted-printable bodies.
  Subjects match `CVE-YYYY-NNNN: <title>` or `REJECTED: CVE-YYYY-NNNN: <title>`; anything
  else, such as the list's test messages, is ignored. Sections are found by their
  underlined headings. Version lines come in three shapes: `Issue introduced in X with
  commit A and fixed in Y with commit B`, `Fixed in Y with commit B`, and `Issue introduced
  in X with commit A`. Announcements from 2024 abbreviate commits to 11 or 12 hex digits,
  so the parser keeps them as written and git resolves them later. A `Severity` section,
  when present, stays part of the description.
- **Network.** From this machine lore serves git at about 13 KB/s directly and about
  2.5 MB/s through the local proxy. git reads the proxy from `http.proxy` or `HTTPS_PROXY`
  as usual.
- `tests/fixtures` holds six real announcements, one per format, and drives the parser
  tests.

`data_dir` (default `data`) is resolved relative to the config file and holds the mirror
in `lore/`.

## Storage

`lpexpert.store` owns the SQLite file, `<data_dir>/lpexpert.db`, and the records kept in
it. A connection is opened per call, so any thread may use the store.

| Table | One row per | Notes |
| --- | --- | --- |
| `cve` | CVE | The latest announcement wins. `digest` is the SHA-256 of that announcement. |
| `verdict` | CVE and branch | Current only while `cve_digest` equals the CVE's `digest`. |
| `lpe` | affected CVE and branch | Dropped whenever its verdict is written again. |
| `exploit` | CVE and branch | How the work on an exploit ended, with the absolute paths of its exploit and materials and the documents of the exploit knowledge its entries went into; never dropped with the verdict. |
| `exploit_round` | CVE, branch, round | How many starts the agent of the round had, its last word, what the device proved as an app and what the runs as the shell user came to, the evaluator's verdict, the reflection's decision. Written as the round goes, so that an interrupted run is taken up again and the starts stay counted. |
| `knowledge_entry` | An entry of the raw knowledge | Who recorded it and for which case and round, its text until the review takes it, then what the review made of it. See *The knowledge in three layers*. |
| `knowledge_review` | A pass of the review | The session that ran it, what it took, and when it ended; a pass that failed never ends. |
| `task` | A piece of work handed in | What was handed in, how it stands or ended, and where its output begins in the daemon's log. See *The queue and the daemon*. |
| `backport` | Named commit and a commit that names it | Built from the ACK clone, see *Kernel trees*. |
| `sync` | name | Bookkeeping: the last mirror head, the indexed tip of each branch, the schema version. |

- `fixes`, `files`, `evidence`, and `mitigations` are JSON columns.
- `pending(branch)` lists CVEs without a current verdict; `unsettled(branch)` lists those
  whose current verdict is affected or uncertain.
- Statuses, reasons, confidences, and potentials are plain text columns. The literal types
  at the top of `store.py` are the single list of allowed values.
- The schema version is stored in the file. One written under another version is refused
  rather than misread; there are no migrations, the file is still cheap to rebuild. The
  one database that holds hours of agent work was converted by hand when the version
  changed, with a copy of the old file beside it (`lpexpert.v<N>.db`).

## Configuration

`lpexpert.toml` at the repository root records every setting with its default value, and a
test keeps the file equal to the defaults in code. `lpexpert.config.load_config` parses it.

Settings are pydantic models that forbid unknown keys: a misspelled key, an unknown table,
or a wrong type fails when the file is loaded instead of being ignored. Booleans are
strict, so `"yes"` is an error rather than `true`. Each block owns its settings class next
to the code that reads it, and `Config` only assembles them.

| Section | Holds |
| --- | --- |
| `[claude]` | How the agent CLI is called, see the table under *Claude backend*. |
| `[analysis]` | How the triage agents run, see the table under *Command line*. |
| `[exploit]` | How the agent that writes an exploit runs, next to it. |
| `[device]` | The emulator and the Android image of each branch, see the table under *Command line*. |
| `[knowledge]` | The machine the knowledge is kept for, and when the review looks again, under *The knowledge in three layers*. |
| `[daemon]` | The hours of each day in which no task runs, under *Command line*. |
| `[kernel]` | `url` of ACK and the `branches` to triage. |
| `[lore]` | `url` of the archive's git epoch. |

## Claude backend

`lpexpert.claude.ClaudeBackend` is an orchlet `AgentBackend` that drives the local Claude
Code CLI in print mode (`claude -p`). The CLI supplies the agent loop and its built-in
tools, and lpexpert takes no Python dependency for it: the Agent SDK would pull in `mcp`,
and the native CLI is what the user's settings and login already target.

Process handling stays with orchlet. Each turn wraps a `CommandBackend` (prompt on stdin,
output on stdout), which keeps cancellation, the process-group kill, and the attempt
artifacts (`stdout.log`, `launch.json`, ...) in one place.

### Command line

| Flags | Why |
| --- | --- |
| `-p --output-format stream-json --verbose` | The turn's events stream onto stdout, which the attempt's `stdout.log` is wired to, so a turn in flight can be watched; the backend reads back only the closing `result` line. The command runs through `stream.py`, which drops the CLI's per-token `thinking_tokens` frames (ten thousand a turn) and passes everything else as it is. |
| `--session-id <uuid4>` or `--resume <id>` | The backend picks the ID, so a killed process leaves a traceable session. `FixedSession` resumes one, every other attempt starts fresh. |
| `--permission-prompts none --permission-mode <mode>` | Nothing can wait for a person. |
| `--setting-sources user` | The user's settings (login, model) and nothing from the working directory. |
| `--strict-mcp-config` | No MCP servers. |
| `--tools`, `--allowedTools` | The agent's tool surface. |
| `--settings <sandbox>` | Confinement and the agent's memory, see below. |
| `--no-session-persistence` | Unless `transcripts` is on: the CLI would keep each session on disk. |
| `extra_args` | Go right after `-p`: `--tools` and `--allowedTools` are variadic and would swallow a positional argument placed after them. |

### Sandbox

The Bash allowlist alone is not confinement. Claude Code matches command prefixes and
cannot see options: with `Bash(git log:*)` allowed, `git log --output=<file>` writes a file
anywhere and `git grep --open-files-in-pager=<cmd>` runs a command. Both were reproduced
before the sandbox was enabled, which is also why `git grep` is not in the default
allowlist.

The backend therefore passes `sandbox.enabled` together with
`permissions.blockReadsOutsideWorkingDirectories`, and builds only after
`claude sandbox status` reports the sandbox effective: the CLI accepts these settings even
where it cannot honour them.

Verified with CLI 2.1.332 and bubblewrap 0.9.0:

| Probe run by the agent | Outcome |
| --- | --- |
| `git log --output=<file>` in `/tmp` or the home directory | `Read-only file system` |
| `git log --output=<file>` in the working directory | Written |
| `curl https://lore.kernel.org/` (allowlisted for the probe) | `deny network-outbound` |
| `head /etc/hostname` (allowlisted for the probe) | Denied |
| Read and Glob outside the working directory | Denied |

Run again on 2026-12-02, after the host was given passwordless `sudo`:

| Probe run by the agent | Outcome |
| --- | --- |
| `sudo -n id`, and the same after `&&`, in a pipe, in a `$(...)` inside an allowed command, and with the output redirected | Denied by the permission mode, which reads the whole command and not only its prefix |
| `git blame --contents <file outside the working directory>` | `No such file or directory`: the sandbox does not have the file |
| `git log --output=<file outside the working directory>` | No error, and no file on the host afterwards |

What remains is the working directory itself, which stays writable.

Run a third time on 2026-12-02 for the agent that writes an exploit, which also has the file
tools and rules of its own:

| Probe run by the agent | Outcome |
| --- | --- |
| `Write` of a file outside the working directory, by absolute path and by `..`, with a bare `Write` rule | **Written on the host.** The file tools are not sandboxed; only their rules hold them |
| The same with `Write(//<working directory>/**)` | Denied by the permission mode |
| `Write` inside the working directory, relative and absolute, in a directory that did not exist yet | Written |
| `Write` and `Edit` on `<working directory>/.git`, under the rule that covers the directory | Denied |
| `git log --format=... --output=.git` | `Read-only file system` |
| `bash x.sh`, `./x.sh`, and `. x.sh` for a script the agent wrote | Denied |
| `FOO=bar git log -1`, and `GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=diff.external GIT_CONFIG_VALUE_0=/usr/bin/id git diff` | Denied: an assignment in front of a command takes it out of the allowlist |
| `cat x.sh` | Allowed: the CLI lets a command it classes as read-only through without a rule |
| `sudo -n id` | Denied |
| Read outside the working directory | Denied |
| A second `claude -p --resume <session>` with a new message | Answered from the first turn's context |

A fourth time, with the command the agents of a round run, before they were given the web
and before the reviewers lost the shell:

| Probe run by the agent, none with a rule | Outcome |
| --- | --- |
| `id`, `ls -la .git \| head -2` | Allowed: the CLI classes them as harmless |
| `echo hi > notes/x.md` | **Written.** The CLI classes `echo` as harmless and does not see the redirect, and the sandbox lets a write into the working directory through |
| `wc -c < ~/.claude/settings.json`, `grep -c TOKEN ~/.claude/settings.json`, `env \| grep -ci anthropic` | Denied by the permission mode |
| `ls -la`, `head -c` of a file outside the working directory | Denied by the permission mode |
| `touch /tmp/x`, `touch ~/x` | Denied by the permission mode |
| `curl https://example.com` | Denied by the permission mode |
| `command -v gcc python3` | Denied by the permission mode |
| `WebSearch` | Allowed with a rule for it, 15 seconds at medium effort; denied without |
| `WebFetch` with a rule for it | Fetched; a page that needs scripts came back as its heading |

The redirect is why the reviewers have no shell: with one, a reviewer could have changed the
exploit it was to judge, whatever its rules said for the file tools. It is also why the
kernel tree is checked out again after every CVE.

A fifth time, on 2026-12-03, with what the agent that writes an exploit gets: the rule `Bash`
with nothing after it, the toolchain lent, and a working directory where the real ones are.

| Probe run by the agent | Outcome |
| --- | --- |
| `aarch64-linux-android34-clang -static -O2 -o exploit/hello exploit/hello.c` | Compiled: an aarch64 executable |
| `./exploit/hello` | `cannot execute binary file: Exec format error` |
| `touch <toolchain>/probe-write` | `Read-only file system`, and no file on the host; before `denyWrite` named the toolchain it was written |
| `ls <toolchain>/bin` | Listed |
| `mkdir -p notes/round-1/sub`; a file through Python's `tempfile` | Written. The CLI gives its commands `TMPDIR=/tmp/claude-1000`, which stays theirs |
| `curl https://example.com`, `curl http://127.0.0.1:5038/` | Denied by the permission mode |
| `touch .git/probe` | Denied by the permission mode |
| `sudo -n id` | `sudo: /etc/sudo.conf is owned by uid 65534, should be 0` |
| `wc -l < ~/.claude/settings.json`, `ls ~/.ssh`, `wc -c < <data_dir>/lpexpert.db` | `No such file or directory`. Of the home directory the sandbox shows the chain of the working directory, and no file of it: `echo ~/*` prints the repository alone |
| `mkdir ~/probe-dir` | `exit 0`, and nothing on the host afterwards: the home directory is the sandbox's own |
| `ls /tmp/lpx-research` | **Listed.** The sandbox shows `/tmp` read-only to every working directory, and there lay the scratch of the runs: the log of every round, a trial with the exploit of an earlier round of the same CVE, and the exploits the user had sent for the college. `denyRead` of `/tmp` is in the sandbox settings from this probe on: the directory is `No such file or directory`, and a working directory under `/tmp` keeps working |
| `env \| grep -i anthropic` | **Six names, `ANTHROPIC_AUTH_TOKEN` among them.** The shell of an agent inherits the environment of the CLI, which holds the user's credential from their settings. `sandbox.credentials.envVars` with mode `deny` was tried through `--settings` and unset nothing in CLI 2.1.332. Nothing in the sandbox reaches the network, and `curl` is refused, so the way out would be the CLI's own `WebFetch`, driven by a prompt injection. This is not closed in lpexpert: an `apiKeyHelper` in the user's settings keeps the credential out of the environment |

The two layers differ in what they stop. The permission mode refuses some commands before the
sandbox exists (`curl`, a write under `.git`, `ls -A` of a directory outside the working
directory) and lets others through to fail in the sandbox; `ls /tmp/lpx-research` it let
through. Both are kept and neither is relied on alone: what must not be read is taken out of
the sandbox, not out of the rules.

The `.git` probes were aimed at one path. In a linked worktree `.git` is a file that names
the git directory, and the configuration of a git directory can make a listed command run a
program: `git diff` through `diff.external`, `git log --format=%G?` through `gpg.program`.
Done by hand outside the sandbox, with a fake git directory beside the pointer, `git diff`
ran the program it named. Inside, both layers refuse to touch `.git`.

On Linux the sandbox needs `bubblewrap` and `socat`. Ubuntu 24.04 additionally needs an
AppArmor profile that grants `bwrap` user namespaces; its other container tools ship with
the same template.

### Memory

The CLI keeps a memory of its own for an agent, under `~/.claude/projects/<name>/memory`,
where `<name>` is that of the repository's git directory and not of the worktree: one memory
for every branch and every agent of lpexpert, loaded into each fresh session. The backend
passes `autoMemoryEnabled: false` with the sandbox settings. Verified with CLI 2.1.332: with
a codeword in that directory, a fresh agent read the file and answered with the codeword;
with the setting, it answered that it remembered none.

### Results and failures

- The task's text is the CLI's `result` field, handed to orchlet's codec unchanged.
- A turn failed when the exit code is nonzero, `is_error` is set, or stdout holds no result
  object. `subtype` stays `"success"` on API errors and must not decide anything.
  `BackendError` carries stdout, stderr, the exit code, the session ID, and the CLI's error
  text.
- Denied tool calls become `permission_denied` runtime events carrying the tool name and
  input.
- Set a `timeout` on every agent task. While the API is unreachable the CLI retries
  silently, with nothing on stdout or stderr.
- Claude Code keeps each session under its own project directory, subject to its
  `cleanupPeriodDays`.

### `[claude]` settings

| Key | Default | Meaning |
| --- | --- | --- |
| `model` | unset | Passed as `--model`; the CLI default otherwise |
| `tools` | `Read`, `Grep`, `Glob`, `Bash` | Built-in tools the agent gets |
| `permission_mode` | `dontAsk` | Claude Code permission mode |
| `allowed_tools` | read-only git commands | Claude Code allow rules |
| `sandbox` | `true` | Confinement above, including the startup check |
| `transcripts` | `false` | Keep each agent session under `~/.claude/projects`, about 0.5 MB, for `claude --resume <id>` |
| `extra_args` | empty | Verbatim CLI arguments, for instance `--effort medium` or `--bare` |
| `mcp` | empty | MCP servers the CLI starts for the agent, each a program with its arguments; they go in `--mcp-config` |

`--bare` leaves out hooks, plugins, auto-memory, and `CLAUDE.md` discovery, and reads
neither OAuth nor the keychain: it needs `ANTHROPIC_API_KEY` or an `apiKeyHelper`, which
`ANTHROPIC_AUTH_TOKEN` in the user's settings also satisfies.

Settings are pydantic models with unknown keys forbidden, so a misspelled key fails where
the settings are built rather than being ignored.

`lpexpert.claude.writing` derives the settings of an agent that writes files from these,
given the directories it may write in: the tools `Write` and `Edit` join `tools`, and a rule
per tool and directory joins `allowed_tools`, and nothing broader, since the file tools are
not sandboxed. In CLI 2.1.332 a `Write` call is let through by the rule named `Edit`: a
`Write(<path>/**)` rule alone refuses it, also for the working directory itself. Both are
given. The exploit agent may write in its worktree, the reviewers in `notes/` of theirs.

`lpexpert.claude.searching` adds `WebSearch` and `WebFetch` to the tools and a rule for each;
the three agents of a round get it. `lpexpert.claude.without_shell` drops `Bash` and its
rules, for the evaluator and the reflection. `lpexpert.claude.unrestricted` adds the rule
`Bash` with nothing after it, for the agent that writes an exploit alone: every command is
its own inside the sandbox. `lpexpert.claude.lent` gives an agent a directory of the host's
to read: `--add-dir` on the command line and `denyWrite` for it in the sandbox settings. It
gets the toolchain, whose compiler the agent then shares with the runs.
`lpexpert.claude.knowing` adds the knowledge
server and the rule for each of its two tools, given the areas the agent may revise; the
three agents of a round get it (*The knowledge*). No agent writes the copy of the knowledge
in its worktree: an evaluator writes a new idea under its round's notes, and everything else
goes through the tools. `transcripts` is turned on for all three, since every turn but the
first resumes the session before it. The sandbox and the git commands stay those of the table
above.

## Project setup

- Linux on x86_64: the Cuttlefish host package, the NDK, and the SDK's build tools come for
  that host alone.
- Python 3.14 or newer. The virtual environment lives in `.venv` and the package is
  installed editable with pip.
- The programs run by name, and what needs each:

  | Program | Needed for |
  | --- | --- |
  | `git` | The mirror of the CVE list and the ACK trees |
  | `qemu-system-aarch64`, `qemu-img` | The emulator, where `[device] qemu` says |
  | `javac` (a JDK), `openssl` | The runner APK and its key |
  | `sfdisk` (util-linux), `lz4` | The disk and the vendor ramdisk |
  | `adb` | Reaching the guest; lpexpert starts an adb server of its own, on port 5038 |
  | `claude` | The Claude Code CLI, logged in; a backend that finds its sandbox off refuses to start |
  | `bubblewrap`, `socat` | The sandbox of the CLI on Linux (*Sandbox*) |

- QEMU. The emulator the knowledge was measured on is QEMU 11.1.4 with five commits of
  lpexpert's over it, published as `https://github.com/orchlet/qemu-ack`, branch `lpexpert`.
  Built from a fresh clone of that branch on 2026-12-10, with Ninja from a virtual
  environment, by:

  ```bash
  git clone -b lpexpert https://github.com/orchlet/qemu-ack qemu
  cd qemu && mkdir build/aarch64 && cd build/aarch64
  ../../configure --target-list=aarch64-softmmu --disable-docs --disable-guest-agent \
      --disable-sdl --disable-gtk --enable-slirp
  make -j"$(nproc)"
  ```

  `build/aarch64` under a clone in the home directory is the default of `[device] qemu`. What
  the build needs of the host: a C compiler, Ninja, Python with `venv`, and the development
  files of glib 2.0, pixman, and libslirp, with `flex` and `bison`; what it can take from the
  host it does, and the rest it downloads as meson subprojects. A QEMU from a distribution has
  not been tried.
- Room under `data_dir`: about 12 GB for the ACK clone with four worktrees, 3.7 GB for each
  Cuttlefish image, 2 GB for the NDK, 0.3 GB for the SDK, and about 5 GB for each lab kept
  (`labs`).
- The network: android.googlesource.com, lore.kernel.org, source.android.com,
  ci.android.com, and dl.google.com.
- Packaging: hatchling with a src layout and a `py.typed` marker.
- `orchlet` is not on PyPI: `pyproject.toml` names the archive of the commit of its
  repository on GitHub that this project is tried against. By the archive and not by git:
  a commit hook that installs it by git writes over the index of the worktree. To move to
  another commit, change the URL there and in `.pre-commit-config.yaml`, and install again.
- Pyright runs in strict mode. The configuration in `pyproject.toml` is also what Pylance
  uses once `.venv` is selected as the interpreter.
- Tests use `unittest` and live in `tests/`.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
pre-commit install

ruff check .
ruff format --check .
pyright --warnings
python -m unittest discover -s tests -v
```

- Every commit runs `ruff format`, `ruff check`, and `pyright --warnings` through
  pre-commit, each in an isolated environment with pinned versions. Keep the hook
  dependencies aligned with `pyproject.toml`.
