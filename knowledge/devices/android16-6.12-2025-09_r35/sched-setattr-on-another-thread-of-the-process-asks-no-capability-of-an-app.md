# sched_setattr on another thread of the process asks no capability of an app, and walks that thread's chain

The one call by which a thread of an app makes the kernel walk the priority chain of another of
its threads, and what it asks of the caller. Measured as the app in four boots, as root in
four.

## The call

    sched_setattr(tid, {size 48, sched_policy SCHED_BATCH, sched_flags 0x10, sched_nice 20}, 0)

on another thread of the process. `0x10` is `SCHED_FLAG_KEEP_PARAMS`. As the app it answered
0 at each of twelve calls (three by boot); `sched_nice` is not read when the flag is set: the
kernel takes the nice value of the thread named (`get_params()`, kernel/sched/syscalls.c:1043).
The thread was on SCHED_NORMAL, and `setpriority(PRIO_PROCESS, tid, -20)` had answered 0 as
the app before (`RLIMIT_NICE` is 40 for the app).

## What it does to the thread named

Nothing of its policy and its nice value: read as root with `sched_getattr()` after each call,
policy 0 and nice -20, as before. The call applies nothing with the flag set (syscalls.c:748)
and goes on to its end because the policy asked for differs from that of the thread
(syscalls.c:648). There `rt_mutex_adjust_pi()` is called on the thread named: a kprobe on it
fired at each call made as root, with the `pi_blocked_on` of the thread in its argument.

## What it asks of the caller

The permitted set of the thread named is to be held by that of the caller, or the caller is to
have CAP_SYS_NICE: `cap_task_setscheduler()` (security/commoncap.c:1196) through
`cap_safe_nice()`. A thread of root that had given up its capabilities with `capset()` was
refused (-1) on another thread of root that kept them, and was answered 0 on itself. The
threads of an app have empty sets, and the app was answered 0 in four boots.

## What was not called as the app

`sched_getattr()`: the nice value of the thread was read only as root.

## The wchan of a thread, read by another thread of the process

`/proc/self/task/<tid>/wchan` was read as the app in four boots, without any privilege: it
named the futex wait of a thread blocked in `FUTEX_LOCK_PI` and `FUTEX_WAIT_REQUEUE_PI`, and
`poll_schedule_timeout` for a thread asleep in `pselect6()` without a timeout. Read in the
code: `__ptrace_may_access()` answers 0 at once for a thread of the thread group of the caller
(kernel/ptrace.c:298), before the ids are compared.
