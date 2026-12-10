# The leader must leave by the thread-exit syscall

What the kernel of android17-6.18-2026-09_r13 does on the exit of a leader whose thread is to exec:
`_exit()` is `exit_group` and kills the exec'ing thread before its exec, so a leader that is to
become the zombie `de_thread()` waits for leaves with the raw `SYS_exit`. The text states the rule
twice.

- **The leader must leave by the thread-exit syscall.** `_exit()` is `exit_group` and kills
  the exec'ing thread before its exec; a leader that is to become the zombie
  `de_thread()` waits for leaves with the raw `SYS_exit` (thread exit).

- A thread that is to exec must not be killed by its own leader's exit: `_exit()` is
  `exit_group` and takes the whole thread group with it. A leader that is to become the
  zombie `de_thread()` waits for leaves with the raw `SYS_exit` (thread exit) instead.
