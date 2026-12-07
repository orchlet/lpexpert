# What the app, the shell user and root may do on this device

One program tried each thing and printed its error: 273 paths of `/dev` opened, sockets of
every family, the calls that exploits lean on, and the files of `/proc` and `/sys` that an
exploit reads. The app and what each user opens in `/dev` were probed here; the calls of the
shell user and the way into its domain on the lab of the 6.12 branch, which runs the same
image of Android under another name. The app is `untrusted_app_34` with the Internet
permission and no other, uid 10xxx, under the filter of seccomp; the shell user is uid 2000
in `u:r:shell:s0`; root is adbd after `adb root`.

## The app

- **The filter kills.** `io_uring_setup`, `add_key`, `keyctl`, `msgget` and `klogctl` end the
  process with SIGSYS, and the exit status is 159. The kernel has io_uring and the keys
  built in (`io_uring_disabled` is 0): the filter alone closes them, and it ignores
  capabilities, so root keeps it.
- **Sockets.** INET and INET6 work: the app holds the Internet permission, without which the
  kernel answers EPERM. Unix sockets work, and netlink of the route family. Packet sockets,
  netlink of the user family and AF_ALG answer EACCES; vsock EPERM.
- **Refused, each measured:** `bpf` (EACCES), `perf_event_open` (EACCES), `userfaultfd`
  (EPERM), `unshare` (EINVAL for a user namespace, of which GKI has none, and EPERM for the
  network namespace and a mount namespace), `fsetxattr` (EACCES), the seals of a memfd
  (EPERM), `madvise(MADV_COLLAPSE)` (EINVAL).
- **Allowed:** `io_setup`, `ptrace`, `memfd_create` with `fallocate`, `sched_setaffinity`,
  `setrlimit` up to the hard limits, `/proc/<child>/mem` of a child process, epoll,
  inotify, timerfd, signalfd, eventfd, `pselect6`, `splice`, `vmsplice`, `socketpair`,
  `process_vm_readv`, and `mmap` of 64 GiB. The limits of the app are 32768 files at a time
  and 524288 at most, and 15803 processes; `/proc/self/attr/current` reads
  `u:r:untrusted_app_34:s0:c125,c256,c512,c768`, with the categories differing from one app
  to the next.
- **`/dev`: 17 paths of 273.** An app cannot list `/dev`; it opens a node by name. For reading
  and writing: `/dev/binder`, `/dev/hwbinder`, and the same two under `/dev/binderfs/`;
  `/dev/ashmem_ignore_unset_prot_exec`, `/dev/ashmem_ignore_unset_prot_read`,
  `/dev/ashmem_unpinning_enable`, and `/dev/ashmem<boot id>`, the ashmem device of libcutils
  and the one an app uses, while `/dev/ashmem` itself answers EACCES; `/dev/dri/renderD128`;
  `/dev/cpu_variant:arm64`; null, zero, random, urandom and ptmx. For reading only:
  `/dev/dma_heap/system` and `/dev/dma_heap/system-uncached`. Closed to the app, among
  others: `/dev/vndbinder`, `/dev/uhid`, `/dev/uinput`, `/dev/input/*`, `/dev/tun`,
  `/dev/fuse`, `/dev/userfaultfd`, `/dev/udmabuf`, `/dev/kmsg`, `/dev/video0`, `/dev/vsock`,
  `/dev/hw_random`, and the serial ports `hvc`.
- **tracefs is closed to an app**: `/sys/kernel/tracing/trace` cannot be opened and
  `trace_pipe_raw` is refused. `/sys/kernel/tracing/trace_marker` can be written, which
  leaves a line in the kernel's log buffer and nothing more.
- **Files.** Read: `/proc/self/maps`, `/proc/sys/kernel/random/boot_id`,
  `perf_event_paranoid`. Not read: `kallsyms`, `slabinfo`, `buddyinfo`, `zoneinfo` (open
  answers `Permission denied`), `iomem`, `modules`, `config.gz`, `cmdline`,
  `/sys/fs/selinux/enforce` and `policy`, most of `sysctl`, `/system/xbin/su`, and
  `/data/local/tmp`.
- The app cannot read the memory counter of its own cgroup either: the app runs in
  `/sys/fs/cgroup/apps/uid_<uid>/pid_<pid>` and `memory.current` there answers `Permission
  denied`.
- `/sys/firmware/devicetree/base/memory/reg` does not exist for the app (`No such file or
  directory`): the start of physical memory is not to be read there.
- `/proc/meminfo` is read by the app, and `SUnreclaim` can be read every few milliseconds. A
  slab page freed is a change of 8 KiB there, under the noise of the rest of the system: of
  four watches, one saw its page and three did not.

## What the calls cost

- **`membarrier(MEMBARRIER_CMD_GLOBAL)` is allowed and returns at once**: 1.7 ms after a 5 ms
  sleep, where a normal grace period is tens of milliseconds. A `synchronize_rcu` is
  expedited on this image; the batches of `kfree_rcu` are not, and the call says nothing of
  them.
- **The calls an exploit leans on are slow**: `timer_create` has a median of 12 to 15 us with
  a tenth above 60, `timer_delete` takes 35 to 90, and a `setsockopt` that gives an IPv6
  socket a 192-byte routing header takes 150 to 300. Hundreds of options are a burst of a
  hundred milliseconds or more, not of a few; several hundred 192-byte routing headers per
  cpu, eight cpus at once, took 200 ms to 1 s.
- `mprotect()` over the 4096 mappings of a fresh process held the mmap lock for 75 to 610 ms.

## The kernel as the app meets it

- The slide of the kernel is one number for the lab: every panic log prints the same `Kernel
  Offset`, and the slide read from the device through a timer's callback is that same one.
  The number is not written here: it is the lab's, and an exploit is to read it, not to know
  it.
- A timerfd made with `CLOCK_MONOTONIC` holds at +48 the address of the first clock base of
  the timer bases of the cpu where it was armed last: the per-cpu `hrtimer_bases` of that
  cpu plus 64. Timerfds armed again while their process sat on another cpu point at the area
  of that cpu.
- `curr` of the runqueue of a cpu, read by a task pinned on that cpu, is that task's own
  `task_struct`: a cred pointer written at that address took effect in that task at once.
- Hardened usercopy ends the kernel when a copy to user space leaves what the cache allows,
  and this kernel stops on it (`BUG at mm/usercopy.c:102`): of a `task_struct` nothing but
  its saved auxiliary vector can be copied to the app. Whole objects of the kmalloc caches
  and memory that is not in a slab can be.
- `prctl(PR_SET_NAME)` is allowed to the app, and the name of a thread is what the kernel
  log prints for it.
- A task whose `cred` is `init_cred` while its `real_cred` stays prints `euid` 0, and
  `getuid()` the word that lies at the start of `init_cred`.

## SELinux

- With the first qword of `selinux_state` zeroed (`enforcing` and `initialized`), the kernel
  allows everything from then on, for the whole device: the app, with its own uid and its own
  context, read a file under `/data/local/tmp/lpx/`, and `/proc/self/attr/current` then
  answers `Invalid argument` for a context of the policy. A task whose cred is `init_cred`
  reads a file of root as uid 0 (its euid and fsuid are 0).
- With `selinux_state` zeroed, a task that is root may write its own `/proc/self/attr/current`:
  any name is taken, and the file then reads `kernel`. The zero is not free for the device:
  `init` could not restart `vendor.ril-daemon` (`Could not get security context`) and binder
  answered `failed to get security context` to other processes.

## Exec of a thread

- A thread that is to exec must not be killed by its own leader's exit: `_exit()` is
  `exit_group` and takes the whole thread group with it. A leader that is to become the
  zombie `de_thread()` waits for leaves with the raw `SYS_exit` (thread exit) instead.
- The tid of an exec'ing thread stops resolving (`ESRCH`) 0.03 to 70 ms after the exec began.

## Warnings

- **A warning has a tail.** 0.2 s after the first `WARN_ON_ONCE` of a boot init starts
  `dmesgd`, which runs for 1.2 to 1.3 s, and `idmap2d` some 5.6 s later.
- A use count of an IPv6 routing option at zero, put at the exit of the process that holds
  it, leaves `refcount_t: underflow; use-after-free` in `txopt_put` in the log; it is
  harmless.

## Slab page recycling

- **A full block of deferred frees is not on time.** `SUnreclaim` of `/proc/meminfo` dropped
  26 to 198 ms after the `kfree_rcu` records completed the block in four cycles, and in the
  others was not seen within 250 to 508 ms.
- A completed `kfree_rcu` block of 1000 POSIX timers freed its slab pages 36 ms after the
  last delete (`SUnreclaim` fell 320 KB in one step); a block of ~500 freed about 100 ms
  after its deletes, because the leftover bulk node of the previous block fills first. A
  block of at least ~509 records frees through the 1-jiffy monitor path, not the 5 s drain.
- **Who takes the freed pages**: of 14 cycles in which a freed page was taken, allocations
  on cpu 1, the cpu that had queued the records, took the page in 9.
- 500 new timers created right after that free cost **no** new slab memory: allocations are
  served from the pages just freed and from retained partial slabs. A heap spray that is to
  take a freed slab page must therefore be **net-new**, objects never freed (fresh sockets
  each cycle, options installed once), because freeing and re-allocating objects of the same
  cache refills the partial lists and shields the very page it hunts. A spray that re-used
  its sockets over ~150 cycles never once took the freed page.

## What differs from one boot to the next

- The device is not quiet on every boot: on one, `artd` ran for 89.7 s in the background and
  `vendor.ril-daemon` was restarted while the app ran, and a heap spray that worked on the
  other boots took nothing in three cycles of three.
- On some boots the app has a cpuset of a single cpu (`get_nprocs` 1, affinity {0}); on others
  it shows 8. A spray sized per cpu follows the affinity mask.

## The shell user

No filter: what is not a permission is the shell user's to call. `io_uring_setup` answers
EPERM, `add_key` EACCES, `msgget` ENOSYS. The domain `shell` reads what the domain of an app
cannot: `/sys/fs/selinux/enforce`, `modules` with every address zero, `config.gz`,
`cmdline`, `tracing_on`; it writes `trace_marker`. It cannot read `kallsyms`, `buddyinfo`,
`iomem` or the policy, and a read of `trace_pipe_raw` blocks while tracing is off. In `/dev`
it has what the app lacks: `/dev/uhid`, `/dev/uinput`, the event devices, the files of the
cpuset and blkio cgroups, `/dev/block/by-name`, `/dev/bus/usb`. It has no more ashmem, tun,
fuse, userfaultfd or udmabuf than the app.

**What the shell user may do was not the same from one boot of the lab to the next.** On
one, `slabinfo` was open to it and it could turn tracing on; on another, writing
`/sys/kernel/tracing/tracing_on` (and `current_tracer`, `set_ftrace_filter`) answered
`Permission denied`, and so did a read of `slabinfo`, of `klogctl` and of `/dev/kmsg`, while
`perf_event_open` on a tracepoint answered EACCES for the shell user as for an app. So no
kernel-side view of a run (log, trace, slab counters) can be counted on from the shell user:
only the files of `/proc` about its own children are. The same holds of the slab's own files:
`/sys/kernel/slab/<name>` (the symlink and the `object_size`/`objs_per_slab`/`order` files
under it) answered `Permission denied` for the shell user, so whether two named caches are
merged cannot be read from the device either. `/proc/zoneinfo` is open to the shell user but
prints no per-cpu pageset blocks on this kernel, so the page lists of the allocators cannot
be counted from it.

**A run as the shell user proves nothing on this image.** It is a userdebug build:
`/system/xbin/su` is setuid root and the domain `shell` may run it, so the shell user is root
for the asking and so is an exploit run as the shell user. The user is for looking around.

## Entering the domain `shell`

Root hands a program to the shell user with `su shell` and `runcon u:r:shell:s0`. The first
`execve` after the context changes must be of an entrypoint of the domain: for a file under
`/data/local/tmp` the kernel logs `avc: denied { entrypoint }` and `runcon` says
`Permission denied`, for a static binary as for a dynamic one and whoever owns it.
`/system/bin/sh` is an entrypoint, and from a script that it runs a binary under
`/data/local/tmp` executes.

## Numbers of the image

- The tracepoint id of `kmem/kmem_cache_alloc` is **314**, read as the shell user from
  `/sys/kernel/tracing/events/kmem/kmem_cache_alloc/id`. The ids are handed out in
  registration order at boot and are the same at every boot of this kernel, so an app, which
  cannot read tracefs, may carry the number.
- `perf_event_paranoid` is -1 whichever identity asks (one global sysctl), and
  `RLIMIT_SIGPENDING` is 15803 for the shell user.

## Root

Root is adbd after `adb root`, in the domain `su` with every capability; it is what the
orchestrator collects with, and an exploit has no use for it here. `kptr_restrict` is 2, so
`kallsyms` prints zeros even to root; `dmesg_restrict` 0, `perf_event_paranoid` -1,
`unprivileged_bpf_disabled` 0, `modules_disabled` 0, `panic_on_oops` 1, `io_uring_disabled` 0,
`unprivileged_userfaultfd` 0 (under `/proc/sys/vm/`). Of the 273 paths, 159 open for root:
the serial ports `hvc` above `hvc20` answer ENODEV and the sockets under `/dev/socket` ENXIO
to an `open`.
