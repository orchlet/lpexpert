# The warning that the deletion of the timer of a thread killed in an exec prints is printed once a boot, by the dying task, and its taint tells the first of a boot

What the kernel of android16-6.12-2025-09_r39 does with the warning that `timer_lock_sighand()`
prints when it finds no task and the timer is still queued: it is printed once a boot, by the task
that is dying, and the taint in its line says whether it is the first of the boot. The times in the
text are facts of the machine ("How long one mprotect over many one-page mappings holds the lock of
the mm on the emulator", "What the first warning of a boot starts, and how long it runs, on the
emulator"), and what the warning starts is the image's ("What runs around an app on this image, as
the kernel's log shows it").

## The warning is printed once a boot, by the dying task

- Read: `timer_lock_sighand()` warns once when it finds no task and the timer is still queued
  (`kernel/time/posix-cpu-timers.c`, 565). `__report_bug()` sets `BUGFLAG_DONE` at the first
  print and answers the hits after it without printing (`lib/bug.c`, 180 to 188); a write to
  debugfs `clear_warn_once` is what clears the flag (`kernel/panic.c`, 806 to 820).
- **The dying task prints the warning itself.** Measured as an app and as root in the
  background groups: the first thread with a timer that was killed in the wait of an exec on
  a boot died 86, 91, 105, 156, 164, 258, 377 and 385 ms after its kill, and its lines took 36
  to 80 ms in the kernel's own timestamps. The next ones died 1.2 to 19 ms after their kill.
- **One line of the kernel's log says whether a warning is the first of its boot.** Read:
  `__warn()` adds the taint after the register dump (`kernel/panic.c`, 759). Measured: the
  dump of the first warning of a boot prints `Tainted: G           O`; printed again after
  the flag was cleared, it would carry a `W`.
