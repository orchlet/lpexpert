# A racer's wall time per call exceeds its own cpu time

**Measured on the emulator as it was.** It was made faster on 2026-12-05: every read of the virtual
counter had taken the lock of the emulator, and a thread that found that lock taken was put to sleep at
once.

The same race ran four times as an app on the emulator as it is. By the median over the lines of the
racers: to arm a timer costs 46 us of wall for its two calls, to delete one 47 us, to spray an object
33 us and to clear one 29 us, where it cost 162, 144, 75 and 73; a racer made 1.4 rounds a second where
it made 0.6. A delete took over 150 us of wall in 6 % of the calls (14 % as it was) and over 1 ms in
0.4 % (2 %), and those took 9 % of the time (12 %). The cpu time of a racer against its wall time was
not measured again. The stops to look for are now a thousand holds of 5 to 50 us and 80 of 300 to
1000 us a second on a cpu, where there were 27,000 and 230.

Seven racer threads pinned to cpu 0-6, each with 2040 process cpu timers on one helper that
execs on cpu 7. Per call, own cpu time (CLOCK_THREAD_CPUTIME_ID) and wall time:

| call | own us | wall us | wall minus own |
| --- | --- | --- | --- |
| timer_create and timer_settime | 113-116 | 149-152 | 35 |
| timer_delete | 69-75 | 92-95 | 22 |
| setsockopt that sprays one object | 46-49 | 60-64 | 14 |
| close that clears one object | 46-48 | 58-63 | 14 |

Shown by run 26 (the lines "own us: ... wall us: ..." every 30 s) and run 27, as the app,
over 140-150 rounds in 176 s.

So in a create call the racer's cpu spends about a third of the call, 35 us of 150, on
something that is not accounted to the thread; in a delete call about 22 us of 95. The run
does not say whether that time is a hold by the host (the vCPU thread not running) or an
interrupt in the guest.

What it gives: the race of this exploit is won only when a racer is stopped between the pid
lookup and the load of the sighand in posix_cpu_timer_del while the helper's old leader
exits. A stop of that kind is looked for in the 22 us per delete call that is not the
thread's own time.
