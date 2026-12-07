# How a krcp block and SLUB's lists hand a freed posix-timer slab back to the page allocator

What the source of this build says (read on 2026-12-06, round 2; no run has
contradicted it yet — the round-1 reclaim failed exactly as this model predicts,
which is the evidence so far).

## The block frees in reverse queue order

`kfree_bulk` -> `build_detached_freelist` (mm/slub.c:7376) walks the records
array BACKWARDS from `p[--size]`, grouping consecutive same-slab records (look
ahead 3). Records queued earlier free later. A `kfree_rcu` record queues on the
CPU that called it; the block of `KVFREE_BULK_MAX_ENTR` = 507 records is handed
to the monitor 1 jiffy after the CPU's krc_count reaches 507
(mm/slab_common.c:1682), and the actual `kfree_bulk` runs in the unbound
`rcu_reclaim_wq` worker after one grace period — on any CPU.

## A full slab's first free parks it frozen on the freeing CPU's partial list

`__slab_free` (mm/slub.c:5949): the first free of a FULL slab (`prior == NULL`,
not frozen) takes no node lock and calls `put_cpu_partial(s, slab, 1)` — even
when that one bulk call empties the whole slab. Frees into a frozen slab change
nothing list-wise. `put_cpu_partial` (mm/slub.c:4019) flushes the whole existing
cpu-partial list through `__put_partials` only when a push finds it already at
`cpu_partial_slabs` — for posix_timers_cache (384 B, order-1, 21 objects) that
is `DIV_ROUND_UP(2*52, 21)` = 5, and `min_partial` = 5.

`__put_partials` (mm/slub.c:3944) walks the flushed list: an EMPTY slab is
discarded only while node `nr_partial >= min_partial`, else it is parked on the
node partial list (which tops `nr_partial` up); a slab with objects left goes to
the node partial list. So a flush that carries a slab with one live object plus
several empty slabs both parks the first on the node and guarantees
`nr_partial >= 5` in one act.

A slab ON the node partial list that empties (`prior != NULL`,
`on_node_partial`) with `nr_partial >= 5` is discarded at once (mm/slub.c:6033)
-> `__free_slab` -> `free_frozen_pages(order=1)` -> `list_add` at the HEAD of
the freeing CPU's order-1 PCP list (mm/page_alloc.c:3102): the last page freed
on a CPU is the first order-1 page its next slab allocation takes.

## What a reclaim must therefore arrange

Queue the victim's record FIRST (it frees LAST), delete the co-tenants of its
slab next-to-last (their first free pushes the full victim's slab onto the
worker's cpu-partial list with the victim's object alone alive), then delete
whole slabs' worth of own timers (>= 5 pushes after that) so a flush moves the
victim's slab to the node partial list while its object is still alive, and
have half-emptied slabs of own timers standing on the node partial list
(`nr_partial >= 5`). The victim's own record, freeing last, then empties the
slab ON the node partial list and its page is the block's last free.
Round 1's groom queued the co-tenants AFTER its fill deletes and provided no
pushes after the victim's slab, so the slab ended empty and frozen on the
worker's cpu-partial list and its page never reached the allocator (525/525
misses).
