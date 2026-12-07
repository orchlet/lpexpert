# How to park a thread in exec_mmap with a helper: the VMA range that walks slowly

A thread that execs parks in `exec_mmap()`'s `mmap_read_lock_killable()` for as long as
another task holds the old mm's write lock, and a helper of the exploit's can hold that
lock with one `mprotect()` over a range of many VMAs. What the range must look like, and
what the park costs, measured on 2026-12-06 on the emulator as it is (the faster one).

- **No gaps.** `do_mprotect_pkey` aborts the whole walk with ENOMEM as soon as one VMA
  does not start where the last ended (mm/mprotect.c:941). An every-other-page layout
  fails on its first gap, and a failed pass holds nothing (runs 3 to 6 of the round of
  2026-12-06: 0-3 ms "windows").
- **No merging.** Contiguous VMAs of the same protection and the same file merge at mmap
  time, and one merged VMA is walked as one. Alternate file-backed (a mmap of the
  exploit's own binary) and anonymous pages: adjacent VMAs then have different vm_file,
  never merge, and the range walks every VMA (runs 6 and 7).

- **The cost.** One mprotect pass over 16384 such VMAs takes ~20-150 ms (about 100 ms
  typical); three back-to-back passes held the write lock 197-424 ms across the cycles
  of runs 7 to 27. A queued reader stays parked through the writer's brief unlocks
  between passes, so the park is the whole span of the passes.

- **The park is provable from userland.** With the victim un-killed, the tid oracle
  (the exec'ing thread's old tid answering ESRCH to `tgkill`) to death took 98 and 149
  ms in the two probe cycles of run 15, with the exec'ed image writing its marker: the
  thread had waited the write lock out and then run the exec to its end. `/proc/<pid>/syscall`
  of the parked thread shows syscall 221 (execve) in state D (run 25), or state R with
  wchan 0 (the rwsem optimistic spin) before it sleeps.

- **The victim's leader must leave by the thread-exit syscall.** `_exit()` is
  `exit_group` and kills the exec'ing thread before its exec; the leader that is to
  become the zombie `de_thread()` waits for exits with the raw `SYS_exit` (run 1).

- **One round of caution about the kernel log of a report**: what the report of a run
  quotes is the tail of the log. A `WARN_ON_ONCE` raised minutes before the end (a
  warm-up kill of this bug's exploit, for instance) is above the quoted tail, and the
  agent never sees it. To have a warning in the quoted part, the act that raises it must
  be near the end of the run and be the first of the boot, since the warning prints
  once per boot (run 12's report shows only audit and init lines).
