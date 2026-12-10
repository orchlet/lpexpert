# How a thread that execs parks in `exec_mmap`, and how the park shows in `/proc`

What the kernel of android17-6.18-2026-09_r13 does with a thread that execs while another task holds
the write lock of the old mm: it waits in `exec_mmap()`, a reader queued behind the writer takes the
lock when the writer's first call ends, whatever signal comes after, and the park shows in
`/proc/<pid>/syscall` and `/proc/<tgid>/status`. The times in the text are facts of the machine
("How long one mprotect over many one-page mappings holds the lock of the mm on the emulator").

A thread that execs parks in `exec_mmap()`'s `mmap_read_lock_killable()` for as long as
another task holds the old mm's write lock, and a helper can hold that lock with one
`mprotect()` over a range of many VMAs. What the range must look like, and what the park
costs, on the emulator as it is.

- **The park lasts one call, not the span of several.** A reader queued behind the writer is
  given the lock when the writer unlocks (`rwsem_mark_wake()` clears its `waiter.task`), and
  `rwsem_down_read_slowpath()` (kernel/locking/rwsem.c:1211) looks at `waiter.task` before
  it looks at a signal: a reader that is still waiting when the writer's first call ends
  takes the lock and its exec goes through, whatever signal comes after. Measured as the
  app: a signal that came 7 ms after the writer's first call of 17 ms had ended left the
  thread running the exec'd binary; one that came 1.0 to 2.6 ms after the exchange of the
  tids, with the writer's call still running, ended the thread in the wait every time.

- **The park is visible from userland.** With the exec'ing thread left alive, the tid oracle
  (the thread's old tid answering ESRCH to `tgkill`) was answered 98 and 149 ms after the
  exec began, and the exec'ed image wrote its marker: the thread had waited the write lock
  out and then run the exec to its end. `/proc/<pid>/syscall` of the parked thread shows
  syscall 221 (execve) in state D, or state R with wchan 0 (the rwsem optimistic spin)
  before it sleeps.
- **Three more signs in `/proc/<tgid>/status`, readable by another process of the app.**
  Right after the exchange of the tids `State:` reads `R` and then `S`: the thread sleeps in
  the wait. `Name:` says where the thread ended: `__set_task_comm(me, ...)` is at
  fs/exec.c:1268, after `exec_mmap()` at 1173, so a thread killed in the wait keeps the name
  it was given with `prctl(PR_SET_NAME)` and one whose exec went through carries the new
  binary's name. `voluntary_ctxt_switches:` counts the sleeps: one for the park, one more
  when `exit_mm()` waits for the lock of the old mm again.
