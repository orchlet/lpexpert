# Inside posix_timer_delete the caller stands between the two reads of the delete with the lock of the timer held and interrupts off

What the kernel of android17-6.18-2026-09_r2 does inside `posix_timer_delete`
(`kernel/time/posix-timers.c`), read in the source: the caller is between the two reads of the
delete with the lock of the timer held and interrupts off, so nothing in the guest can stop a
thread there. The stops of the host are facts of the machine ("How long a busy thread is held
on the emulator, and how often").

Read from the source, not from a measurement: inside `posix_timer_delete`
(kernel/time/posix-timers.c) the caller is between the two reads of the delete with the lock of
the timer held and interrupts off. So nothing in the guest can stop a thread there; a stop at
that point comes from the host alone.
