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
  cycles. A queued reader stays parked through the writer's brief unlocks between passes,
  so the park is the whole span of the passes.

- **The park is visible from userland.** With the exec'ing thread left alive, the tid oracle
  (the thread's old tid answering ESRCH to `tgkill`) was answered 98 and 149 ms after the
  exec began, and the exec'ed image wrote its marker: the thread had waited the write lock
  out and then run the exec to its end. `/proc/<pid>/syscall` of the parked thread shows
  syscall 221 (execve) in state D, or state R with wchan 0 (the rwsem optimistic spin)
  before it sleeps.

- **The leader must leave by the thread-exit syscall.** `_exit()` is `exit_group` and kills
  the exec'ing thread before its exec; a leader that is to become the zombie
  `de_thread()` waits for leaves with the raw `SYS_exit` (thread exit).

- **What a report of a run quotes of the kernel log is its tail.** A `WARN_ON_ONCE` raised
  minutes before the end of a run is above the quoted tail and is never seen. To have a
  warning in the quoted part, the act that raises it must be near the end of the run and
  the first of the boot, since the warning prints once per boot. Where a warning matters,
  have the code that raises it run last.
