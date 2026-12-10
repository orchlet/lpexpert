# The numbers of the tracepoints in this tree

The numbers that the kernel of this release gives to five tracepoints of the allocator and of
the pages, and the check that the number of `kmem_cache_alloc` in a ring of perf and a kprobe
on the return of the same call name the same object.

- The numbers of the tracepoints in this tree: `kmem_cache_alloc` 318, `kmalloc` 319,
  `mm_page_alloc` 324, `mm_page_pcpu_drain` 326, `mm_page_alloc_extfrag` 327. The number of
  `kmem_cache_alloc` (318) in a ring of perf gave the address of an object, and a kprobe on
  the return of the same call gave the same address.
