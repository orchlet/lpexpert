# The per-cpu data that a timerfd and a task pinned on a cpu let an app read

Two places of the kernel of android17-6.18-2026-09_r13 where the address of per-cpu data shows in
what an app reads: the clock base a timerfd holds, and the current task of the runqueue of a cpu.
The section heading of the old document is kept above them.

## The kernel as the app meets it

- A timerfd made with `CLOCK_MONOTONIC` holds at +48 the address of the first clock base of
  the timer bases of the cpu where it was armed last: the per-cpu `hrtimer_bases` of that
  cpu plus 64. Timerfds armed again while their process sat on another cpu point at the area
  of that cpu.
- `curr` of the runqueue of a cpu, read by a task pinned on that cpu, is that task's own
  `task_struct`: a cred pointer written at that address took effect in that task at once.
