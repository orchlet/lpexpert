# A timer left in the tree by a won delete is read at the end of every exec of the helper (run 38)

The warning of the bug (`posix_cpu_timer_del+0xe0`, kernel/time/posix-cpu-timers.c:494) was
in the kernel log of run 38, as the app. 190 ms later the device panicked, in a thread of the
helper on cpu 7 that came back to user mode after an exec: `collect_posix_cputimers` took the
stale node off the tree and `timerqueue_del` followed a head read from its memory: "Unable to
handle kernel paging request at virtual address b0a959ea8f29682b",
`pc : timerqueue_del+0x28/0x70`, `lr : collect_posix_cputimers+0x1a4/0x218`, call trace
`timerqueue_del` <- `collect_posix_cputimers` <- `posix_cpu_timers_work` <-
`task_work_run` <- `exit_to_user_mode_loop` <- `el0_svc`. x1 (the node) was the stale node
of the warning (0xffffff80ee7a26e0, at offset 224 of the slot 0xffffff80ee7a2600), x0 (the
head) the garbage. "Kernel panic - not syncing: Oops: Fatal exception".

What the run says, with the source it points at:

- **A won delete does not stop the device by itself.** The wins of runs 21, 28, 31, 32 and
  39 went on. What killed it in run 38 was a walk of the tree while the helper was still
  running.
- **The tree of the helper is walked at the end of an exec.** `collect_timerqueue` reads the
  first node of each base and takes it off when its expiry has passed. Any delete whose
  expiry is the earliest of the base asks for that walk (`disarm_timer`): every timer of a
  racer, when all share one expiry. The walk is a task work of a thread of the helper.
- **The stale node is that first node** once the timers older than it are deleted, and what
  its freed page holds then is what is read. In run 38: an expiry that had passed and a head
  that was garbage, so the page had been given to others during the pass.
- The task_struct of the old leader named by the warning had the address of the thread that
  panicked: the slot had been taken again in the meantime.

Not shown by a run: what took the page, and when a block of freed timers is handed back
(read in mm/slab_common.c instead).
