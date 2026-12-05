# A blocker on the cpu of a racer keeps it off the cpu for most of a pass

**Measured on the emulator as it was.** It was made faster on 2026-12-05: every read of the virtual
counter had taken the lock of the emulator, and a thread that found that lock taken was put to sleep at
once.

So before any blocker ran, the emulator held a racer for 5 us to 5 ms seven parts of the time in ten.
On the emulator as it is it holds one part in ten, a pass of 2040 deletes takes about 100 ms
where it took 290 to 345, and the exploit made 2.4 times the rounds a second and won in 3 of 4 runs.
The balance between more execs and fewer deletes that this document measured may have moved with that:
measure it again before leaning on it.

Seven racer threads, one to a cpu (0 to 6), each at nice 10, and on each of those cpus a
thread at nice 0 that, while a delete pass runs, sleeps 800 us (nanosleep) and then spins
200 us reading the virtual counter. The kernel is built with CONFIG_PREEMPT=y and without
CONFIG_PREEMPT_DYNAMIC (lpx/gki.config).

Run 41, as the app, against run 40 (the same without blockers):

- A pass of 1016 deletes per racer: 376 ms of wall (run 40: 100 ms) for 105 to 128 us of
  thread cpu a delete (run 40: 70 to 75). The racer's thread ran 28 % of the pass (run 40:
  about 70 %).
- The helper execs on another cpu and is fed one exec at a time: 12.9 execs a pass (run 40:
  5.5); over the run 7.6 a second (run 40: 8.3).
- While no pass ran the blocker slept 500 us at a time; create, spray and clear then took
  three times the wall time of run 40 (create 134 -> 400 to 470 ms, clear 110 -> 210 to 340
  ms) and their thread cpu rose by half to two thirds.
- One win in 1332 execs (run 40: one in 1465; runs 23 to 41 together about one in 1400).
  No panic.

So the stall of a racer is not what was scarce: with the racer off its cpu twice the
fraction of the pass the rate per exec did not show a gain in one run (1.5 wins expected
from the model of WORK.md, one seen).

## Run 42: shorter other phases, more execs, still one win

The blocker now sleeps 10 ms while no pass runs, 300 us in a pass and spins 800 us; the
racer deletes 512 times in a pass.

- The other phases of a round are as long as without blockers (create 65 to 90 ms, spray and
  clear 50 to 90 ms). So the 500 us sleeps of run 41 were what made them three times longer.
- A pass takes 282 to 484 ms and holds 15.3 execs; over the run 3133 execs, 17.8 a second
  (run 40: 8.3).
- The racer's thread cpu a delete is 150 to 196 us (run 40: 70 to 75) and its thread ran 26 %
  of a pass: a racer ran three to five deletes between two wakes of its blocker.
- One win in 3133 execs, converted; no panic.

Three runs with one win each (40, 41, 42) against 6.8e-4, 7.5e-4 and 3.2e-4 a win per exec:
 more execs a pass made up for fewer deletes. What fits the three: the chance of one wake
 is the time between the two reads divided by the time the racer ran since the wake before,
 and so is at most that time divided by the execution time of one delete.

## Run 43: a wake every 1.5 ms, a sixth of the deletes, no win

The blocker sleeps 80 us (timer slack 1 ns) and spins 400 us; its wakes are counted.

- 456,752 wakes in 93 passes of 1.05 s on 7 cpus: 670 a second on a cpu. A cycle lasted
  1.5 ms, not 0.5: a wake costs about a millisecond of guest time.
- A pass held 38 execs (3536 in the run); the racers deleted 48,128 times each (run 40:
  271,000): a racer's thread cpu a delete was 390 to 555 us, 17 % of a pass.
- No win in the whole run.

So with the racers off their cpu most of a pass, the execs per pass rise and the deletes of
the run fall by the same factor: wins follow the time a racer spends executing deletes
while the helper execs (runs 40 to 43: one, one, one, none).
