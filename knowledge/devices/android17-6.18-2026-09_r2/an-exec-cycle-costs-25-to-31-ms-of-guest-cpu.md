# An exec cycle costs 25 to 31 ms of guest cpu

**Measured on the emulator as it was.** It was made faster on 2026-12-05: every read of the virtual
counter had taken the lock of the emulator, and a thread that found that lock taken was put to sleep at
once.

By `bench/costs.py` an exec of a static binary of 9 MB, again and again from the thread that leads,
costs 7.9 ms of the time of its process on its cpu on the emulator as it is, and 10.6 ms on the one as
it was. An exec from a thread that does not lead, which waits for the leader to go, is the cycle this
document counts; what it costs on the emulator as it is was not measured again. A fork with its exit
and its wait costs 3.6 ms where it cost 6.5.

A helper with three file descriptors (two pipes and its own binary, a static aarch64
executable of about 700 KB), whose non-leader thread calls execve on that binary again and
again: one cycle takes 25 to 31 ms of guest cpu time. The time is CLOCK_PROCESS_CPUTIME_ID,
read by the new image and summed per pass by the owner thread.

Shown by run 26 (743 execs in 149 passes, 25-28 ms each) and run 27 (709 execs in 140
passes, 26-31 ms each), as the app, with the helper forked from a spawner process that holds
no socket.

Before run 26 the helper was forked from the process that held 28,000 sockets and every exec
closed them all: 3.3 execs per pass. Without them: 5.0 per pass of 190 ms. So the closing of
the descriptors was not the main cost; the cycle is the exec itself under emulation.

What it gives: about 37 exec events per second of helper cpu, and about 26 per second while
a racer arms its timers on the same cpu, since the helper then has about 70 % of the cpu.
The rate of exec events bounds the rate of wins of the race that needs them (WORK.md).

## Later runs: where the rest of the time is not

- With the owner thread kept out of the way while the helper execs (demoted to nice 15, a
  poll of 5 ms): 18.0 to 18.8 ms a cycle, 9.2 to 9.6 execs in a pass of 195 ms (runs 29 to
  32).
- With the path an image runs cut to raw syscalls (no readlink of its path, nothing built
  from the arguments, the clone as one system call in assembly): 16.8 to 18.9 ms a cycle,
  9.4 execs a pass (run 37). So the start of the image and the first page faults are a
  small part: a smaller image would not make the cycle much shorter.
- A leader that spins instead of sleeping (run 33: its wait was a refused ioctl) costs the
  next exec 3 ms more: 21.0 to 22.6 ms a cycle, 8.6 execs a pass. The leader shares the cpu
  with the image that replaces it until the exec kills it.
- With 1016 timers a racer, a pass of about 100 ms: 17.2 to 18.8 ms a cycle, 5.5 execs a
  pass and 8.3 a second over the run (run 40); with 2040 and a pass of 190 ms it was 9.2 a
  pass and 7.3 a second (run 39).
- With a blocker thread on the cpu of every racer (run 41), which makes the pass of 1016
  deletes last 376 ms: 12.9 execs a pass; a cycle costs 21.2 to 22.4 ms there (every
  thread of the run was 15 to 70 % slower per call than in run 40); over the run 7.6 execs
  a second. More execs in a pass, as many per second.
