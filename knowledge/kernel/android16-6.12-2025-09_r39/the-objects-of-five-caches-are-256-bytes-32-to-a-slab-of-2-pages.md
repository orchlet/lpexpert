# The objects of posix_timers_cache, kmalloc-256, kmalloc-cg-256, skbuff_head_cache and filp are 256 bytes, 32 to a slab of 2 pages

What the kernel of android16-6.12-2025-09_r39 fixes for five caches, as `/proc/slabinfo` shows
them: their objects are 256 bytes, 32 to a slab of 2 pages. The counts of the same text are the
state of the snapshot of the emulator before anything was made, and are facts of the machine
("Where the kernel image lies in the snapshot, the slide at every boot, and what the snapshot
holds").

`/proc/slabinfo` as root, before anything was made: `posix_timers_cache` 160 active of 160 (5
slabs, all full, nothing free), `kmalloc-256` 2691 of 2752 (61 free in 86 slabs),
`kmalloc-cg-256` 256 of 256, `skbuff_head_cache` 832 of 864, `filp` 13767 of 13888. All five
have 256-byte objects, 32 to a slab of 2 pages.
