# The tracepoints of the allocator: kmem_cache_alloc is 318 and kmalloc is 319, their records, what an event of perf on them records, and how a number is checked

What the kernel of android16-6.12-2025-09_r39 fixes for the tracepoints of the allocator: their
numbers (318 and 319, in the order in which `include/trace/events/kmem.h` defines them), the
fields of their records, what an event of perf on one of them records, how a number is checked,
and that the memory of a socket option is allocated through `__kmalloc()`.

## The allocator's tracepoint, as root reads it

`events/kmem/kmem_cache_alloc/id` is `318` in three boots. Its record has no name of the cache
in this tree: `call_site` at 8, `ptr` at 16, `bytes_req` at 24, `bytes_alloc` at 32,
`gfp_flags` at 40, `node` at 48, `accounted` at 52: 56 bytes in all. `bytes_req` is the size
of the object of the cache and `bytes_alloc` the size of its slot. `/proc/slabinfo`: `cred`
has objects of 192 bytes, 21 to a slab of one page, and `sizeof(struct cred)` is 184.

## `kmalloc` is 319

- `events/kmem/kmalloc/id` is `319` on three boots, next to `kmem_cache_alloc`'s 318: the
  trace events of one file are numbered in the order in which `include/trace/events/kmem.h`
  defines them (`kmem_cache_alloc`, then `kmalloc`, then `kfree`). Its record has no
  `accounted` field: `call_site` 8, `ptr` 16, `bytes_req` 24, `bytes_alloc` 32, `gfp_flags`
  40, `node` 48: 52 bytes raw, where `kmem_cache_alloc` has 60.
- A tracepoint event says only what the thread it is open on allocates: opened by a thread on
  itself (`pid` 0) it records that thread's allocations, opened by another thread on this
  thread's tid it records this thread's.

- A number read nowhere else can be checked by asking: an event of that number on the calling
  thread, one allocation made there and then, and its size in the ring says whose number it is.

- Memory that a socket option is made of comes through `__kmalloc()` (`sock_kmalloc()` in
  `net/core/sock.c`), so it is on 319 and never on 318. Measured as root: an event of 319
  open on a thread that made 160 routing-header options of 192 bytes with
  `setsockopt(IPV6_RTHDR)` saw 480 records, 160 of them with `bytes_req` 256 and
  `bytes_alloc` 256. An event of 319 on each of eight threads, one a cpu, told after the fact
  which thread's option covered an address read from a record of 318, or that none did.
