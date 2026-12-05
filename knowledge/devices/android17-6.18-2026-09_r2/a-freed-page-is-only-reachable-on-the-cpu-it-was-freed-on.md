# A freed page is only reachable on the cpu it was freed on

What a run showed, and what the source says about it.

## Run 23

Seven racers (cpus 0..6) deleted 1530-2040 timers per round on one helper that exec-ed on
cpu 7; every cpu sprayed 3500 objects of 256 bytes after the pass. The kernel log ended in
the tail of a stack trace (`el0t_64_sync_handler+0x20/0x130`, `el0t_64_sync+0x1c4/0x1c8`)
followed 23 ms later by init starting `dmesgd`. The same tail follows the race's own
`WARNING: CPU: 7 PID: 5085 at kernel/time/posix-cpu-timers.c:494
posix_cpu_timer_del+0xe0/0x160` in the log of run 12, so this was a win, at about 155 s
into the run. It was not captured: no `ESCAPED`, the token stayed unreadable.

## Where a deferred free runs

`rcu_reclaim_wq` is `alloc_workqueue("kvfree_rcu_reclaim", WQ_UNBOUND | WQ_MEM_RECLAIM, 0)`
(mm/slab_common.c:2201), and the bulk free runs in its worker (kfree_rcu_work(),
kvfree_rcu_bulk()). The work is queued from the cpu whose timer fired, but the worker
itself is placed by the scheduler like any woken thread: an idle cpu if there is one,
otherwise its previous cpu (kernel/sched/fair.c select_idle_sibling()). A cpu that is
idle while the rest works (here cpu 7 during the create phase, when the helper had
nothing to do) collects those workers, and they stay there.

## Where the page then is

An emptied 8 KiB timer slab goes to the per-cpu list of order-1 pages of the cpu that runs
the worker, at the head. A later allocation on that cpu takes the head of that list; an
allocation on another cpu never sees it. The list holds several hundred pages before it
gives any back to the buddy allocator (see frees-are-delayed-and-only-small-slabs-are-order-1).

A spray of 3500 objects takes 109 pages, the newest 109 of its own cpu's list. So the
pages of one round are within reach only if fewer than that land on any one cpu.

## What was done with it (run 24, not yet run)

Fewer timers per racer (1530 = 3 batches = 73 slab pages), the helper exec-ing from its
first image so that its cpu is never idle, a nice-19 thread on that cpu for the gaps
between execs, and /proc/zoneinfo per-cpu counts printed in a few rounds to show where
the freed pages land.
