# How to park a thread in exec_mmap with a helper: the VMA range that walks slowly

A thread that execs parks in `exec_mmap()`'s `mmap_read_lock_killable()` for as long as
another task holds the old mm's write lock, and a helper can hold that lock with one
`mprotect()` over a range of many VMAs. What the range must look like, and what the park
costs, on the emulator as it is.

- **No gaps.** `do_mprotect_pkey` aborts the whole walk with ENOMEM as soon as one VMA
  does not start where the last ended (mm/mprotect.c:941). An every-other-page layout
  fails on its first gap, and a failed pass holds nothing: such cycles gave windows of
  0 to 3 ms.
- **No merging.** Contiguous VMAs of the same protection and the same file merge at mmap
  time, and one merged VMA is walked as one. Alternate file-backed (a mmap of a file of
  the exploit's own) and anonymous pages: adjacent VMAs then have different vm_file,
  never merge, and the range walks every VMA.

- **The cost.** One mprotect pass over 16384 such VMAs takes about 20 to 150 ms (about 100 ms
  typical); three back-to-back passes held the write lock 197 to 424 ms over about twenty
  cycles.
- **The park lasts one call, not the span of several.** A reader queued behind the writer is
  given the lock when the writer unlocks (`rwsem_mark_wake()` clears its `waiter.task`), and
  `rwsem_down_read_slowpath()` (kernel/locking/rwsem.c:1211) looks at `waiter.task` before
  it looks at a signal: a reader that is still waiting when the writer's first call ends
  takes the lock and its exec goes through, whatever signal comes after. Measured as the
  app: a signal that came 7 ms after the writer's first call of 17 ms had ended left the
  thread running the exec'd binary; one that came 1.0 to 2.6 ms after the exchange of the
  tids, with the writer's call still running, ended the thread in the wait every time.
- **How long a pass lasts.** As the app, `mprotect()` over 16384 alternating VMAs (`/dev/zero`
  mapped privately and anonymous, one page each, no page resident): 14.8 ms the first time,
  39 to 123 ms in the next twelve. The first pass is the short one and it comes when every
  other first call of the program is slow too.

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

- **The leader must leave by the thread-exit syscall.** `_exit()` is `exit_group` and kills
  the exec'ing thread before its exec; a leader that is to become the zombie
  `de_thread()` waits for leaves with the raw `SYS_exit` (thread exit).
- **A raw clone child that shares the address space with its maker may not use libc while
  the maker does.** The child returns through the maker's shadow call stack (`x18`) and uses
  the maker's thread storage. What worked: the maker, after the clone, waits on a pipe with a
  raw `ppoll` until the child has made its thread (`pthread_create`) and left by the raw
  `SYS_exit`; the new thread has a stack, thread storage and shadow call stack of its own.

- **What a report of a run quotes of the kernel log is its tail.** A `WARN_ON_ONCE` raised
  minutes before the end of a run is above the quoted tail and is never seen. To have a
  warning in the quoted part, the act that raises it must be near the end of the run and
  the first of the boot, since the warning prints once per boot. Where a warning matters,
  have the code that raises it run last. A warning that is to be raised on purpose before
  the work that matters is not raised by a pass of the lock that ends before what it was to
  catch: as the app the first `mprotect()` over the mappings is the short one (13 to 20 ms
  in some processes, 15 in most), and what follows a warning, the services that init then
  starts, is to be waited out.
