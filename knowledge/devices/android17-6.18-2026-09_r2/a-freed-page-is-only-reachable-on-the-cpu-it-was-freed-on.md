# A freed page is only reachable on the cpu it was freed on

What the source says about it.

## Where a deferred free runs

`rcu_reclaim_wq` is `alloc_workqueue("kvfree_rcu_reclaim", WQ_UNBOUND | WQ_MEM_RECLAIM, 0)`
(mm/slab_common.c:2201), and the bulk free runs in its worker (kfree_rcu_work(),
kvfree_rcu_bulk()). The work is queued from the cpu whose timer fired, but the worker
itself is placed by the scheduler like any woken thread: an idle cpu if there is one,
otherwise its previous cpu (kernel/sched/fair.c select_idle_sibling()). A cpu that is
idle while the rest works collects those workers, and they stay there.

## Where the page then is

An emptied slab of two pages goes to the per-cpu list of order-1 pages of the cpu that runs
the worker, at the head. A later allocation on that cpu takes the head of that list; an
allocation on another cpu never sees it. The list holds several hundred pages before it
gives any back to the buddy allocator (see frees-are-delayed-and-only-small-slabs-are-order-1).

An allocation of 3500 objects of 256 bytes takes 109 pages, the newest 109 of its own cpu's list. So
the pages freed together are within reach of one cpu's allocations only if fewer than 109 of them land
on that cpu.
