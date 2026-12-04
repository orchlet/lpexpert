# What the test bed gives away, and how fast it runs

The device an exploit runs on here is Android in QEMU, emulated: the host is x86 and the
kernel is arm64, so every instruction is translated and no hardware helps. The kernel is the
official image of the release and the system is Cuttlefish's. What follows is what differs
from a phone, measured on 2026-12-03.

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
- **A warning does not stop the kernel.** Run 6 reached a `WARN_ON_ONCE` and printed
  `WARNING: CPU: 1 PID: 4980 at kernel/time/posix-cpu-timers.c:564 posix_cpu_timer_del+0x90/0x16c`
  with its call trace; the device ran on, and the exploit did too for ten more seconds
  (`panic_on_warn` is not set; `panic_on_oops` is 1). The line names the kernel:
  `6.18.32-android17-5-gecdaacc9a0ee-ab16831611-4k #1 PREEMPT`, machine `linux,dummy-virt`.
- **The machine**: 8 CPUs, 3913 MB of RAM, one zone of DMA32 and one of Normal, no CMA.
- **A run as an app**: an app with no permission but the Internet starts the exploit; its
  working directory is `/`; what it prints is kept, the first 64 KiB; the run ends when the
  exploit exits, and what it left running is killed then, or when the device stops it.
  One still going at 180 seconds is killed, with the exit status 137 (run 1).
- **A run as the shell user**: uid 2000 in `u:r:shell:s0`, with the working directory
  `/data/local/tmp/lpx`, where the exploit itself is. On this userdebug image the shell user
  becomes root with `/system/xbin/su`, which is why such a run is for looking only.

## How fast

Measured in the guest, each alone in a loop, on eight virtual CPUs:

| What | Here |
| --- | --- |
| `getpid` | 13 to 15 µs |
| `open` and `close` of `/proc/self/status` | 157 to 163 µs |
| `socketpair`, `send`, `recv` and `close` | 183 to 195 µs |
| `mmap` and `munmap` | 34 to 38 µs |
| a page fault | 33 to 46 µs |
| `madvise(MADV_DONTNEED)` and the fault again | 26 to 30 µs |
| `fork`, `exit` and `wait` | 6.6 to 8.3 ms |
| `sched_yield` | 7 to 8 µs |
| one thread waking another through a socket, and the answer: a round trip | 276 to 285 µs |
| `timer_create` and `timer_delete` | 36 to 40 thousands a second |
| a store of one CPU as seen by another | 0.09 to 0.18 µs |
| a loop in registers | 218 to 306 millions a second |
| `mprotect` of one range over 8192 VMAs, none holding a page, in an app | 471 ms |
| the first touch of 16 MB of anonymous memory, a byte a page, in an app | 537 ms |
| `MADV_DONTNEED` of those 16 MB, in an app | 10.5 ms |
| `io_setup` of a context of one event, in an app pinned to one cpu | 0.18 to 0.3 ms on cpus 3 to 7, 0.5 to 0.6 ms on cpus 0 and 2 (run 5) |
| `io_destroy` of a context, one after the other in an app | 54 ms (run 2: 300 in 16.4 s) |

- **The virtual CPUs run in parallel.** A store made on one is seen on another in the time a
  cache line takes on a phone: a race between two threads is a race, and nothing of it is
  serialized by the emulator.
- **Everything else is from ten to a hundred times slower than on a phone**, by the call:
  a syscall tens of microseconds, a context switch a quarter of a millisecond, a fork eight.
- **A window in instructions keeps its size, a window in time does not.** Between two loads
  of one thread as many instructions pass as on a phone. A timer set for ten microseconds, a
  sleep of a millisecond, the tick of four milliseconds, last as long as ever while the code
  around them runs that many times slower: a callback that was to land after a function
  returns now lands before. Constants of timing tuned on a phone are wrong here, and ones
  tuned here are wrong on a phone. Tune here, and say in the document which numbers are
  timing.
- **Fewer tries.** A race that needs ten thousand attempts takes minutes here. One attempt
  is not a failure.
- **One call can last half a second.** The `mprotect` of the table was measured in run 1, in
  an app, over 8192 VMAs of one address space (4096 of them `PROT_NONE`, one of read and
  write between each) with no page in any of them.
- **The tick.** It comes every four milliseconds of wall-clock, in which the guest runs about
  thirty times fewer instructions than a phone: a preemption lands in a given stretch of code
  that many times more often per try, and each try takes longer.
- **The numbers move.** Twice on this lab, the same loop gave a third more or less; on
  the lab of the 6.12 branch, the same day, up to twice as much. The host is a virtual
  machine and others work on it. Measure before relying on a ratio, in the run that uses it.
- **A stride of a pointer chase, the time of a cache miss, a branch** are those of the host's
  CPU as the emulator schedules them, not of a phone's: a side channel of timing says
  something else here, and an oracle built on a threshold has to find its threshold here.

## What was tried to make it faster

Nothing gained. QEMU built for release, with the highest optimization and link-time
optimization, ran the same within the run-to-run noise of the host, a virtual machine on a
laptop. The emulator is what it is, and a run is to be written for it.

## KASAN

The kernel is built with KASAN and the emulator's CPU has no MTE, so nothing is checked: a
use after free runs on where a phone with MTE would stop with a report, and where a phone
without MTE runs on too. See *How this kernel is built and where it lies in memory*.
