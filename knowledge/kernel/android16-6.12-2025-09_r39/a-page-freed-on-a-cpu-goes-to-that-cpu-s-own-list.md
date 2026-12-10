# A page that is freed goes to the list of the cpu that frees it, and is taken by the next allocation of that order on that cpu

What the allocator of the kernel of android16-6.12-2025-09_r39 does with a page that is given
back, read in `mm/page_alloc.c`: `free_unref_page()` puts it on the per-cpu list of the cpu that
frees it, and `rmqueue_pcplist()` hands out the first of that list to the next allocation of that
order on that cpu.

## A page freed on a cpu goes to that cpu's own list

Read in `mm/page_alloc.c`, not shown by a measurement of itself: `free_unref_page()` puts a page
of an order up to `PAGE_ALLOC_COSTLY_ORDER` on the per-cpu list of the cpu that frees it, and
`rmqueue_pcplist()` hands out the first of that list to the next allocation of that order on
that cpu; a list over its high watermark is given to the buddy in bulk. So a page freed by
`rcuop/<cpu>` is to be had by an allocation on the cpu where that kthread ran at that moment,
and by nothing on another cpu until the list overflows.
