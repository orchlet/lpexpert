# kfree_rcu() does not free one grace period later

What the kernel of android17-6.18-2026-09_r2 does with a free deferred by `kfree_rcu()`
(`mm/slab_common.c`): the pointer goes into a per-cpu page of KVFREE_BULK_MAX_ENTR entries, the
monitor is queued 1 jiffy after the count of the cpu reached that number and otherwise after
KFREE_DRAIN_JIFFIES = 5 s, and the free runs on `rcu_reclaim_wq`, an unbound workqueue, on
whatever cpu its worker runs on. Two more facts of the kernel are in "Only caches with objects up
to 256 bytes have order-1 slabs" and "A cpu keeps its freed pages on its own lists, newest first,
several hundred order-1 pages per cpu".

Two facts of this kernel that decide whether a cross-cache reclaim can work.

## kfree_rcu() does not free one grace period later

mm/slab_common.c, kvfree_call_rcu() (line 1970): a pointer goes into a per-cpu page of
KVFREE_BULK_MAX_ENTR (about 507) entries. __schedule_delayed_monitor_work() (line 1677)
queues the monitor 1 jiffy after the per-cpu count reached KVFREE_BULK_MAX_ENTR, otherwise
after KFREE_DRAIN_JIFFIES = 5 s (HZ is 250). The monitor, queue_rcu_work() and the free
itself run on rcu_reclaim_wq, an unbound workqueue (WQ_UNBOUND | WQ_MEM_RECLAIM), so the
objects are freed on whatever cpu that worker runs on, not on the cpu that freed them.
synchronize_rcu() (sys_membarrier GLOBAL) does not wait for any of this.

Shown on the emulator: objects made half a second after a batch of deferred frees were
none of them in the pages that the batch freed. An allocation that is to take a page
freed this way must follow the frees in multiples of the batch size (or accept that the
last partial batch is only started by later frees), wait a jiffy, a grace period and a
few ms more, and take pages on every cpu.
Only caches created with a sheaf capacity use per-cpu sheaves; a cache made with
`kmem_cache_create()` and none, as the cache of the POSIX timers, takes the bulk path.
