# What the test bed gives away, and how fast it runs

The device an exploit runs on here is Android in QEMU, emulated: the host is x86 and the
kernel is arm64, so every instruction is translated and no hardware helps. The kernel is the
official image of the release and the system is Cuttlefish's. What follows is what differs
from a phone; the emulator was made faster on 2026-12-05, and the speed is that of the emulator
as it is, beside that of the one as it was.

## What every run has

- **One snapshot.** Every run starts from the same snapshot of the device. The kernel is
  at the same slide of KASLR in every run, and the state of the kernel at the start, which
  cache is how full and what lies where, is nearly the same. The slide belongs to the lab: a
  lab built again has another one.
- **The kernel's log is in the report.** An oops prints the registers, with addresses. An
  address read from the report is the test bed's and not the exploit's: a run that uses one
  shows what the exploit does once it has an address, and nothing more. What counts is what
  an app got for itself: a leak it made, a pointer the kernel wrote for it, a table it can
  address without knowing the slide.
- **The machine**: 8 CPUs, 3914 MB of RAM, one zone of DMA32 and one of Normal, no CMA, swap
  through zram.
- **A run as an app**: an app with no permission but the Internet starts the exploit; its
  working directory is `/`; what it prints is kept, the first 64 KiB; the run ends when the
  exploit exits, and what it left running is killed then, or when the device stops it.
- **A run as the shell user**: uid 2000 in `u:r:shell:s0`, with the working directory
  `/data/local/tmp/lpx`, where the exploit itself is. On this userdebug image the shell user
  becomes root with `/system/xbin/su`, which is why such a run is for looking only.

## How fast

Measured in the guest with `bench/costs.py`, each alone in a loop on one cpu, on 2026-12-05,
on the emulator as it is and on the one as it was, QEMU 11.1.4 unmodified, which was made faster
that day.
The costs were measured on the lab of android16-6.12-2025-09_r39, the same image and kernel
series as this one's.

| What | As it is | As it was |
| --- | --- | --- |
| getpid | 4.0 us | 4.2 us |
| open and close of /proc/self/status | 46.1 us | 52.6 us |
| socketpair, send, recv and close | 228.3 us | 206.4 us |
| mmap and munmap of a page | 30.6 us | 36.9 us |
| mmap, the first touch of the page and munmap | 188.1 us | 258.8 us |
| madvise(MADV_DONTNEED) of a page and the fault again | 118.7 us | 204.9 us |
| fork, exit and wait | 5.0 ms | 7.9 ms |
| sched_yield | 7.7 us | 8.4 us |
| a thread waking another through a socket, and the answer | 354.1 us | 430.4 us |
| a futex wake of another cpu and the wake back | 333.8 us | 483.6 us |
| timer_create and timer_delete | 17.1 us | 16.7 us |
| a store of one cpu as seen by another | 0.12 us | 0.17 us |
| a loop in registers | 427 millions of turns a second | 425 millions of turns a second |
| mprotect over 8192 VMAs, none holding a page | 67 ms | 124 ms |
| MADV_DONTNEED of 16 MB and the first touch of every page again, a byte a page | 74 ms | 99 ms |
| MADV_DONTNEED of those 16 MB | 73.9 us | 42.0 us |
| mprotect of 1 GiB and 64 KiB, none holding a page: a flush of the address space | 7.3 us | 7.1 us |
| an exec of this static binary, again and again, by the time of the process on its cpu | 8.3 ms | 14.7 ms |

- **The virtual CPUs run in parallel.** A store made on one is seen on another in the time a
  cache line takes on a phone: a race between two threads is a race, and nothing of it is
  serialized by the emulator.
- **Everything else is from ten to a hundred times slower than on a phone**, by the call: a
  syscall 4 us, a page fault 188, a thread waking another 334 for the
  round trip, a fork 5.0 ms.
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
  of 427 millions of turns: fewer instructions than a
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
| 1 | 6.3 ns (7.8) | 3.1 %, 1,556 a second (10 %, 6,089) | 20.2 % (17.4 %) | 126 a second (91) | 4 ms (7 ms) |
| 2 | 7.3 ns (12.8) | 2.7 %, 1,781 a second (17 %, 9,176) | 25.2 % (20.8 %) | 177 a second (168) | 3 ms (81 ms) |
| 4 | 8.4 ns (45.1) | 2.4 %, 1,866 a second (18 %, 10,048) | 31.3 % (51.7 %) | 195 a second (282) | 5 ms (10 ms) |
| 7 | 6.5 ns (73.7) | 1.2 %, 1,004 a second (37 %, 20,104) | 10.2 % (37.9 %) | 105 a second (215) | 5 ms (24 ms) |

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

## KASAN

The kernel is built with KASAN and the emulator's CPU has no MTE, so nothing is checked: a
use after free runs on where a phone with MTE would stop with a report, and where a phone
without MTE runs on too. See *How this kernel is built and where it lies in memory*.
