# Only caches with objects up to 256 bytes have order-1 slabs

What the kernel of android17-6.18-2026-09_r2 fixes for the orders of its slabs (`mm/slub.c
calculate_order()`): min_objects is 4 * (fls(nr_cpus) + 1), 20 for 8 cpus, and the smallest order up
to slub_max_order (3) that holds them is taken, so that kmalloc-256 is order 1 and kmalloc-512 and
above are not. The limit of open files in the same lines is the image's ("What an app is on this
image").

## Only caches with objects up to 256 bytes have order-1 slabs

mm/slub.c calculate_order(): min_objects is 4 * (fls(nr_cpus) + 1), 20 for 8 cpus, and
the smallest order up to slub_max_order (3) that holds them is taken. On 8 cpus:
kmalloc-256 is order 1 (32 objects per 8 KiB page), kmalloc-512 is order 2, kmalloc-1k,
kmalloc-2k and kmalloc-4k are order 3. A freed order-1 slab can only be taken back by
kmalloc-256 (also kmalloc-cg-256) or by a dedicated cache of that size.

Objects of 256 bytes were allocated from all 8 cpus, 28000 sockets held without problem
(RLIMIT_NOFILE is 524288). A sticky routing header of 192 bytes gives a 64 + 192 = 256 byte
object; one socket holds one, so 32 sockets per freed page.
