# What the app, the shell user and root may do on this device

Measured on the lab on 2026-12-03 with one program that tried each thing and printed its
error: 273 paths of `/dev` opened, sockets of every family, the calls that exploits lean on,
and the files of `/proc` and `/sys` that an exploit reads. The app and what each user opens
in `/dev` were probed here; the calls of the shell user and the way into its domain on the
lab of the 6.12 branch, which runs the same image of Android under another name. The app is
`untrusted_app_34` with the Internet permission and no other, uid 10xxx, under the filter of
seccomp; the shell user is uid 2000 in `u:r:shell:s0`; root is adbd after `adb root`.

## The app

- **The filter kills.** `io_uring_setup`, `add_key`, `keyctl`, `msgget` and `klogctl` end the
  process with SIGSYS, and the status of the run is 159. The kernel has io_uring and the keys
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
  `setrlimit` up to the hard limits, `/proc/<child>/mem` of a child of the exploit, epoll,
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
- **Read:** `/proc/self/maps`, `/proc/sys/kernel/random/boot_id`, `perf_event_paranoid`. Not
  read: `kallsyms`, `slabinfo`, `buddyinfo`, `iomem`, `modules`, `config.gz`, `cmdline`,
  `/sys/fs/selinux/enforce` and `policy`, most of `sysctl`, `/system/xbin/su`, and
  `/data/local/tmp`.

## The shell user

No filter: what is not a permission is the shell user's to call. `io_uring_setup` answers
EPERM, `add_key` EACCES, `msgget` ENOSYS. The domain `shell` reads what the domain of an app
cannot: `/sys/fs/selinux/enforce`, `slabinfo`, `modules` with every address zero, `config.gz`,
`cmdline`, `tracing_on`; it writes `trace_marker` and can turn tracing on. It cannot read
`kallsyms`, `buddyinfo`, `iomem` or the policy, and a read of `trace_pipe_raw` blocks while
tracing is off. In `/dev` it has what the app lacks: `/dev/uhid`, `/dev/uinput`, the event
devices, the files of the cpuset and blkio cgroups, `/dev/block/by-name`, `/dev/bus/usb`. It
has no more ashmem, tun, fuse, userfaultfd or udmabuf than the app.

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

## Root

Root is adbd after `adb root`, in the domain `su` with every capability; it is what the
orchestrator collects with, and an exploit has no use for it here. `kptr_restrict` is 2, so
`kallsyms` prints zeros even to root; `dmesg_restrict` 0, `perf_event_paranoid` -1,
`unprivileged_bpf_disabled` 0, `modules_disabled` 0, `panic_on_oops` 1, `io_uring_disabled` 0,
`unprivileged_userfaultfd` 0 (under `/proc/sys/vm/`). Of the 273 paths, 159 open for root:
the serial ports `hvc` above `hvc20` answer ENODEV and the sockets under `/dev/socket` ENXIO
to an `open`.
