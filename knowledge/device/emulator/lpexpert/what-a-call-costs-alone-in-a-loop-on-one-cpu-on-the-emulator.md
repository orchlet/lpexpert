# What a call costs alone in a loop on one cpu on the emulator

What one call costs on the emulator when the thread that makes it has its cpu to itself: the
costs of `bench/costs.py`, on the emulator as it is and on the one as it was, and what probes
measured as the app and as root. The costs of the image
`aosp_cf_arm64_only_phone-userdebug-15581820` were measured on the kernel of
android16-6.12-2025-09_r39, the same image and kernel series as r40's; those of the image
`aosp_cf_arm64_only_phone-userdebug-17087704` on the kernel of android17-6.18-2026-09_r13, the
same image and kernel series as r2's; the probes, on the kernel each line names. What a call
costs while the emulator is busy is in "What eight busy cpus get for a `gettid` on the emulator"
and in "What the background groups cost a thread of the app on the emulator".

## The costs by `bench/costs.py`

Measured in the guest with `bench/costs.py`, each alone in a loop on one cpu, on the emulator
as it is and on the one as it was, QEMU 11.1.4 unmodified.

On the kernel of android16-6.12-2025-09_r39, in the image
`aosp_cf_arm64_only_phone-userdebug-15581820`:

|What|As it is|As it was|
|---|---|---|
|getpid|4.0 us|4.2 us|
|open and close of /proc/self/status|46.1 us|52.6 us|
|socketpair, send, recv and close|228.3 us|206.4 us|
|mmap and munmap of a page|30.6 us|36.9 us|
|mmap, the first touch of the page and munmap|188.1 us|258.8 us|
|madvise(MADV_DONTNEED) of a page and the fault again|118.7 us|204.9 us|
|fork, exit and wait|5.0 ms|7.9 ms|
|sched_yield|7.7 us|8.4 us|
|a thread waking another through a socket, and the answer|354.1 us|430.4 us|
|a futex wake of another cpu and the wake back|333.8 us|483.6 us|
|timer_create and timer_delete|17.1 us|16.7 us|
|a store of one cpu as seen by another|0.12 us|0.17 us|
|a loop in registers|427 millions of turns a second|425 millions of turns a second|
|mprotect over 8192 VMAs, none holding a page|67 ms|124 ms|
|MADV_DONTNEED of 16 MB and the first touch of every page again, a byte a page|74 ms|99 ms|
|MADV_DONTNEED of those 16 MB|73.9 us|42.0 us|
|mprotect of 1 GiB and 64 KiB, none holding a page: a flush of the address space|7.3 us|7.1 us|

An exec of this static binary, again and again, by the time of the process on its cpu: 8.3 ms
as it is, 14.7 ms as it was.

On the kernel of android17-6.18-2026-09_r13, in the image
`aosp_cf_arm64_only_phone-userdebug-17087704`:

|What|As it is|As it was|
|---|---|---|
|getpid|3.7 us|3.6 us|
|open and close of /proc/self/status|27.3 us|31.3 us|
|socketpair, send, recv and close|137.6 us|136.3 us|
|mmap and munmap of a page|21.8 us|21.8 us|
|mmap, the first touch of the page and munmap|60.0 us|165.5 us|
|madvise(MADV_DONTNEED) of a page and the fault again|27.6 us|111.5 us|
|fork, exit and wait|3.6 ms|6.5 ms|
|sched_yield|5.9 us|5.9 us|
|a thread waking another through a socket, and the answer|171.1 us|231.5 us|
|a futex wake of another cpu and the wake back|157.6 us|340.1 us|
|timer_create and timer_delete|13.7 us|13.4 us|
|a store of one cpu as seen by another|0.10 us|0.18 us|
|a loop in registers|438 millions of turns a second|461 millions of turns a second|
|mprotect over 8192 VMAs, none holding a page|49 ms|62 ms|
|MADV_DONTNEED of 16 MB and the first touch of every page again, a byte a page|53 ms|56 ms|
|MADV_DONTNEED of those 16 MB|73.9 us|60.5 us|
|mprotect of 1 GiB and 64 KiB, none holding a page: a flush of the address space|5.1 us|5.5 us|

An exec of this static binary, again and again, by the time of the process on its cpu: 7.9 ms
as it is, 10.6 ms as it was.

## The emulator as it is and as it was

On the emulator as it was, every read of the virtual counter had taken the lock of the
emulator, and a thread that found that lock taken was put to sleep at once. The emulator was
made faster; what was measured on the one as it was says so where its numbers moved.

The build of QEMU gained nothing: built for release, with the highest optimization and
link-time optimization, it ran the same within the noise of the host. What gained was in the
emulator: the counter is read without the lock of the emulator, a thread tries that lock a
hundred times before it sleeps on it, and the thread of a cpu that halted waits 200 us for
what wakes it. A loop that reads the clock runs as fast beside six others as alone, where it
ran eight to eleven times slower. The numbers above are on that emulator; the second column
of each table says what the one before it cost.

## What probes measured as the app

On the kernel of android16-6.12-2025-09_r38, each alone in a loop on one cpu, by threads
pinned to them (eight guest cpus):

- A call in a loop on one cpu: `gettid` 4.3 to 14.3 us (387 us once in the first seconds
  after the start of an app), a read of the clock by the vDSO 0.23 to 0.40 us, `epoll_wait`
  over one empty pipe 4.9 to 18.1 us, `poll` over one 16.2 to 52.1 us, a `read` on an empty
  pipe 6.7 to 27.1 us.
- A `pselect6()` over 320 descriptors (a pipe with a byte on each descriptor whose bit is
  set in the set asked): 26.0 to 26.7 us at least, 60 to 65 us on average (166 of 300 calls
  under 30 us, two over 500 us), at most 1 ms.
- A read of a page made cold by a flush of it (the page made read-only and writable again):
  0.97 to 2.44 us; the same page warm 0.28 to 0.31 us. Two reads of the clock alone: 0.49 to
  0.62 us.

On the kernel of android17-6.18-2026-09_r13:

- **The calls an exploit leans on are slow**: `timer_create` has a median of 12 to 15 us with
  a tenth above 60, `timer_delete` takes 35 to 90, and a `setsockopt` that gives an IPv6
  socket a 192-byte routing header takes 150 to 300. Hundreds of options are a burst of a
  hundred milliseconds or more, not of a few; several hundred 192-byte routing headers per
  cpu, eight cpus at once, took 200 ms to 1 s.

On the kernel of android17-6.18-2026-09_r2:

- A read of a user page that was made cold (the page made read-only and writable again,
  which flushes its entry) cost 1.91 us; the same page read warm, 0.29 us; two reads of the
  clock alone, 0.50 us. The fill of the emulator's table of a cpu costs about 1.6 us for one
  page.

  Measured once, as the shell user, on a system that was loaded (a `gettid` cost 17 us, a
  `poll` 26 us, where a quiet one answers in 6 and 7 us). So a path that reads two pages
  that are not in the table of its cpu is about 3 us slower than the same path with them
  warm, and more pages cost more: a thread whose death touches many pages cold takes a
  millisecond where a warm one takes a fifth.

  The second number is an inference from two measurements (the same death measured at 200 us
  after a short wait and at a millisecond and more after a long one), not a measurement of
  the pages.
- A thread that waited for the process CPU clock of another process to change, which only
  changes at a tick of the cpu of that process (4 ms apart), held 0.4 to 1 ms, up to 4 ms,
  each time.

## What probes measured as root

On the kernel of android16-6.12-2025-09_r38: a `gettid` as root costs 5 to 19 us in a loop on
one cpu (117 and 127 us at 31 and 33 s after the app starts) and an option of 184 bytes 17 to
57 us (147 us at times). As root, with the cpus idle, an object made on a fresh socket cost 36
to 45 us, where an option set and cleared on one socket in a loop cost 17 to 20 us.

On the kernel of android16-6.12-2025-09_r39, measured as root (when the program starts by the
kernel's clock is in "The first seconds after the app starts are slow, and not alike from one
boot to the next"):

- `socket(AF_INET6, SOCK_DGRAM)`: 98 us on one boot, 199 us on another (31000 sockets: 3.0 s
  and 6.2 s); 87 us on a third (31500 sockets: 2.7 s) and 390 us on a fourth (31500: 12.3 s),
  with five threads making them.
- `mmap()` of a file page with `MAP_FIXED`: 200 us (16384 of them: 2.4 to 3.3 s).
- `setsockopt(IPV6_RTHDR)`: 26 us on one boot, 50 us on another, 185 us with 2560 of them
  made by five threads (72 us).
- With a thread to itself on a cpu: a timer created and deleted 26 to 36 us on cpus 1 to 7
  (172 us on cpu 0 for its first 24 calls), 800 of them 22 ms and 1010 deletes
  38 ms; 31200 sockets by eight threads, one a cpu, 2.65 s (85 us each: no faster than five
  threads on one cpu); 4096 options by eight threads 468 ms; 800 timers made in 28 ms and
  1010 deleted in 30 ms once the device is quiet.
- Nothing is known of the speeds of the cpus against each other: the first 24 calls of a timer
  made and deleted cost 172 to 252 us against 20 to 36 us for the next 168, all on one and
  the same cpu.
