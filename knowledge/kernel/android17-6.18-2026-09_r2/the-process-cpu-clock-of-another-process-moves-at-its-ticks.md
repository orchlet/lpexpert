# The process CPU clock of another process moves at its ticks

What the kernel of android17-6.18-2026-09_r2 does with the process CPU clock of another process
while a CPU timer of that process is armed (`cpu_clock_sample_group()`, `acct_account_cputime()`):
the clock moves only when a tick of the cpu of that process accounts one of its threads, 4 ms
apart (`CONFIG_HZ_250`), and a `setpriority()` does not move it. The time a thread waited for the
change is a fact of the machine ("What a call costs alone in a loop on one cpu on the emulator").

Read as the app with `clock_gettime()` on the SCHED clock of another process of the app
(`(~pid << 3) | 2`), by a thread polling it on another cpu while a CPU timer of that process
was armed (a relative `clock_nanosleep()` of an hour, interrupted):

- The clock only changes when a tick of the cpu of that process accounts one of its threads
  (4 ms apart, `CONFIG_HZ_250`): a thread that waited for the change held 0.4 to 1 ms, up to
  4 ms, each time.
- A `setpriority()` on a thread of that process that runs, which requeues it, does not move
  the value read: over 397378 waits, 10 to 125 such calls were needed before the clock had
  moved, and the time to the move was that of the tick.

Why (source): while a timer is armed the sample is `signal->cputimer.cputime_atomic`
(`cpu_clock_sample_group()`, `kernel/time/posix-cpu-timers.c`), which the tick of the cpu of
the process updates (`acct_account_cputime()`, `kernel/sched/cputime.c`); the scheduler's own
accounting changes `se.sum_exec_runtime` only. When no timer is armed the sample is taken from
the threads, and an arm that finds no timer armed refreshes the stored value.

What it gives: a relative sleep on that clock reports the time left as the time asked for
whenever no tick of that process fell between the arm of the sleep and its interrupt. That
answer alone is not a sign of anything. A caller that wants to tell whether a sleep was cut
short of its clock wakes the sleeper only after it saw the clock move, which it can do at
most 250 times a second for one process.
