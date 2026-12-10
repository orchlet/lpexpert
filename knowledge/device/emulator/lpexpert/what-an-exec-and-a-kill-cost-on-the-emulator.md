# What an exec and a kill cost on the emulator

What an exec costs on the emulator, by the image that is exec'd and by the thread that execs,
what a kill costs, how long the taking of the tgid of a leader takes after its last descriptor
closes, and when the old tid of a thread that execs stops answering. That the exec'ing thread
takes the number of the leader when the leader is a zombie is the kernel's ("An exec from the
second thread kills the leader and takes its number when the leader is a zombie", under
android17-6.18-2026-09_r2); that the app may exec a memfd of its own while the policy is
permissive is the image's ("A process of the app once the policy is permissive: the context of
the shell domain, what is read and opened, and what the log shows", "A process of the app once
the policy is permissive, and once the policy is unloaded"). Measured on the kernel of
android16-6.12-2025-09_r38 in the image
`aosp_cf_arm64_only_phone-userdebug-15581820`, and on the kernel of android17-6.18-2026-09_r2
in the image `aosp_cf_arm64_only_phone-userdebug-17087704`; the tid, on the kernels of
android16-6.12-2025-09_r39 and android17-6.18-2026-09_r13 in the same two images. The cycles a
second are what decide how many wins a time gives ("How often the race between a pid lookup and
a sighand lock is won against a non-leader exec").

## On the kernel of android16-6.12-2025-09_r38

- **An exec of a static binary of the size of the program of the test** (the image is at
  `main()` 26 ms after the exec was entered once the device lies still, as the app): 17.3 ms
  of cpu for it (user 3.9 ms, system 11.6 ms), 106 minor faults, 1.6 voluntary and 3
  involuntary switches. The pipes that the image hands over were sent 5 ms later. In the
  first seconds after the snapshot, as root: 57 to 145 ms from the exec to `main()`, 19 to
  22 ms of cpu.
- **Where that time goes.** As the app, over 1770 to 1788 execs on each of
  three cpus once the device lies still: `main()` 28.9 to 32.7 ms after the exec was entered,
  and the first constructor of the image 26.7 to 31.7 ms after it. So 26 to 32 ms are spent
  before the first constructor (the exec in the kernel, then what the library does before the
  constructors), and 1 to 2 ms after it. The cpu time of the thread at the entry was 18.5 to
  18.7 ms (user 4.1 to 4.3 ms, system 12.5 to 12.8 ms), with 110 minor faults.
- Over 412 to 810 execs on each of three cpus in the first minute after the app started:
  `main()` 39 to 59 ms after the exec was entered, and the first constructor 35 to 55 ms after
  it; the cpu time of the thread 16.8 to 19.1 ms.
- **An exec of a small image in a memfd** (4352 bytes, no library): as the app, with the
  policy permissive, a thread exec'd it with `execveat()` (an empty path and `AT_EMPTY_PATH`
  on a descriptor of the memfd that was still open for writing) about 3000 times in 13 s on
  three cpus. A cycle around such an exec (the image made ready again, the kernel's text
  patched before it, a call of about 0.3 to 1 ms) took 13.4 to 13.8 ms. One cycle with the
  image of the program as what is exec'd took 28 to 31 ms once the device lies still and 38 to
  55 ms in its first minute.
- **A process killed with SIGKILL** was waitable 1.2 ms after the kill as the app, 5.3 ms
  and 34 ms as root.
- **A process killed with SIGKILL while one of its threads was in an exec** ended 1.2 to
  8.7 ms after the kill (the image of the size of the program of the test) and 3.9 to 11.8 ms
  after it (the small image in a memfd), as the app.

## On the kernel of android17-6.18-2026-09_r2: an exec from a thread that does not lead

**Measured on the emulator as it was.** By `bench/costs.py` an exec of a static binary of
9 MB, again and again from the thread that leads, costs 7.9 ms of the time of its process on
its cpu on the emulator as it is, and 10.6 ms on the one as it was. A fork with its exit and
its wait costs 3.6 ms where it cost 6.5. What an exec from a thread that does not lead costs
on the emulator as it is was not measured again; the numbers below are for the one as it was.

A process with three file descriptors (two pipes and its own binary, a static aarch64
executable of about 700 KB), whose non-leader thread calls execve on that binary again and
again: one cycle takes 25 to 31 ms of guest cpu time (743 execs in 149 passes at 25-28 ms
each, 709 execs in 140 passes at 26-31 ms each). The time is `CLOCK_PROCESS_CPUTIME_ID`, read
by the new image and summed over each pass. Measured as the app, with the exec'ing process
forked from a process that holds no socket, and the thread that feeds it at nice 0, polling
every millisecond. A pass is one batch of such cycles between two rests.

That is about 37 exec cycles a second of the exec'ing process's cpu time, and about 26 a
second while another thread works on the same cpu, since the exec'ing process then has about
70 % of the cpu.

What changes it:

- **The descriptors of the parent.** A process forked from one that held 28,000 sockets has
  every exec close them all: 3.3 execs a pass, where one forked from a process without
  sockets makes 5.0 in a pass of 190 ms. The closing of the descriptors was not the main cost;
  the cycle is the exec itself under emulation.
- **A thread that feeds the execs at a lower priority.** With the feeding thread at nice 15
  and waiting 5 ms between execs: 18.0 to 18.8 ms a cycle, 9.2 to 9.6 execs in a pass of
  195 ms.
- **The start of the image.** With the path an image runs cut to raw syscalls (no readlink of
  its path, nothing built from the arguments, the clone as one system call in assembly): 16.8
  to 18.9 ms a cycle, 9.4 execs a pass. So the start of the image is a small part of what
  this binary costs.
- **A leader that spins instead of sleeping** (its wait was a refused ioctl): the next exec
  costs 3 ms more, 21.0 to 22.6 ms of cpu a cycle where a sleeping one leaves 18.0 to 18.8,
  and 8.6 execs a pass where it leaves 9.2 to 9.6. The leader shares the cpu with the image
  that replaces it until the exec kills it.
- **Other work on the same cpus.** With 1016 timers deleted by other threads in a pass of
  about 100 ms: 17.2 to 18.8 ms a cycle, 5.5 execs a pass and 8.3 a second over the time
  measured; with 2040 deleted in a pass of 190 ms: 9.2 a pass and 7.3 a second. With a nice-0
  thread that sleeps and spins on the cpu of every other thread, which makes a pass of 1016
  deletes last 376 ms: 12.9 execs a pass; a cycle costs 21.2 to 22.4 ms there (every thread
  was 15 to 70 % slower per call than without); 7.6 execs a second over the time measured.

As it was, one exec cycle of a static binary (`execve` of `/proc/self/exe` from a thread):
35-47 ms.

## On the kernel of android17-6.18-2026-09_r2: a big image against an image of three pages

**Measured as the app, with the policy enforcing.** A process of two threads whose second
thread execs, so that each cycle of the process is one exec. The image is the app's own, a
static executable of about 800 KB, or an image of 4352 bytes in a memfd (three pages). Four
such processes at a time, each helped by two threads of the app on another cpu.

- A cycle of the big image is 32 to 34 ms late after the start and 44 to 71 ms in its first
  30 s: 94 to 130 cycles a second for four processes (22 to 31 a second for each, late in
  the time measured). A cycle of the small image is 4 to 5.5 ms: 337 a second for four, and
  four processes of it are made in 0.4 s.
- The start of the big image is what costs: `main()` comes 21.8 to 23.0 ms after the exec was
  entered, and the cpu time of the thread there is 17.8 to 18.1 ms (user 4.2 to 4.3, system
  11.9 to 12.0), with 107 minor faults. Where the time goes (the kernel's exec, the faults,
  the start of the C library) was not measured.
- Around the exec, in a cycle of the big image: from the leave of the thread that execs to
  its entry into the exec 2.5 to 6 ms (a thread that polls a word with sleeps of 50 us loses
  the rest: a timer of the guest is met half a millisecond to milliseconds late, and a wait
  that is woken, `waitid` or a futex, takes under a millisecond); from `main()` to the making
  of the thread that will exec next about 1 ms; 32 pipes 3.5 to 5 ms (130 us each); their
  read ends sent over a unix socket 0.5 to 1 ms; from the exec entered to the closing of the
  last descriptor of the old leader 2.0 to 2.7 ms.
- `execveat` on the memfd answers errno 0 and the image runs: 4045 to 5364 us of cpu an exec
  cycle, where the program's own binary takes about 20000.
- What a small image costs: with an image of three pages and raw system calls an exec cycle
  costs 4.2 to 5.5 ms of guest cpu where the 800 KB binary costs 17 to 34 ms, and a thread
  that execs makes 61 cycles a second against 11.

## On the kernel of android17-6.18-2026-09_r2: how long the taking of the tgid takes

A process of two threads execs in the second: the first (the leader) is killed by the exec,
and the exec'ing thread takes the number of the leader when the leader is a zombie. The
leader held thirty-two pipes; at its death they are closed from the last to the first, and
the closing of the first one is the last mark before the taking.

With the leader killed a few microseconds after it entered a blocking call, the taking came
101 / 161 / 217 / 367 / 834 us after the closing of that pipe was seen (least / 5 / 25 / 50 /
75 / 95 per cent; 12290 attempts, the shell user, probes on the road of the leader adding
about 50 us). With the same leader killed after a wait of fifty milliseconds in the same
call, the taking came 946 / 1020 / 1225 / 1345 / 1753 / 2862 / 4545 us after it (2597
attempts): never under 946 us.

What differs is the time the leader spent asleep before it was killed. A thread that was just
running is quick to die; why one that slept is slow was not measured (its pages may have left
the table of its cpu).

## On the kernel of android16-6.12-2025-09_r38: an exec by a thread woken for it

In the first minute after the app starts, as the app: **an exec of a static binary by a thread
woken for it**: the tids are exchanged 1 to 7 ms after the wake in most, 16 and 25 ms at
times, 250 ms once.

## When the old tid stops answering

- On the kernel of android16-6.12-2025-09_r39: once the tids were exchanged the old tid
  answers `ESRCH` to `tgkill()`. Measured: 0.9 to 13 ms after the thread was given its exec,
  in a process of root's groups and in an app's.
- On the kernel of android17-6.18-2026-09_r13: the tid of an exec'ing thread stops resolving
  (`ESRCH`) 0.03 to 70 ms after the exec began.
