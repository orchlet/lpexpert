# A nice-0 thread that sleeps and spins on a cpu keeps a nice-10 thread off it most of the time

**Measured on the emulator as it was.** Since then it was made faster: every read of the virtual
counter had taken the lock of the emulator, and a thread that found that lock taken was put to sleep at
once.

So before any such thread ran, the emulator held a busy thread for 5 us to 5 ms seven parts of the time
in ten. On the emulator as it is it holds one part in ten, and a loop of 2040 deletes takes about 100 ms
where it took 290 to 345. The balance between more execs and fewer deletes that this document measured
may have moved with that: measure it again before leaning on it.

Seven threads at nice 10, one to a cpu (0 to 6), each deleting timers in a loop, and on each of those
cpus a thread at nice 0 that, while the loop runs, sleeps 800 us (nanosleep) and then spins 200 us
reading the virtual counter. The kernel is built with CONFIG_PREEMPT=y and without
CONFIG_PREEMPT_DYNAMIC (lpx/gki.config). Measured as the app, against the same without the nice-0
threads:

- A loop of 1016 deletes per thread: 376 ms of wall (100 ms without) for 105 to 128 us of thread cpu a
  delete (70 to 75 without). The deleting thread ran 28 % of the loop (about 70 % without).
- A process execs on another cpu, fed one exec at a time: 12.9 execs in the loop (5.5 without), and
  7.6 a second over a whole run (8.3).
- While no loop ran the nice-0 thread slept 500 us at a time; creating, installing and releasing then
  took three times the wall time (create 134 -> 400 to 470 ms, release 110 -> 210 to 340 ms) and their
  thread cpu rose by half to two thirds.

## A wake every 10 ms outside the loop: more execs, as many per second

The nice-0 thread sleeps 10 ms while no loop runs, 300 us in a loop and spins 800 us; the deleting
thread deletes 512 times in a loop.

- The other steps of a round are as long as without the nice-0 threads (create 65 to 90 ms, install
  and release 50 to 90 ms). So the 500 us sleeps of the first layout were what made them three times
  longer.
- A loop takes 282 to 484 ms and holds 15.3 execs; a whole run made 3133 execs, 17.8 a second (8.3).
- The deleting thread's cpu a delete is 150 to 196 us (70 to 75 without) and it ran 26 % of a loop:
  it ran three to five deletes between two wakes of the nice-0 thread.

## A wake every 1.5 ms: a sixth of the deletes

The nice-0 thread sleeps 80 us (timer slack 1 ns) and spins 400 us; its wakes are counted.

- 456,752 wakes in 93 loops of 1.05 s on 7 cpus: 670 a second on a cpu. A cycle lasted 1.5 ms, not
  0.5: a wake costs about a millisecond of guest time.
- A loop held 38 execs (3536 execs over the run); the deleting threads deleted 48,128 times each
  (271,000 without): a delete was 390 to 555 us of the thread's cpu, 17 % of a loop.

So with the deleting threads off their cpu most of a loop, the execs in a loop rise and the deletes of
the time fall by the same factor.
