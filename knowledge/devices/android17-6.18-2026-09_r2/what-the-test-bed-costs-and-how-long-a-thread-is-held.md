# What the test bed costs, and how long a thread is held

The device an exploit runs on here is Android in QEMU, emulated: the host is x86 and the kernel is
arm64, so every instruction is translated and no hardware helps. The emulator was made faster on
2026-12-05; the documents of this device written before that day say so where their numbers moved.
What follows is the speed of the emulator as it is, beside that of the one as it was.

## How fast

Measured in the guest with `bench/costs.py`, each alone in a loop on one cpu, on 2026-12-05,
on the emulator as it is and on the one as it was, QEMU 11.1.4 unmodified, which was made faster
that day.
The costs were measured on the lab of android17-6.18-2026-09_r13, the same image and kernel
series as this one's.

| What | As it is | As it was |
| --- | --- | --- |
| getpid | 3.7 us | 3.6 us |
| open and close of /proc/self/status | 27.3 us | 31.3 us |
| socketpair, send, recv and close | 137.6 us | 136.3 us |
| mmap and munmap of a page | 21.8 us | 21.8 us |
| mmap, the first touch of the page and munmap | 60.0 us | 165.5 us |
| madvise(MADV_DONTNEED) of a page and the fault again | 27.6 us | 111.5 us |
| fork, exit and wait | 3.6 ms | 6.5 ms |
| sched_yield | 5.9 us | 5.9 us |
| a thread waking another through a socket, and the answer | 171.1 us | 231.5 us |
| a futex wake of another cpu and the wake back | 157.6 us | 340.1 us |
| timer_create and timer_delete | 13.7 us | 13.4 us |
| a store of one cpu as seen by another | 0.10 us | 0.18 us |
| a loop in registers | 438 millions of turns a second | 461 millions of turns a second |
| mprotect over 8192 VMAs, none holding a page | 49 ms | 62 ms |
| MADV_DONTNEED of 16 MB and the first touch of every page again, a byte a page | 53 ms | 56 ms |
| MADV_DONTNEED of those 16 MB | 73.9 us | 60.5 us |
| mprotect of 1 GiB and 64 KiB, none holding a page: a flush of the address space | 5.1 us | 5.5 us |
| an exec of this static binary, again and again, by the time of the process on its cpu | 7.9 ms | 10.6 ms |

- **The virtual CPUs run in parallel.** A store made on one is seen on another in the time a
  cache line takes on a phone: a race between two threads is a race, and nothing of it is
  serialized by the emulator.
- **Everything else is from ten to a hundred times slower than on a phone**, by the call: a
  syscall 4 us, a page fault 60, a thread waking another 158 for the
  round trip, a fork 3.6 ms.
- **A window in instructions keeps its size, a window in time does not.** Between two loads
  of one thread as many instructions pass as on a phone. A timer set for ten microseconds, a
  sleep of a millisecond, the tick of four milliseconds, last as long as ever while the code
  around them runs that many times slower: a callback that was to land after a function
  returns now lands before. Constants of timing tuned on a phone are wrong here, and ones
  tuned here are wrong on a phone. Tune here, and say in the document which numbers are
  timing.
- **Fewer tries.** The cheapest call of a race costs tens of microseconds here: a million
  attempts take the better part of a minute. One attempt is not a failure.
- **The tick.** It comes every four milliseconds of wall-clock, in which the guest runs a loop
  of 438 millions of turns: fewer instructions than a
  phone would run, so a preemption lands in a given stretch of code more often per try, and
  each try takes longer.
- **The numbers move.** The host is a virtual machine and others work on it: on the lab of
  the other branch, the same day, the same loops cost up to twice as much. Measure before
  relying on a ratio, in the run that uses it.
- **A stride of a pointer chase, the time of a cache miss, a branch** are those of the host's
  CPU as the emulator schedules them, not of a phone's: a side channel of timing says
  something else here, and an oracle built on a threshold has to find its threshold here.

## How long a busy thread is held

A loop that reads the virtual counter every 64 turns, pinned to its cpu, measured with
`bench/holds.py` for 3 seconds, by the median over the threads: on the emulator as
it is, and in brackets on the one as it was. A hold is a gap between two reads of the counter
longer than the loop takes.

| cpus busy | a turn | held 5 to 50 us | held 50 us to 5 ms | holds of 300 to 1000 us | the longest hold |
| --- | --- | --- | --- | --- | --- |
| 1 | 5.6 ns (8.3) | 1.3 %, 1,040 a second (6 %, 3,483) | 6.8 % (17.0 %) | 61 a second (161) | 105 ms (116 ms) |
| 2 | 5.8 ns (9.9) | 1.1 %, 959 a second (7 %, 3,946) | 6.2 % (14.7 %) | 48 a second (140) | 114 ms (117 ms) |
| 4 | 6.1 ns (19.1) | 1.1 %, 963 a second (12 %, 8,522) | 4.8 % (17.3 %) | 29 a second (193) | 1 ms (1 ms) |
| 7 | 6.9 ns (55.4) | 1.1 %, 1,007 a second (48 %, 27,269) | 6.9 % (25.4 %) | 77 a second (232) | 2 ms (3 ms) |

What is left comes from the guest: its timer tick, 250 a second on each cpu, and what Android
does in the background. As it was, the emulator held a thread beside six others, in waits for
the lock it took for every read of the clock, for half of the time on the Android 17 image and
three quarters on the Android 16 one. A thread that must be delayed between two instructions by
something outside the guest, where interrupts are off and a spinlock is held, is delayed by
these holds alone.

## What made it faster

The build of QEMU gained nothing: built for release, with the highest optimization and
link-time optimization, it ran the same within the noise of the host. What gained was in the
emulator, on 2026-12-05: the counter is read without the lock of the emulator, a thread tries
that lock a hundred times before it sleeps on it, and the thread of a cpu that halted waits
200 us for what wakes it. A loop that reads the clock runs as fast beside six others as alone,
where it ran eight to eleven times slower. The numbers above are on that emulator; the second
column of each table says what the one before it cost.

