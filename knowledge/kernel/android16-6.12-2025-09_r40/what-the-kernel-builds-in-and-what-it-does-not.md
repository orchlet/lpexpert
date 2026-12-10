# What the kernel builds in, what each option makes it do, and what it does not build

What the kernel of android16-6.12-2025-09_r40 fixes with its configuration: the options built
in, what each makes the kernel do, and what is not built. The image the kernel was measured in,
the slide of the image on this lab, the CPU of the emulator without `mte`, the domains the
policy lets write `enforce`, what the app is refused among what is built in and the modules the
image loads are what the image and the machine fix ("What the image is and what it sets at
boot: the build, the sysctls, the command line in part, and the modules", "The shell user and
root on this image: their domains, what they read and write, and how the one becomes the
other", "What an app may call on this image while the policy enforces, and what is refused to
it", "Where the kernel image lies in the snapshot, the slide at every boot, and what the
snapshot holds", "KASAN checks nothing on the emulator: its CPU has no `mte`").

Kernel `6.12.38-android16-5-gefff946a1b66-ab16966449-4k`, built with clang 19.0.1 on
2026-11-18, in the Android 16 image `BP4A.251205.006` of Cuttlefish (`cutf_cvm`, a
userdebug build, SELinux enforcing, verified boot state orange with vbmeta unlocked). The
offsets and the sizes are in the work directory, with the configuration and the symbol table;
what follows is what those do not say, read from the configuration and measured on the emulator.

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
  caught long after, with a report of the allocation and not of what became of it.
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
- **Modules**: those built outside the tree make the kernel tainted with the flag of one of
  them (4096). `MODULE_SIG` is on and not forced.
