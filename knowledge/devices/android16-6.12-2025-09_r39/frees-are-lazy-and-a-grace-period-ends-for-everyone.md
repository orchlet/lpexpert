# Frees are lazy on android16-6.12-2025-09_r39, and a grace period ends for everyone

Measured as root, and read in the tree. What a measurement showed is marked so; the
rest is read in the source and is to be checked against a measurement.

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
  it by any task, for ten seconds, or for more than twice `qhimark` callbacks. Measured as
  root: called from another cpu than the one where the lazy callbacks were queued, it released
  none of them (a deleted timer was still in its slab 350 ms after the call); called from the
  cpu they were queued on, it released them every time. Durations: 18 to 46 ms on one boot,
  21 to 57 ms on another, 102 ms once; the first call of a process took 262 ms once.
- Durations in three more boots, each asked for by a thread pinned to cpu 0: 17 to 74 ms in
  eight rounds and 26 to 45 ms in three, the other cpus idle or spinning in user mode. With
  eight threads at nice -20 spinning on the eight cpus meanwhile: 203 ms. **The kthreads of
  RCU wait behind spinners at that priority.** With eight threads at nice 0 making one socket
  option every 150 us on the eight cpus: 43 and 82 ms in a quiet moment, 205 and 222 ms while
  the services of the first warning's report were beginning (see below).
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
  `kernel/exit.c`, and measured: a task killed in an exec is a zombie only when the lock of
  its old mm is let go).

## The end of a grace period releases the callbacks of every task

A flush asks for a grace period, and a grace period ends for all: every callback that waited
for it, on every cpu, runs then. Shown in the trace of the order-1 pages freed and taken in
the window of a grace period. Only callbacks already out of a bypass queue wait for a grace
period: the flush that precedes the grace period asked for on a cpu moves into the wait every
lazy callback queued on that cpu, the system's along with the caller's own, which is why
hundreds of pages come back with the caller's. The counts of that trace:

| measure | order-1 pages freed | taken | what ran |
|---|---|---|---|
| first, before any warning | 43 | 62 | `init`, `rcuop/4` 31, `rcuop/6` 10 |
| after the first warning | 546 | 51 | `rcuop/0` 514 |
| | 560 | 113 | `rcuop/0` 497, `lsof` 27 |
| | 962 | 311 | `rcuop/0` 959, `lsof` 251 |
| | 22 | 263 | `lsof` 168, `screencap` 44 |
| | 537 | 110 | `rcuop/0` 488, `ip` 48 |
| | 928 | 46 | `rcuop/0` 928 |

In another such window 635 order-1 pages were freed and 316 taken. So a page that comes
back at the end of a grace period is one of hundreds that come back in that same moment.

## The first warning of a boot starts a report of the device

The kernel's own log: a `WARNING` at 382.10 s; `init: starting service 'dmesgd'` at 382.18 s
(`/system/etc/init/dmesgd.rc`, on `bootreceiver.enable=1`), done in 2.7 s. From then on the
trace shows `lsof`, `screencap`, `logcat`, `bugreport_procd`, `ip`, `ip6tables-resto`,
`modinfo`, `date`, `sleep`, `sh` taking order-1 pages by the hundred: a bugreport runs for
tens of seconds after the warning. Work begun in that time meets their frees.

In three more boots `dmesgd` began 116 to 232 ms after the warning and ran 1.6 to 2.0 s;
`vendor.dumpstate-default` began 2.3, 6.3 and 9 s after the warning and ran 2.5, 7.9 and
10.5 s. An order-1 page that came back in the last second of that service was taken by
another allocator of the system (once in three boots); in the rounds made while the service
ran otherwise the page was still had by the thread that waited for it.

## The first seconds after the snapshot

`/proc/vmstat`'s `pgfree` grew by 35510 pages in a second in the first seconds after the app starts (measured
from 55 to 155 ms after it began); the system was quiet by the seventh second. A fresh
process there finds every cpu busy: eight `sched_setaffinity` in turn took 27 s of wall.

## A page freed on a cpu goes to that cpu's own list

Read in `mm/page_alloc.c`, not shown by a measurement of itself: `free_unref_page()` puts a page of an
order up to `PAGE_ALLOC_COSTLY_ORDER` on the per-cpu list of the cpu that frees it, and
`rmqueue_pcplist()` hands out the first of that list to the next allocation of that order on
that cpu; a list over its high watermark is given to the buddy in bulk. So a page freed by
`rcuop/<cpu>` is to be had by an allocation on the cpu where that kthread ran at that moment,
and by nothing on another cpu until the list overflows.

Measured: the page was freed before any allocation made after the grace period returned (the
object whose free gives it back was the last callback queued), on cpu 6, where the callback
kthread ran; in the same window `rcuop/2` freed 159 order-1 pages and `rcuop/6` 20 (the
system's callbacks, released by the same grace period), and the page was still taken by a
thread on cpu 6, as the fourth new slab it asked for. The pages freed on another cpu's list
did not come before it.

In three other boots, in five rounds: the callback kthread of cpu 0 (`rcuop/0`) ran on cpu 4
in four of them and on cpu 3 in one, and, in the two whose trace of the pages was kept, freed
the order-1 page 35 and 117 ms after the dying task had been parked; the thread of that cpu
took it 3 and 6.7 ms later, as the second new slab it asked for. So the cpu is not the same
from one boot to the next: a thread has to sit on every cpu for one of them to be the first
to ask that cpu for a page of that order.

The list is not kept for long. In one round `rcuop/0` freed an order-1 page on cpu 2, and
200 ms later `rcuop/2`, freeing pages on that cpu, drained the cpu's list to the buddy
allocator (`mm_page_pcpu_drain`: the list was over its mark); 550 ms after that a thread of
`binder` on cpu 4 had the two pages with two allocations of order 0 (`GFP_NOWAIT`). Nothing
had asked cpu 2 for a page in those 200 ms. Where a thread of the test sat ready on that
cpu, the page was had 0.6 and 1.2 ms after it came back.
