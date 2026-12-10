# The wchan of a thread is read by another thread of its process without any privilege, and names the wait the thread is in

What the kernel of android16-6.12-2025-09_r35 does when a thread reads the file `wchan` of
another thread of its process: `__ptrace_may_access()` answers 0 at once for a thread of the
thread group of the caller, and the file names the wait the thread is in. Measured as the app
in four boots.

## The wchan of a thread, read by another thread of the process

`/proc/self/task/<tid>/wchan` was read as the app in four boots, without any privilege: it
named the futex wait of a thread blocked in `FUTEX_LOCK_PI` and `FUTEX_WAIT_REQUEUE_PI`, and
`poll_schedule_timeout` for a thread asleep in `pselect6()` without a timeout. Read in the
code: `__ptrace_may_access()` answers 0 at once for a thread of the thread group of the caller
(kernel/ptrace.c:298), before the ids are compared.
