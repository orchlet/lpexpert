# Frees are lazy on android16-6.12-2025-09_r39, and a grace period ends for everyone

Shown by the development runs 7 to 9 of 2026-12-05 (as root), and read in the tree. What a
run shows is marked so; the rest is read in the source and is to be checked against a run.

## A deferred free waits for a flush

- `call_rcu()` and `kfree_rcu()` are lazy here (`CONFIG_RCU_LAZY`, on by default): the callback
  goes to the bypass queue of its cpu and stays there for ten seconds (`LAZY_FLUSH_JIFFIES`)
  unless something flushes it (read in `kernel/rcu/tree.c` and `tree_nocb.h`).
- **A grace period asked for flushes the bypass queue of the calling cpu only.** Read in the
  tree: `call_rcu()` queues a lazy callback in the bypass queue of the cpu it is called on.
  `membarrier(MEMBARRIER_CMD_GLOBAL, 0, 0)`, which a process of the shell user may call, is
  `synchronize_rcu()`, then `synchronize_rcu_normal()`, then `wait_rcu_gp(call_rcu_hurry)`: it
  queues one callback that is not lazy on the calling cpu, and `rcu_nocb_try_bypass()` flushes
  that cpu's bypass queue before it. It returns when that grace period has ended and its own
  callback has run. The bypass queues of the other cpus are not touched: a lazy callback there
  waits for a grace period asked for on its own cpu, for a callback that is not lazy queued on
  it by any task, for ten seconds, or for more than twice `qhimark` callbacks. Shown by runs 21
  to 23 of 2026-12-05 (as root): called from another cpu than the one where the lazy callbacks
  were queued, it released none of them in the round (a deleted timer was still in its slab
  350 ms after the call); in the runs before, where the call came from the cpu they were queued
  on, their pages came back in every round. Durations: 18 to 46 ms in six rounds of one boot,
  21 to 57 ms on another, 102 ms once; the first call of a process took 262 ms once.
- A callback is queued on the cpu its caller runs on, and a child inherits the affinity of the
  thread that made it. A thread pinned to one cpu, and all it forked meanwhile, have their
  callbacks flushed by a grace period asked for on that cpu.
- The callbacks of a cpu run in the order in which they were queued (the bypass queue is
  appended to the main list in order), in the kthread `rcuop/<cpu>`. That kthread is bound to
  no cpu, and calls `cond_resched()` after every callback, so it may be moved from one cpu to
  another in the middle of a batch.
- A grace period begun before a callback is queued does not release it: the task that queues
  it must have run first. A dying task queues the callback that frees its POSIX timers in
  `exit_itimers()`, before `exit_mm()` waits for the lock of its old mm (read in
  `kernel/exit.c`, and shown by run 22: the warning of a killed exec is printed within 0.1 ms
  of the kill, the task is a zombie only when the lock is let go).

## The end of a grace period releases the callbacks of every task

A flush asks for a grace period, and a grace period ends for all: every callback that waited
for it, on every cpu, runs then. Shown in the trace of the order-1 pages freed and taken in the
window of a round (run 9). Only callbacks already out of a bypass queue wait for a grace
period: the flush that precedes the grace period asked for on a cpu moves into the wait every
lazy callback queued on that cpu, the system's along with the caller's own, which is why
hundreds of pages come back with the caller's. The counts of that trace:

| round | order-1 pages freed | taken | what ran |
|---|---|---|---|
| first, before any warning | 43 | 62 | `init`, `rcuop/4` 31, `rcuop/6` 10 |
| after the first warning | 546 | 51 | `rcuop/0` 514 |
| | 560 | 113 | `rcuop/0` 497, `lsof` 27 |
| | 962 | 311 | `rcuop/0` 959, `lsof` 251 |
| | 22 | 263 | `lsof` 168, `screencap` 44 |
| | 537 | 110 | `rcuop/0` 488, `ip` 48 |
| | 928 | 46 | `rcuop/0` 928 |

In the eighth run 635 order-1 pages were freed in the window of a round and 316 taken. So the
page of a victim that comes back at the end of a grace period is one of hundreds that come
back in that same moment, and it was taken by the exploit's spray in 1 round of 7 on that boot
(and in 1 of 1 on the boot of the eighth run).

## The first warning of a boot starts a report of the device

The kernel's own log, run 9: the bug's `WARNING` at 382.10 s; `init: starting service
'dmesgd'` at 382.18 s (`/system/etc/init/dmesgd.rc`, on `bootreceiver.enable=1`), done in
2.7 s. From the next round on the trace shows `lsof`, `screencap`, `logcat`,
`bugreport_procd`, `ip`, `ip6tables-resto`, `modinfo`, `date`, `sleep`, `sh` taking order-1
pages by the hundred: a bugreport runs for tens of seconds after the warning. A second round
begun in that time meets their frees. What an app can read of it (`/proc/vmstat`) has not been
measured yet.

## The first seconds after the snapshot

Tenth run: `/proc/vmstat`'s `pgfree` grew by 35510 pages in a second at the start of the run
(measured from 55 to 155 ms after it began); the system was quiet enough for the exploit by
the seventh second. A fresh process there finds every cpu busy: eight `sched_setaffinity` in
turn took 27 s of wall.

## A page freed on a cpu goes to that cpu's own list

Read in `mm/page_alloc.c`, not shown by a run of itself: `free_unref_page()` puts a page of an
order up to `PAGE_ALLOC_COSTLY_ORDER` on the per-cpu list of the cpu that frees it, and
`rmqueue_pcplist()` hands out the first of that list to the next allocation of that order on
that cpu; a list over its high watermark is given to the buddy in bulk. So the page of a victim
freed by `rcuop/<cpu>` is to be had by an allocation on the cpu where that kthread ran at
that moment, and by nothing on another cpu until the list overflows. In the runs up to the
ninth every thread of the exploit's spray was on cpu 0 (the fault of the pin, see "Where the
image lies"), which is one reason its page was taken once in seven rounds.

Shown by the tenth run: the page was freed before any allocation made after the grace period
returned (the object whose free gives it back was the last callback queued), on cpu 6, where
the callback kthread ran; in the same window `rcuop/2` freed 159 order-1 pages and `rcuop/6`
20 (the system's callbacks, released by the same grace period), and the page was still taken
by the exploit's thread on cpu 6, as the fourth new slab it asked for. The pages freed on
another cpu's list did not come before it.
