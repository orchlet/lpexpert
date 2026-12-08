# An exec cycle of a static binary from a thread that does not lead costs 17 to 31 ms of guest cpu

**Measured on the emulator as it was.** Since then it was made faster: every read of the virtual
counter had taken the lock of the emulator, and a thread that found that lock taken was put to sleep at
once.

By `bench/costs.py` an exec of a static binary of 9 MB, again and again from the thread that leads,
costs 7.9 ms of the time of its process on its cpu on the emulator as it is, and 10.6 ms on the one as
it was. A fork with its exit and its wait costs 3.6 ms where it cost 6.5. What an exec from a thread
that does not lead costs on the emulator as it is was not measured again; the numbers below are for
the one as it was.

## The cycle

A process with three file descriptors (two pipes and its own binary, a static aarch64 executable of
about 700 KB), whose non-leader thread calls execve on that binary again and again: one cycle takes 25
to 31 ms of guest cpu time (743 execs in 149 passes at 25-28 ms each, 709 execs in 140 passes at
26-31 ms each). The time is `CLOCK_PROCESS_CPUTIME_ID`, read by the new image and summed over each
pass. Measured as the app, with the exec'ing process forked from a process that holds no socket, and
the thread that feeds it at nice 0, polling every millisecond. A pass is one batch of such cycles
between two rests.

That is about 37 exec cycles a second of the exec'ing process's cpu time, and about 26 a second while
another thread works on the same cpu, since the exec'ing process then has about 70 % of the cpu.

## What changes it

- **The descriptors of the parent.** A process forked from one that held 28,000 sockets has every exec
  close them all: 3.3 execs a pass, where one forked from a process without sockets makes 5.0 in a
  pass of 190 ms. The closing of the descriptors was not the main cost; the cycle is the exec itself
  under emulation.
- **A thread that feeds the execs at a lower priority.** With the feeding thread at nice 15 and
  waiting 5 ms between execs: 18.0 to 18.8 ms a cycle, 9.2 to 9.6 execs in a pass of 195 ms.
- **The start of the image.** With the path an image runs cut to raw syscalls (no readlink of its
  path, nothing built from the arguments, the clone as one system call in assembly): 16.8 to 18.9 ms
  a cycle, 9.4 execs a pass. So the start of the image is a small part of what this binary costs;
  what an image of three pages costs is in an-app-may-not-exec-a-memfd-of-its-own.md.
- **A leader that spins instead of sleeping** (its wait was a refused ioctl): the next exec costs
  3 ms more, 21.0 to 22.6 ms a cycle, 8.6 execs a pass. The leader shares the cpu with the image
  that replaces it until the exec kills it.
- **Other work on the same cpus.** With 1016 timers deleted by other threads in a pass of about
  100 ms: 17.2 to 18.8 ms a cycle, 5.5 execs a pass and 8.3 a second over the time measured; with 2040
  deleted in a pass of 190 ms: 9.2 a pass and 7.3 a second. With a nice-0 thread that sleeps and
  spins on the cpu of every other thread, which makes a pass of 1016 deletes last 376 ms: 12.9
  execs a pass; a cycle costs 21.2 to 22.4 ms there (every thread was 15 to 70 % slower
  per call than without); 7.6 execs a second over the time measured.
