# What the test bed gives away, and how fast it runs

The device an exploit runs on here is Android in QEMU, emulated: the host is x86 and the
kernel is arm64, so every instruction is translated and no hardware helps. The kernel is the
official image of the release and the system is Cuttlefish's. What follows is what differs
from a phone; the speed is that of the emulator as it is, beside that of the one as it was.

## What every run has

- **One snapshot.** Every run starts from the same snapshot of the device. The kernel is
  at the same slide of KASLR in every run, and the state of the kernel at the start, which
  cache is how full and what lies where, is nearly the same. The slide belongs to the lab: a
  lab built again has another one.
- **The kernel's log is in the report.** An oops prints the registers, with addresses. An
  address read from the report is the test bed's and not an exploit's: a run that uses one
  shows what an exploit does once it has an address, and nothing more. What counts is what
  an app got for itself: a leak it made, a pointer the kernel wrote for it, a table it can
  address without knowing the slide.
- **A warning does not stop the kernel.** A `WARN_ON_ONCE` printed its `WARNING: CPU: ... PID:
  ... at <file>:<line> <function>+<offset>` line with its call trace; the device ran on, and
  so did the program that raised it, for ten more seconds (`panic_on_warn` is not set;
  `panic_on_oops` is 1). The line names the kernel:
  `6.18.32-android17-5-gecdaacc9a0ee-ab16831611-4k #1 PREEMPT`, machine `linux,dummy-virt`.
- **The machine**: 8 CPUs, 3913 MB of RAM, one zone of DMA32 and one of Normal, no CMA.
- **A run as an app**: an app with no permission but the Internet starts the program; its
  working directory is `/`; what it prints is kept, the first 64 KiB; the run ends when the
  program exits, and what it left running is killed then, or when the device stops it.
  One still going at 180 seconds is killed, with the exit status 137.
- **A panic costs the output.** When the kernel panics during a run, the report has no line
  of the program: its stdout comes back empty and the run is said not to have ended, whatever
  was printed before. What a program prints is delivered only if the device survives until
  the run is collected, so a wrong address in one write loses everything, the secrets
  printed before it included.
- **A run as the shell user**: uid 2000 in `u:r:shell:s0`, with the working directory
  `/data/local/tmp/lpx`, where the program itself is. On this userdebug image the shell user
  becomes root with `/system/xbin/su`, which is why such a run is for looking only.

## How fast

Measured in the guest with `bench/costs.py`, each alone in a loop on one cpu, on the emulator
as it is and on the one as it was, QEMU 11.1.4 unmodified.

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
  the other branch the same loops cost up to twice as much. Measure before
  relying on a ratio, in the program that uses it.
- **As the app, in a run**: 16384 one-page mappings (half of `/dev/zero`, half of nothing) by
  one process took 1.9 to 2.0 s, and 0.7 s as root; 32768 UDP6 sockets on eight threads, 4096
  each, 1.7 s as the app and 0.85 s as root; 276 POSIX timers made by one thread 46 to 84 ms,
  deleted in 20 to 64 ms; 1280 routing headers of 192 bytes, 160 on each of eight threads,
  13 to 85 ms.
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
| 1 | 4.7 ns (6.0) | 1.4 %, 1,158 a second (5 %, 2,925) | 6.4 % (10.8 %) | 55 a second (93) | 1 ms (1 ms) |
| 2 | 4.9 ns (8.3) | 1.4 %, 1,208 a second (7 %, 4,028) | 6.7 % (13.8 %) | 58 a second (134) | 1 ms (1 ms) |
| 4 | 5.3 ns (17.8) | 1.2 %, 1,050 a second (12 %, 8,014) | 5.4 % (16.4 %) | 44 a second (188) | 1 ms (2 ms) |
| 7 | 5.9 ns (54.4) | 1.2 %, 1,026 a second (50 %, 28,533) | 7.0 % (24.3 %) | 69 a second (223) | 4 ms (3 ms) |

What is left comes from the guest: its timer tick, 250 a second on each cpu, and what Android
does in the background. As it was, the emulator held a thread beside six others, in waits for
the lock it took for every read of the clock, for half of the time on the Android 17 image and
three quarters on the Android 16 one. A thread that must be delayed between two instructions by
something outside the guest, where interrupts are off and a spinlock is held, is delayed by
these holds alone.

## The emulator as it is and as it was

The build of QEMU gained nothing: built for release, with the highest optimization and
link-time optimization, it ran the same within the noise of the host. What differs is in the
emulator: the one as it is reads the counter without the lock of the emulator, a thread tries
that lock a hundred times before it sleeps on it, and the thread of a cpu that halted waits
200 us for what wakes it. A loop that reads the clock runs as fast beside six others as alone,
where the one as it was ran it eight to eleven times slower. The numbers above are for the
emulator as it is; the second column of each table says what the one as it was cost.

## KASAN

The kernel is built with KASAN and the emulator's CPU has no MTE, so nothing is checked: a
use after free runs on where a phone with MTE would stop with a report, and where a phone
without MTE runs on too. See *How this kernel is built and where it lies in memory*.
