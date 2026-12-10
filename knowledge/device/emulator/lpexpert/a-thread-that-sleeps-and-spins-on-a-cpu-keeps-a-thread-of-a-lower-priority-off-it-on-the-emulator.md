# A thread that sleeps and spins on a cpu keeps a thread of a lower priority off it, on the emulator

What a thread of a higher priority that sleeps and spins on a cpu does, on the emulator, to a
thread of a lower priority on the same cpu: how much of the cpu the latter keeps and what its
calls cost, and the balance it strikes with an exec on another cpu. Measured as the app, on
the kernel of android17-6.18-2026-09_r2 in the image
`aosp_cf_arm64_only_phone-userdebug-17087704`, a kernel built with `CONFIG_PREEMPT` and
without `CONFIG_PREEMPT_DYNAMIC` ("The kernel is built with CONFIG_PREEMPT=y and without
CONFIG_PREEMPT_DYNAMIC"). What the emulator showed between a thread at nice 0 and a spinner
at nice -20 on the kernel of android16-6.12-2025-09_r39 is in "What the background groups cost
a thread of the app on the emulator".

**Measured on the emulator as it was.** Since then it was made faster: every read of the
virtual counter had taken the lock of the emulator, and a thread that found that lock taken
was put to sleep at once.

So before any such thread ran, the emulator held a busy thread for 5 us to 5 ms seven parts of
the time in ten. On the emulator as it is it holds one part in ten, and a loop of 2040 deletes
takes about 100 ms where it took 290 to 345. The balance between more execs and fewer deletes
that was measured here may have moved with that: measure it again before leaning on it.

Seven threads at nice 10, one to a cpu (0 to 6), each deleting timers in a loop, and on each of
those cpus a thread at nice 0 that, while the loop runs, sleeps 800 us (nanosleep) and then
spins 200 us reading the virtual counter. Measured as the app, against the same without the
nice-0 threads:

- A loop of 1016 deletes per thread: 376 ms of wall (100 ms without) for 105 to 128 us of
  thread cpu a delete (70 to 75 without). The deleting thread ran 28 % of the loop (about
  70 % without).
- A process execs on another cpu, fed one exec at a time: 12.9 execs in the loop (5.5 without),
  and 7.6 a second over the whole time measured (8.3).
- While no loop ran the nice-0 thread slept 500 us at a time; other work done on that cpu
  between the loops then took three times the wall time, and its cpu time rose by half to two
  thirds.

## A wake every 10 ms outside the loop: more execs, as many per second

The nice-0 thread sleeps 10 ms while no loop runs, 300 us in a loop and spins 800 us; the
deleting thread deletes 512 times in a loop.

- Other work done on that cpu between the loops costs what it costs without the nice-0
  threads. So the 500 us sleeps of the first layout were what made it three times longer.
- A loop takes 282 to 484 ms and holds 15.3 execs; over the whole time measured, 17.8 execs a
  second (8.3).
- The deleting thread's cpu a delete is 150 to 196 us (70 to 75 without) and it ran 26 % of a
  loop: it ran three to five deletes between two wakes of the nice-0 thread.

## A wake every 1.5 ms: a sixth of the deletes

The nice-0 thread sleeps 80 us (timer slack 1 ns) and spins 400 us; its wakes are counted.

- 456,752 wakes in 93 loops of 1.05 s on 7 cpus: 670 a second on a cpu. A cycle lasted 1.5 ms,
  not 0.5: a wake costs about a millisecond of guest time.
- A loop held 38 execs; the deleting threads deleted 48,128 times each
  (271,000 without): a delete was 390 to 555 us of the thread's cpu, 17 % of a loop.

So with the deleting threads off their cpu most of a loop, the execs in a loop rise and the
deletes of the time fall by the same factor.
