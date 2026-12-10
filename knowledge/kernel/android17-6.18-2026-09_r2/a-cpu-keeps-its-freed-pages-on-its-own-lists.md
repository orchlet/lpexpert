# A cpu keeps its freed pages on its own lists, newest first, several hundred order-1 pages per cpu

What the kernel of android17-6.18-2026-09_r2 does with a page that is freed (`mm/page_alloc.c`):
a cpu keeps its freed pages on its own lists, one per order, newest first, `pcp->count` held
against `pcp->high`, several hundred order-1 pages per cpu; when the count reaches high the oldest
pages go back to the buddy allocator, and an allocation takes the head of its own cpu's list.

A cpu keeps its freed pages on its own lists (one per order), newest first. The limit is not
a few dozen pages: pcp->count (pages of all orders) is held against pcp->high (mm/page_alloc.c
free_frozen_page_commit(), nr_pcp_high()), and high_min is the zone's low watermark split
over its cpus, at least 4 x batch (zone_highsize()): several hundred order-1 pages per cpu.
When count reaches high, the oldest pages go back to the buddy allocator, where any cpu can
take them. An allocation takes the head of its own cpu's list.
