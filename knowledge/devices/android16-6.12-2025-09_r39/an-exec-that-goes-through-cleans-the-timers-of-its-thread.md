# An exec that goes through cleans the timers of its thread; a killed one leaves them

Read in the tree of android16-6.12-2025-09_r39 and measured on the device. What was only
read is marked so.

## What becomes of a thread's CPU timer at an exec

- Read: `begin_new_exec()` calls `de_thread()` (a thread that is not the leader takes the
  leader's tid there, and the leader is released), then `exec_mmap()`, which takes the old mm
  with `mmap_read_lock_killable()`, and it ends with `posix_cpu_timers_exit(me)`,
  `exit_itimers(me)` and `flush_itimer_signals()` (`fs/exec.c`, 1297 to 1303).
- **An exec that goes through cleans the timers of the exec'ing thread itself.** Measured:
  a thread that was not the leader, with an armed `CLOCK_THREAD_CPUTIME_ID` timer, execs and
  the exec completes: its new program runs and leaves with its own status, the wait of the
  parent answers that status, and the kernel's log has no line for it.
- **A thread killed in the wait of `exec_mmap()` for the lock of its old mm is past
  `de_thread()` and never comes to that cleanup.** Its timer stays queued in the base of the
  thread. At its exit the deletion looks its old tid up, finds no task (the leader was
  released from that tid), warns, and has the timer freed all the same.
- The status that the wait answers tells the two apart: the new program's own, or `signal 9`.
  The name of the process in `/proc/<pid>/status` is the old one's while the exec is not
  done.
- Once the tids were exchanged the old tid answers `ESRCH` to `tgkill()`. Measured: 0.9 to
  13 ms after the thread was given its exec, in a process of root's groups and in an app's.

## The warning is printed once a boot, by the dying task

- Read: `timer_lock_sighand()` warns once when it finds no task and the timer is still queued
  (`kernel/time/posix-cpu-timers.c`, 565). `__report_bug()` sets `BUGFLAG_DONE` at the first
  print and answers the hits after it without printing (`lib/bug.c`, 180 to 188); a write to
  debugfs `clear_warn_once` is what clears the flag (`kernel/panic.c`, 806 to 820).
- **The dying task prints the warning itself.** Measured as an app and as root in the
  background groups: the first thread with a timer that was killed in the wait of an exec on
  a boot died 86, 91, 105, 156, 164, 258, 377 and 385 ms after its kill, and its lines took 36 to 80 ms in
  the kernel's own timestamps. The next ones died 1.2 to 19 ms after their kill.
- **One line of the kernel's log says whether a warning is the first of its boot.** Read:
  `__warn()` adds the taint after the register dump (`kernel/panic.c`, 759). Measured: the
  dump of the first warning of a boot prints `Tainted: G           O`; printed again after
  the flag was cleared, it would carry a `W`.
- What it starts: `dmesgd` (`init` processed the action 65 to 300 ms after the warning; the
  service ran 1.0 to 2.7 s). `vendor.dumpstate-default` began 2.1 to 9 s after the warning
  and ran 2.5 to 10.5 s in the boots where it began; in one boot it did not begin: the
  kernel's log has the service `dmesgd` and, from its end to twelve seconds later, nothing of
  it.

## A reap while the timer is still allocated touches that timer only

- Read: the dying task queues the free of its timers at its exit: `exit_itimers()`,
  `posix_timer_free()`, `call_rcu()`, which is lazy on this device. The object stays as it
  was until the lazy queue of its cpu is flushed. The reap (`wait4()`, `release_task()`,
  `__exit_signal()`) takes the queued node out of the base of the dead thread:
  `timerqueue_del()` erases it and writes the node's own address into the object, and
  `ctmr->head` is cleared. Nothing outside the object is written.
- Measured, as root in the background groups and as an app: such a thread, reaped by a
  process that was in its wait before the kill. The wait answered 86, 91, 105, 164 and 377 ms after the
  kill (the printing of the warning is most of that) and nothing else came of it: the
  kernel's log has the warning and no fault.
- What flushes the lazy queue of a cpu, which would free the timer before such a reap (read:
  `rcu_nocb_try_bypass()`, `kernel/rcu/tree_nocb.h`, 393 to 470): a callback queued on that
  cpu by `call_rcu_hurry()`, which is not lazy; a grace period asked for on that cpu; a queue
  that is all lazy and older than ten seconds; a queue of `qhimark` callbacks. A lazy callback
  queued on the cpu meanwhile flushes nothing.
- The lock that stops the thread in its exec has to be let go before the reaper is free to
  wait. One `mprotect()` over 4096 one-page mappings of a range of 16384 held it for 15 to
  29 ms (as root in the background groups and as an app), where the whole range held it for
  70 to 311 ms; the thread comes to the wait in a tenth of the time of the whole pass.
