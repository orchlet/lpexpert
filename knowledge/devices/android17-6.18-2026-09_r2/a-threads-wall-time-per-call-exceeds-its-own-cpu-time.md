# A thread's wall time per call exceeds its own cpu time

**Measured on the emulator as it was.** Since then it was made faster: every read of the virtual
counter had taken the lock of the emulator, and a thread that found that lock taken was put to sleep at
once.

Measured again as an app on the emulator as it is, by the median over the lines of the deleting threads:
to arm a timer costs 46 us of wall for its two calls, to delete one 47 us, to install an object 33 us
and to release one 29 us, where it cost 162, 144, 75 and 73. A delete took over 150 us of wall in 6 %
of the calls (14 % as it was) and over 1 ms in 0.4 % (2 %), and those took 9 % of the time (12 %). The
cpu time of a thread against its wall time was not measured again. The stops to look for are now a
thousand holds of 5 to 50 us and 80 of 300 to 1000 us a second on a cpu, where there were 27,000 and
230.

## Own cpu time against wall time, per call

Seven threads pinned to cpus 0-6, each with 2040 process cpu timers on one process that lies on cpu 7.
Per call, own cpu time (`CLOCK_THREAD_CPUTIME_ID`) and wall time:

| call | own us | wall us | wall minus own |
| --- | --- | --- | --- |
| `timer_create` and `timer_settime` | 113-116 | 149-152 | 35 |
| `timer_delete` | 69-75 | 92-95 | 22 |
| `setsockopt` that installs one object | 46-49 | 60-64 | 14 |
| `close` that releases one object | 46-48 | 58-63 | 14 |

Measured as the app over 140-150 batches in 176 s.

So in a create call the thread's cpu spends about a third of the call, 35 us of 150, on something that
is not accounted to the thread; in a delete call about 22 us of 95. Whether that time is a hold by the
host (the vCPU thread not running) or an interrupt in the guest is not said. That difference per call
is where a stop of the thread outside its own accounting shows.
