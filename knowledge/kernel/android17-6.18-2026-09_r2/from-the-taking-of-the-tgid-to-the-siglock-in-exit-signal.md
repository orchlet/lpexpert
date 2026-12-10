# From the taking of the tgid to the siglock in __exit_signal(): two more transfer_pid(), two list replacements, write_unlock_irq(), percpu_up_write() and the start of release_task()

What the kernel of android17-6.18-2026-09_r2 does between the taking of the tgid
(`transfer_pid()` of `PIDTYPE_TGID`) and the siglock in `__exit_signal()` at an exec from a thread
that is not the leader: two more `transfer_pid()`, two list replacements, `write_unlock_irq()`,
`percpu_up_write()` and the start of `release_task()`. The rate of the race and the times are
facts of the machine ("How often the race between a pid lookup and a sighand lock is won against a
non-leader exec", "What an exec and a kill cost on the emulator").

## What the kernel does between the two events

- From `transfer_pid()` of `PIDTYPE_TGID` (the taking) to the siglock in `__exit_signal()`:
  two more `transfer_pid()`, two list replacements, `write_unlock_irq()`,
  `percpu_up_write()` and the start of `release_task()`.
