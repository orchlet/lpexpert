# An exec that goes through cleans the timers of its thread; a killed one leaves them

What the kernel of android16-6.12-2025-09_r39 does with the CPU timers of a thread at an exec: an
exec that goes through cleans the timers of the exec'ing thread, one killed in the wait of
`exec_mmap()` for the lock of its old mm leaves them queued past `de_thread()`, and a reap that
comes before their lazy free writes nothing outside the timer. The times in the text are facts of
the machine ("What an exec and a kill cost on the emulator", "How long one mprotect over many
one-page mappings holds the lock of the mm on the emulator").

Read in the tree of android16-6.12-2025-09_r39 and measured on the emulator. What was only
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
- Once the tids were exchanged the old tid answers `ESRCH` to `tgkill()`.

## A reap while the timer is still allocated touches that timer only

- Read: the dying task queues the free of its timers at its exit: `exit_itimers()`,
  `posix_timer_free()`, `call_rcu()`, which is lazy in this build. The object stays as it
  was until the lazy queue of its cpu is flushed. The reap (`wait4()`, `release_task()`,
  `__exit_signal()`) takes the queued node out of the base of the dead thread:
  `timerqueue_del()` erases it and writes the node's own address into the object, and
  `ctmr->head` is cleared. Nothing outside the object is written.

- What flushes the lazy queue of a cpu, which would free the timer before such a reap (read:
  `rcu_nocb_try_bypass()`, `kernel/rcu/tree_nocb.h`, 393 to 470): a callback queued on that
  cpu by `call_rcu_hurry()`, which is not lazy; a grace period asked for on that cpu; a queue
  that is all lazy and older than ten seconds; a queue of `qhimark` callbacks. A lazy callback
  queued on the cpu meanwhile flushes nothing.
