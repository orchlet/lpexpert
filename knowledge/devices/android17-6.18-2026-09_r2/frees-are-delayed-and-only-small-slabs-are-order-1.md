# Deferred frees and slab orders on android17-6.18-2026-09_r2

Two facts of this kernel that decide whether a cross-cache reclaim can work.

## kfree_rcu() does not free one grace period later

mm/slab_common.c, kvfree_call_rcu() (line 1970): a pointer goes into a per-cpu page of
KVFREE_BULK_MAX_ENTR (about 507) entries. __schedule_delayed_monitor_work() (line 1677)
queues the monitor 1 jiffy after the per-cpu count reached KVFREE_BULK_MAX_ENTR, otherwise
after KFREE_DRAIN_JIFFIES = 5 s (HZ is 250). The monitor, queue_rcu_work() and the free
itself run on rcu_reclaim_wq, an unbound workqueue (WQ_UNBOUND | WQ_MEM_RECLAIM), so the
objects are freed on whatever cpu that worker runs on, not on the cpu that freed them.
synchronize_rcu() (sys_membarrier GLOBAL) does not wait for any of this.

Shown on the device: objects made half a second after a batch of deferred frees were
none of them in the pages that the batch freed. An allocation that is to take a page
freed this way must follow the frees in multiples of the batch size (or accept that the
last partial batch is only started by later frees), wait a jiffy, a grace period and a
few ms more, and take pages on every cpu.
Only caches created with a sheaf capacity use per-cpu sheaves; a cache made with
`kmem_cache_create()` and none, as the cache of the POSIX timers, takes the bulk path.

## Only caches with objects up to 256 bytes have order-1 slabs

mm/slub.c calculate_order(): min_objects is 4 * (fls(nr_cpus) + 1), 20 for 8 cpus, and
the smallest order up to slub_max_order (3) that holds them is taken. On 8 cpus:
kmalloc-256 is order 1 (32 objects per 8 KiB page), kmalloc-512 is order 2, kmalloc-1k,
kmalloc-2k and kmalloc-4k are order 3. A freed order-1 slab can only be taken back by
kmalloc-256 (also kmalloc-cg-256) or by a dedicated cache of that size.

Objects of 256 bytes were allocated from all 8 cpus, 28000 sockets held without problem
(RLIMIT_NOFILE is 524288). A sticky routing header of 192 bytes gives a 64 + 192 = 256 byte
object; one socket holds one, so 32 sockets per freed page.

A cpu keeps its freed pages on its own lists (one per order), newest first. The limit is not
a few dozen pages: pcp->count (pages of all orders) is held against pcp->high (mm/page_alloc.c
free_frozen_page_commit(), nr_pcp_high()), and high_min is the zone's low watermark split
over its cpus, at least 4 x batch (zone_highsize()): several hundred order-1 pages per cpu.
When count reaches high, the oldest pages go back to the buddy allocator, where any cpu can
take them. An allocation takes the head of its own cpu's list.
