# How this kernel is built and where it lies in memory

Kernel `6.12.38-android16-5-gefff946a1b66-ab16966449-4k`, built with clang 19.0.1 on
2026-11-18, in the Android 16 image `BP4A.251205.006` of Cuttlefish (`cutf_cvm`, a
userdebug build, SELinux enforcing, verified boot state orange with vbmeta unlocked). The
offsets and the sizes are in the work directory, with the configuration and the symbol table;
what follows is what those do not say, read from the configuration and measured on the device
on 2026-12-03.

## What is built in, and what it means for an exploit

- **Preemption and time.** `PREEMPT`, `HZ_250`, `NO_HZ_IDLE`: a task can be preempted and
  rescheduled anywhere in the kernel, and the tick comes every 4 ms.
- **Addressing.** `RANDOMIZE_BASE`: the image is slid at boot, and the slide of this lab is
  one number for as long as the lab exists. `ARM64_PTR_AUTH_KERNEL`, `UNMAP_KERNEL_AT_EL0`.
- **Control flow.** `CFI_CLANG`, `SHADOW_CALL_STACK`, `STACKPROTECTOR_STRONG` per task,
  `VMAP_STACK`: a forged function pointer has to be a function of the right type, the return
  addresses are not on the stack, and a stack overflow ends in a guard page. `RANDSTRUCT` is
  off and there is no link-time optimization: the layouts of the types listing are the
  layouts in memory.
- **Memory.** `SLAB_FREELIST_RANDOM`, `SLAB_FREELIST_HARDENED`, `INIT_ON_ALLOC_DEFAULT_ON`,
  `INIT_STACK_ALL_ZERO`, `SHUFFLE_PAGE_ALLOCATOR`, `SLAB_BUCKETS`. `INIT_ON_FREE` is off: a
  freed object keeps its bytes until it is allocated again. No cache is merged with another,
  since `SLAB_MERGE_DEFAULT` is off: an object is reclaimed from its own cache or from the
  sizes of kmalloc, and `RANDOM_KMALLOC_CACHES` is off, so there is one kmalloc cache per
  size. `HARDENED_USERCOPY` and `FORTIFY_SOURCE` are on.
- **Undefined behaviour traps.** `UBSAN` is on with `UBSAN_TRAP`, for bounds and local
  bounds: an out-of-bounds index the compiler can see ends in a trap, which is an oops.
  `LIST_HARDENED` and `BUG_ON_DATA_CORRUPTION`: a list or a hlist unlinked twice panics.
- **KASAN is built in and does nothing here.** `KASAN` with `KASAN_HW_TAGS` checks memory
  with MTE, and the CPU of the emulator has no `mte`: `kasan_init_hw_tags()` returns at once
  and no byte is tagged or checked. An out-of-bounds access corrupts its neighbour with no
  report, and the sizes of objects are those of a kernel without KASAN, which is also what a
  phone without MTE runs. On a phone with MTE the same access is a report at once: an
  exploit that leans on an out-of-bounds access works here and may be caught there.
- **KFENCE** samples one page every 500 ms among 63 objects: a freed object of its own may be
  caught long after, with a report of the allocation and not of the exploit.
- **No helper from the kernel.** `STATIC_USERMODEHELPER` with an empty path: nothing is ever
  run by the kernel on behalf of the filesystem, and `/proc/sys/kernel/modprobe` is empty.
- **SELinux can be turned off by a write.** `SECURITY_SELINUX_DEVELOP`: a process in a domain
  allowed to write `/sys/fs/selinux/enforce` may set it to 0. The app is not, and root's
  domain is: with a write into the kernel the value can be changed where it lives, and with
  control of a root process the file can be written.
- **Built in and refused to the app**: io_uring (`IO_URING`), the keys, userfaultfd
  (`USERFAULTFD`), bpf (`BPF_SYSCALL`, and `BPF_UNPRIV_DEFAULT_OFF` is off), packet sockets,
  xfrm (`XFRM_USER`, `INET_ESP`), netfilter of iptables (`NF_TABLES` is off), `TUN`, `UHID`,
  `FUSE_FS`, `MEMFD_CREATE`, `SECRETMEM`, `AIO`.
- **Not built**: user namespaces (`USER_NS`), process namespaces (`PID_NS`), System V IPC
  (`SYSVIPC`), `WATCH_QUEUE`, `/proc/kcore` (`PROC_KCORE`), `/dev/mem` (`DEVMEM`), extended
  attributes on tmpfs (`TMPFS_XATTR`), AH and IPComp, RXRPC, nftables, cfg80211.
- **Modules**: 56 are loaded, Cuttlefish's own (`virtio_*`, `v4l2loopback`, `virt_wifi`,
  `vhci_hcd` among them), 50 files under `/vendor/lib/modules`. They make the kernel tainted
  with the flag of a module built outside the tree (4096). `MODULE_SIG` is on and not forced.

## Where things lie

- **RAM**: 4 GiB from physical `0x40000000` to `0x13fffffff`; `memstart_addr` is
  `0x40000000`, `MemTotal` 3914 MB, and no CMA is reserved (`CmaTotal` 0 although `CMA` is
  built in).
- **The image** lies at physical `0x40200000`, 2 MiB above the start of RAM: the slide of the
  image is the same in physical and in virtual memory.
- **The linear map is not randomized.** With the RAM at the bottom of the physical range
  `PAGE_OFFSET` stays `0xffffff8000000000`, so the alias in the linear map of an address of
  the image is `PAGE_OFFSET + 0x200000 + address - _text`. Read once through the emulator
  with the address of `init_task`, it held `swapper/0`.
- **Symbols**: `kptr_restrict` is 2, so `/proc/kallsyms` prints zeros even to root, and the
  app cannot open it at all.

## The slab caches an exploit meets

From `/proc/slabinfo` as root at rest: the size of an object, then the pages of a slab and
the objects in it. A cache exists for each; nothing is merged.

| Cache | Size | Pages | Objects |
| --- | --- | --- | --- |
| `cred` | 192 | 1 | 21 |
| `task_struct` | 5184 | 8 | 6 |
| `mm_struct` | 1280 | 8 | 25 |
| `files_cache` | 704 | 4 | 23 |
| `fs_cache` | 64 | 1 | 64 |
| `signal_cache` | 1152 | 8 | 28 |
| `sighand_cache` | 2112 | 8 | 15 |
| `pid` | 128 | 1 | 32 |
| `nsproxy` | 72 | 1 | 56 |
| `key_jar` | 256 | 2 | 32 |
| `filp` | 256 | 2 | 32 |
| `dentry` | 208 | 2 | 39 |
| `inode_cache` | 712 | 4 | 23 |
| `shmem_inode_cache` | 832 | 8 | 39 |
| `anon_vma` | 128 | 1 | 32 |
| `anon_vma_chain` | 64 | 1 | 64 |
| `seq_file` | 136 | 1 | 30 |
| `eventpoll_epi` | 128 | 1 | 32 |
| `eventpoll_pwq` | 64 | 1 | 64 |
| `file_lock_cache` | 192 | 1 | 21 |
| `fasync_cache` | 48 | 1 | 85 |
| `posix_timers_cache` | 256 | 2 | 32 |
| `skbuff_head_cache` | 256 | 2 | 32 |
| `skbuff_fclone_cache` | 512 | 4 | 32 |
| `skbuff_small_head` | 768 | 4 | 21 |
| `UNIX` | 1152 | 8 | 28 |
| `TCP` | 2496 | 8 | 13 |
| `UDP` | 1216 | 8 | 26 |
| `sock_inode_cache` | 896 | 8 | 36 |

`kmalloc-N` exists for N of 8, 16, 32, 64, 96, 128, 192 (one page a slab: 512, 256, 128, 64,
42, 32 and 21 objects), 256 (2 pages, 32), 512 (4 pages, 32), and 1k, 2k, 4k and 8k (8 pages:
32, 16, 8 and 4). Beside them `kmalloc-cg-N` for what a task is charged for, which is most of
what it makes, and `kmalloc-rcl-N` for what is reclaimable: a `pipe_inode_info` and the array
of its `pipe_buffer` come from `-cg-`, since no cache of their own exists.
