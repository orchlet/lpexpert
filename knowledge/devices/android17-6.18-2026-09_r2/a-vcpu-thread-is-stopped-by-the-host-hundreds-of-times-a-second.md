# A vCPU thread is stopped by the host hundreds of times a second

**Measured on the emulator as it was.** Since then it was made faster: every read of the virtual
counter had taken the lock of the emulator, and a thread that found that lock taken was put to sleep at
once.

Seven threads that read the counter no longer wait for one lock. Measured with `bench/holds.py` on this
lab, 3 s, the median over the threads:

| cpus busy | a turn | gaps over 50 us | over 300 us | over 1 ms | the longest |
| --- | --- | --- | --- | --- | --- |
| 1 | 5.6 ns | 470 a second | 60 a second | 2 a second | 105 ms |
| 7 | 6.9 ns | 420 a second | 80 a second | 1 a second | 2 ms |

As it was: 8.3 ns a turn alone and 55 beside six others, with 2,000 and 10,700 gaps over 50 us a
second. The loop is no longer slower on seven cpus than on one; the counter still goes on while a
vCPU thread is stopped, and the time of a loop is still set by the stops. A second on one vCPU is
still counted in hundreds of stops, the most of them under 50 us.

As the app, right after its start: the same loop of 2,000,000 turns on 1, 2, 4 and 7 cpus at once. The
virtual counter was read every 64 turns; a gap is a jump of the counter from one block to the next.

| cpus busy | the loop | gaps over 50 us | over 100 us | over 1 ms | over 5 ms | the longest |
|---|---|---|---|---|---|---|
| 1 | 143 ms | 119 | 71 | 8 | 6 | 41.8 ms |
| 2 | 276 ms | 317 | 170 | 19 | 17 | 24.9 ms |
| 4 | 242 ms | 130 | 71 | 12 | 11 | 53.5 ms |
| 7 | 81 ms | 184 | 89 | 8 | 1 | 11.5 ms |

What it showed:

- The loop on 7 busy cpus took less time than on 1: the eight vCPUs are not one thread of the host that
  takes them in turn.
- The counter goes on while a vCPU thread is stopped (the gaps are seen at all). So the scheduler of the
  guest books the time of a stop to the thread that was running, and the cpu time of a thread
  (CLOCK_THREAD_CPUTIME_ID) is not the time it ran.
- A second on one vCPU: 540 to 2300 gaps over 50 us, 300 to 1100 over 100 us, 50 to 100 over 1 ms,
  12 to 62 over 5 ms. The time of a loop is set by the stops, and it differs by two between the lines
  above.
- In a loop of deletes made by seven such threads at the same time, a delete took 73 us of cpu for 101
  of wall. Per thread 10 % of the deletes took more than 150 us of wall (21207 of 216064) and 1 %
  more than 1 ms (2136); the slow ones add up to 12.6 s of the 174 s.
- A `usleep` of 6 ms that every such thread made after its loop took 26 to 29 ms.

Read from the source, not from a measurement: inside `posix_timer_delete` (kernel/time/posix-timers.c) the
caller is between the two reads of the delete with the lock of the timer held and interrupts off. So
nothing in the guest can stop a thread there; a stop at that point comes from the host alone.
