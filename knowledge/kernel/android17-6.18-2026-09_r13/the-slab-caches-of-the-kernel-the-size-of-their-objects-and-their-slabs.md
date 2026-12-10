# The slab caches of the kernel: the size of an object of each, and the pages and the objects of a slab

What the kernel of android17-6.18-2026-09_r13 fixes about its slab caches: which exist, the size of
an object of each, the pages of a slab and the objects in it, and the caches of kmalloc beside them.
No cache is merged with another, so a cache exists for each type.

## The slab caches an exploit meets

From `/proc/slabinfo` as root at rest: the size of an object, then the pages of a slab and
the objects in it. A cache exists for each; nothing is merged.

| Cache | Size | Pages | Objects |
| --- | --- | --- | --- |
| `cred` | 192 | 1 | 21 |
| `task_struct` | 4736 | 8 | 6 |
| `mm_struct` | 1408 | 8 | 23 |
| `files_cache` | 704 | 4 | 23 |
| `fs_cache` | 64 | 1 | 64 |
| `signal_cache` | 1216 | 8 | 26 |
| `sighand_cache` | 2112 | 8 | 15 |
| `pid` | 192 | 1 | 21 |
| `nsproxy` | 72 | 1 | 56 |
| `key_jar` | 256 | 2 | 32 |
| `filp` | 256 | 2 | 32 |
| `dentry` | 208 | 2 | 39 |
| `inode_cache` | 696 | 4 | 23 |
| `shmem_inode_cache` | 816 | 4 | 20 |
| `anon_vma` | 128 | 1 | 32 |
| `anon_vma_chain` | 64 | 1 | 64 |
| `seq_file` | 128 | 1 | 32 |
| `eventpoll_epi` | 128 | 1 | 32 |
| `eventpoll_pwq` | 64 | 1 | 64 |
| `file_lock_cache` | 192 | 1 | 21 |
| `fasync_cache` | 48 | 1 | 85 |
| `posix_timers_cache` | 384 | 2 | 21 |
| `skbuff_head_cache` | 256 | 2 | 32 |
| `skbuff_fclone_cache` | 512 | 4 | 32 |
| `skbuff_small_head` | 768 | 4 | 21 |
| `UNIX` | 1152 | 8 | 28 |
| `TCP` | 2496 | 8 | 13 |
| `UDP` | 1408 | 8 | 23 |
| `sock_inode_cache` | 896 | 8 | 36 |

`kmalloc-N` exists for N of 8, 16, 32, 64, 96, 128, 192 (one page a slab: 512, 256, 128, 64,
42, 32 and 21 objects), 256 (2 pages, 32), 512 (4 pages, 32), and 1k, 2k, 4k and 8k (8 pages:
32, 16, 8 and 4). Beside them `kmalloc-cg-N` for what a task is charged for, which is most of
what it makes, and `kmalloc-rcl-N` for what is reclaimable: a `pipe_inode_info` and the array
of its `pipe_buffer` come from `-cg-`, since no cache of their own exists.
