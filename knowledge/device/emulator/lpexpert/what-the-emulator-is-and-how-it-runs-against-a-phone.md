# What the emulator is, and how it runs against a phone

What the emulator is and what differs from a phone when code runs on it, read and measured on
the two images it ran: `aosp_cf_arm64_only_phone-userdebug-15581820`, in which the kernels of
the releases r35, r38, r39 and r40 of the branch `android16-6.12-2025-09` were measured, and
`aosp_cf_arm64_only_phone-userdebug-17087704`, in which those of r13 and r2 of
`android17-6.18-2026-09` were. What one call costs on it, alone in a loop on one cpu, is in
"What a call costs alone in a loop on one cpu on the emulator"; that its CPU has no `mte`, so
that KASAN checks nothing, is in "KASAN checks nothing on the emulator: its CPU has no `mte`".

## What it is

The device an exploit runs on here is Android in QEMU, emulated: the host is x86 and the
kernel is arm64, so every instruction is translated and no hardware helps. The kernel is the
official image of the release and the system is Cuttlefish's (`cutf_cvm`).

- **The machine**, with the kernel of android16-6.12-2025-09_r40 in the image
  `aosp_cf_arm64_only_phone-userdebug-15581820`: 8 CPUs, 3914 MB of RAM, one zone of DMA32
  and one of Normal, no CMA, swap through zram. The RAM is 4 GiB from physical `0x40000000`
  to `0x13fffffff`; `memstart_addr` is `0x40000000`, `MemTotal` 3914 MB, and no CMA is
  reserved (`CmaTotal` 0).
- With the kernel of android17-6.18-2026-09_r13 in the image
  `aosp_cf_arm64_only_phone-userdebug-17087704`: 8 CPUs, 3913 MB of RAM, one zone of DMA32
  and one of Normal, no CMA. The RAM is 4 GiB from physical `0x40000000` to `0x13fffffff`;
  `MemTotal` is 3913 MB, and no CMA is reserved (`CmaTotal` 0).
- **Eight guest cpus**: the app's `Cpus_allowed_list` is 0-7, read as the app on the kernels
  of android16-6.12-2025-09_r35, android16-6.12-2025-09_r38 and android16-6.12-2025-09_r39.

## How it runs against a phone

What follows is what differs from a phone.

- **The virtual CPUs run in parallel.** A store made on one is seen on another in the time a
  cache line takes on a phone: a race between two threads is a race, and nothing of it is
  serialized by the emulator.
- **Everything else is from ten to a hundred times slower than on a phone**, by the call: a
  syscall 4 us, a page fault 188, a thread waking another 334 for the round trip, a fork
  5.0 ms, with the kernel of android16-6.12-2025-09_r39; a syscall 4 us, a page fault 60, a
  thread waking another 158 for the round trip, a fork 3.6 ms, with the kernel of
  android17-6.18-2026-09_r13. These are numbers of the tables in "What a call costs alone in
  a loop on one cpu on the emulator".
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
  of 427 millions of turns with the kernel of android16-6.12-2025-09_r39 and of 438 millions
  of turns with the kernel of android17-6.18-2026-09_r13: fewer instructions than a phone
  would run, so a preemption lands in a given stretch of code more often per try, and each
  try takes longer.
- **The numbers move.** The host is a virtual machine and others work on it. The text cut
  from the documents of android16-6.12-2025-09_r40 and the text cut from those of
  android17-6.18-2026-09_r13 and android17-6.18-2026-09_r2 each say that on the emulator of
  the other's releases the same loops cost up to twice as much (that of _r2: the same day):
  the two disagree. Measure before relying on a ratio, in the program that uses it.
- **A stride of a pointer chase, the time of a cache miss, a branch** are those of the host's
  CPU as the emulator schedules them, not of a phone's: a side channel of timing says
  something else here, and an oracle built on a threshold has to find its threshold here.
