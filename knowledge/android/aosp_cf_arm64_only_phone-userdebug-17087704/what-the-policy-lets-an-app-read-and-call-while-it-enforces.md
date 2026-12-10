# What the policy lets an app read and call while it enforces, and what it refuses

What the policy of this image lets a process of an app read and call while it enforces, and what it
refuses, with the files and the devices the image has for it. One program tried each thing and
printed its error: 273 paths of `/dev` opened, sockets of every family, the calls that a privilege
escalation leans on, and the files of `/proc` and `/sys` that it reads. It was measured as the app,
on the kernel of android17-6.18-2026-09_r13 and on that of android17-6.18-2026-09_r2. The EACCES in
what
follows are the policy's refusals; the EPERM and the EINVAL are the kernel's own answers, in "What
the kernel answers by itself to a call of a process of the app" of the kernel layer.

## Sockets

- **Sockets.** INET and INET6 work: the app holds the Internet permission, without which the kernel
  answers EPERM. Unix sockets work, and netlink of the route family. Packet sockets, netlink of the
  user family and AF_ALG answer EACCES; vsock EPERM.

The EPERM in it are the kernel's own answers ("What the kernel answers by itself to a call of a
process of the app").

Four `setsockopt` calls are in the filter of seccomp of the app and are not refused by the policy
while the policy enforces: `setsockopt(fd, IPPROTO_UDP, UDP_ENCAP, 2)` on a socket of IPv4,
`SO_ATTACH_FILTER` with a classic filter of one instruction on a unix socket in datagram mode, and
`SO_TIMESTAMP` on a socket of IPv4. Each has the kernel patch a page of its text and drop that page
from the tables of every cpu before and after (see "Four socket options have the kernel patch a page
of its text and drop it from the tables of every cpu").

## The calls it may make

- **Allowed:** `io_setup`, `ptrace`, `memfd_create` with `fallocate`, `sched_setaffinity`,
  `setrlimit` up to the hard limits, `/proc/<child>/mem` of a child process, epoll, inotify,
  timerfd, signalfd, eventfd, `pselect6`, `splice`, `vmsplice`, `socketpair`, `process_vm_readv`,
  and `mmap` of 64 GiB.

`membarrier(MEMBARRIER_CMD_GLOBAL)` is allowed. A `synchronize_rcu` is expedited on this image.

Read as the app, each by a forked child that ended with 0 when the call answered 0, on the kernel of
android17-6.18-2026-09_r2:

- `setpriority(PRIO_PROCESS, ...)` is allowed.

- `chmod()` of the app's own directories is allowed while the policy enforces, and it changes the
  mode: the directory of the app went from 700 to 711 and its `files` from 777 to 711.

- `tgkill()` is allowed (the probe sent no signal: number 0).

The calls on pipes that pass for the app: `poll` (ppoll) and `fcntl`.

## What the policy refuses

- **Refused by the policy, each measured:** `bpf` (EACCES), `perf_event_open` (EACCES), `fsetxattr`
  (EACCES).

- The rest of the same probe, `userfaultfd`, `unshare`, the seals of a memfd and
  `madvise(MADV_COLLAPSE)`, answers EPERM and EINVAL: the kernel's own answers, in "What the kernel
  answers by itself to a call of a process of the app".

The value of `perf_event_paranoid` alone would let the app have kernel samples and raw tracepoints
(see "At perf_event_paranoid -1 the kernel lets a process without CAP_PERFMON have kernel samples
and raw tracepoints"). What stands between the app and it is SELinux, in two checks of the class
`perf_event`: `open`, asked of every event, and `kernel`, asked of an event that does not have
`exclude_kernel` (the second half of `perf_allow_kernel`). `perf_event_open` of a software event
with `exclude_kernel` answered `EACCES` to the app while SELinux enforced, and the process went on:
the filter of seccomp of the app lets the call through. The shell user passes `open` (a dummy event
opened) and is refused `kernel` for a tracepoint event without the flag: `avc: denied { kernel } ...
tclass=perf_event permissive=0`. With the flag on no tracepoint of the kernel reaches the ring
(`perf_tp_event_match` answers 0 for a record taken in kernel mode: kernel/events/core.c), the
kernel's own rule. So a tracepoint event cannot avoid the check of `kernel`: for the shell user that
is the end while the policy enforces, and root is the user for a development run.

**An `ioctl` on a pipe is refused.** `syscall(29, 0, 0)` is `ioctl(0, FIONREAD, NULL)` on stdin, a
pipe, and SELinux refuses it in enforcing: `avc: denied { ioctl } for comm="..." path="pipe:[...]"
... ioctlcmd=0x0 ... tclass=fifo_file permissive=0`, `exit=-13`. The call returns at once, so a loop
meant to sleep spins, and each turn adds two audit records (`audit: rate limit exceeded` follows).

- `FS_IOC_GET_ENCRYPTION_POLICY` on the directory of the app answers errno 13 while the policy
  enforces.

- `/proc/sys/kernel/hung_task_check_interval_secs` and `/proc/sys/kernel/hung_task_timeout_secs`
  answer `Permission denied` to the app while the policy enforces.

- `/sys/kernel/warn_count` and `/proc/sys/kernel/tainted` answer **EACCES** (errno 13) to the app,
  as the app, while the policy enforces. So a warning of the kernel, a `WARN_ON_ONCE` for one,
  cannot be seen by the app through these files.

## The exec of a memfd

A process of the app calls execveat(fd, "", argv, envp, AT_EMPTY_PATH) on a memfd it made with
memfd_create("h", MFD_EXEC) and filled with a small aarch64 executable: while SELinux enforces, the
call ends with errno 13 (EACCES). memfd_create and the write had worked. So while the policy
enforces an executable image smaller than the program's own binary cannot be had that way; execveat
itself is inside the filter of seccomp (the call returned).

`open("/proc/self/fd/N", O_RDONLY)` answers **EACCES** for the app (the probe stopped at that call,
errno 13).

`memfd_create` with `MFD_EXEC` and without a flag both work, and the image is filled with `write` or
through a shared mapping (one of the two is enough).

## The files of /proc and /sys

- **Files.** Read: `/proc/self/maps`, `/proc/sys/kernel/random/boot_id`, `perf_event_paranoid`. Not
  read: `kallsyms`, `slabinfo`, `buddyinfo`, `zoneinfo` (open answers `Permission denied`), `iomem`,
  `modules`, `config.gz`, `cmdline`, `/sys/fs/selinux/enforce` and `policy`, most of `sysctl`,
  `/system/xbin/su`, and `/data/local/tmp`; so the per-cpu page counts cannot be read by the app.

- `/sys/firmware/devicetree/base/memory/reg` does not exist for the app (`No such file or
  directory`): the start of physical memory is not to be read there.

- **tracefs is closed to an app**: `/sys/kernel/tracing/trace` cannot be opened and `trace_pipe_raw`
  is refused. `/sys/kernel/tracing/trace_marker` can be written, which leaves a line in the kernel's
  log buffer and nothing more.

A read of the app's own context costs nothing in the log: `open("/proc/self/attr/current")` and
`pread()` on it succeed. The read was repeated 156 times, and the kernel log held no audit record
from it. An `open` that the policy refuses instead costs two audit records (about 970 bytes) per
open.

- `open("/sys/fs/selinux/enforce", O_RDONLY)` from `untrusted_app` answers `EACCES` (13) while the
  policy enforces. It is the policy and not the mode bits or a missing mount: the kernel's log has,
  for each try, `avc: denied { read } for comm="..." name="enforce" dev="selinuxfs" ...
  permissive=0`.

- Read as the app, over half a minute in which a program tried about seventy times: every try
  answered 13.

- The file tells whether the policy enforces: the open succeeds only from the moment the policy does
  not enforce. Each failed try is logged by the kernel, and after a few hundred the log says `audit:
  rate limit exceeded`.

- An `open` that the policy refuses leaves four audit records in the kernel log each time (another
  measurement found two, above), and the kernel prints `audit: rate limit exceeded` about once a
  second while such opens repeat.

`/proc/sys/kernel/perf_event_paranoid` is readable by the app and
`/proc/sys/kernel/unprivileged_bpf_disabled` is not: under `/proc/sys/kernel` the files are not all
one way or the other for an app.

## The devices it may open

- **`/dev`: 17 paths of 273.** An app cannot list `/dev`; it opens a node by name. For reading and
  writing: `/dev/binder`, `/dev/hwbinder`, and the same two under `/dev/binderfs/`;
  `/dev/ashmem_ignore_unset_prot_exec`, `/dev/ashmem_ignore_unset_prot_read`,
  `/dev/ashmem_unpinning_enable`, and `/dev/ashmem<boot id>`, the ashmem device of libcutils and the
  one an app uses, while `/dev/ashmem` itself answers EACCES; `/dev/dri/renderD128`;
  `/dev/cpu_variant:arm64`; null, zero, random, urandom and ptmx. For reading only:
  `/dev/dma_heap/system` and `/dev/dma_heap/system-uncached`. Closed to the app, among others:
  `/dev/vndbinder`, `/dev/uhid`, `/dev/uinput`, `/dev/input/*`, `/dev/tun`, `/dev/fuse`,
  `/dev/userfaultfd`, `/dev/udmabuf`, `/dev/kmsg`, `/dev/video0`, `/dev/vsock`, `/dev/hw_random`,
  and the serial ports `hvc`.

## Built in and refused to the app

Built in on these kernels and refused to the app: io_uring, the keys, userfaultfd, bpf, packet
sockets, xfrm, netfilter of iptables, `TUN`, `UHID`, `FUSE_FS`, `MEMFD_CREATE`, `SECRETMEM`. The
options behind them are the kernel's ("What the kernel builds in, what each option makes it do, and
what it does not build"). io_uring and the keys are closed by the filter of seccomp ("The filter of
seccomp of the app: what lets the process go on and what ends it"), bpf and packet sockets by the
policy, and `TUN`, `UHID` and `FUSE_FS` by their device nodes, which are closed above.
