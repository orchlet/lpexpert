# The tracepoints of the allocator: kmem_cache_alloc is 314 and kmalloc is 315, the fields of their records, and a record of kmem_cache_alloc as the ring gives it

What the kernel of android17-6.18-2026-09_r2 fixes for the tracepoints of the allocator, read as
root: their numbers (314 and 315), the fields of their records from their format files, the
numbers `perf_event_open` takes (1243, from 5 to 1394; 1343 on one boot), and the bytes of a
record of `kmem_cache_alloc` as the ring gives it, with the name of the cache of a cred. What each
number costs to open is a fact of the machine ("What tracing costs as root on the emulator").

- tracefs is read by the shell user: `/sys/kernel/tracing/events/kmem/kmem_cache_alloc/id`
  is **314**, `events/kmem/kmalloc/id` is **315** on this boot.
- The record of `kmem_cache_alloc`, from its format file: `call_site` at 8, `ptr` at 16,
  `__data_loc char[] name` at 24 (the lower 16 bits are the offset of the name in the record,
  the upper 16 its length with the final zero), `bytes_req` at 32, `bytes_alloc` at 40,
  `gfp_flags` at 48, `node` at 56, `accounted` at 60. The record of `kmalloc` has `bytes_req`
  at 24, `bytes_alloc` at 32, `gfp_flags` at 40, `node` at 48 (60 bytes).

- As root, `perf_event_open` takes **1243 numbers of tracepoints, from 5 to 1394**. 41 of
  them reported something made in one thread by a `prctl`, a `fork` and a `setsockopt`.

## As root (development only): the record of kmem_cache_alloc as the ring gives it

The first record of number 314 for one `prctl(PR_SET_SECUREBITS)`, 76 bytes:
`3a 01 00 01 97 13 00 00 | 4c a4 c7 95 ea ff ff ff | c0 53 f8 6b 80 ff ff ff | 3d 00 05 00 |
00 00 00 00 | b8 00 00 00 00 00 00 00 | c0 00 00 00 00 00 00 00 | c0 0c 00 00 00 00 00 ff |
ff ff ff ff | 01 | 63 72 65 64 00 00 ...`

- After the eight bytes of the trace entry: `call_site`, `ptr`, then at 24 the `__data_loc`
  of the name: 0x0005003d. **The lower 16 bits are the offset, 61**, right after the flag;
  **the upper 16 are the length with the final zero, 5**.
- **The cache of a cred is named `cred`** (the record ends in `63 72 65 64 00`). `cred_jar`
  is the name of the variable, not of the cache.
- `bytes_req` 184, `bytes_alloc` 192, `node` -1. The address is the cred the thread keeps:
  that call is the first allocation of the cache in the thread.
- The record of `kmalloc` (315) is 60 bytes: `call_site` at 8, `ptr` at 16, `bytes_req` at
  24, `bytes_alloc` at 32, `gfp_flags` at 40, `node` at 48, four zero bytes.
- A sample in the ring is: header of 8 bytes, pid (4), tid (4), the size of the record (4),
  the record.
- On one boot: 1343 numbers taken, from 5 to 1394; `raw_syscalls/sys_enter` (24) and
  `sys_exit` (25) exist; the tracepoints of the allocator are 314 to 320.
