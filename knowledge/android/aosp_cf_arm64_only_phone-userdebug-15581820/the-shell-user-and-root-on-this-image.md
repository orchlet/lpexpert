# The shell user and root on this image: their domains, what they read and write, and how the one becomes the other

The shell user and root on this image: what the domain `shell` may read, write and call, how a
program run as the shell user goes on as root through `/system/xbin/su`, what root is and reads,
what it may write, and how a program is made to run in the domain `shell`. The two are for
looking around, since the shell user is root for the asking on this image. Measured as the shell
user and as root, on the kernels of the four releases of the branch `android16-6.12-2025-09`
measured in this image (r35, r38, r39 and r40): root was adbd after `adb root`, or a program of
the shell user that had executed `/system/xbin/su`. On the kernel of
android16-6.12-2025-09_r32, what is said of it was measured as the shell user, and as root
through `/system/xbin/su 0` (`u:r:su:s0`), on it alone. What an app may do is in "What an app
may read and open on this image while the policy enforces, and what is refused to it with errno
13" and "What an app may call on this image while the policy enforces, and what is refused to
it".

## The shell user

The shell user is uid 2000 in `u:r:shell:s0`. No filter: what is not a permission is the shell
user's to call. `io_uring_setup` answers EPERM, `add_key` EACCES. The domain `shell` reads what
the domain of an app cannot: `/sys/fs/selinux/enforce`, `slabinfo`, `modules` with every address
zero, `config.gz`, `cmdline`, `tracing_on`; it writes `trace_marker` and can turn tracing on. It
cannot read `kallsyms`, `buddyinfo`, `iomem` or the policy, and a read of `trace_pipe_raw`
blocks while tracing is off. In `/dev` it has what the app lacks: `/dev/uhid`, `/dev/uinput`,
the event devices, the files of the cpuset and blkio cgroups, `/dev/block/by-name`,
`/dev/bus/usb`. It has no more ashmem, tun, fuse, userfaultfd or udmabuf than the app.

A process of the shell user has its cgroups at the root of `cpuset` and `cpu`, scheduler 0, nice
0. It may call `membarrier(MEMBARRIER_CMD_GLOBAL, 0, 0)`.

On the kernel of android16-6.12-2025-09_r32, as the shell user (`u:r:shell:s0`) while the
policy enforced: `open("/system/bin/init")` and `open("/init")`: `errno 13`; to `ioctl`
(0x5401, FIONREAD) on a UNIX socket whose other end is a process of `u:r:su:s0` the kernel's
log says `{ ioctl } ... path="socket:[...]" ... scontext=u:r:shell:s0 tcontext=u:r:su:s0
tclass=unix_stream_socket`; and `/data/local/tmp` is of the type `system_data_file`: the shell
user may not open a file there while the policy enforces. When the policy does not enforce
(`permissive=1`), the shell user opened a file of `/data/local/tmp`
(`u:object_r:system_data_file:s0`), and the refusal is still logged, with `permissive=1`:
`{ open } ... scontext=u:r:shell:s0`. The file the harness plants under `/data/local/tmp/lpx`
is of another type, `trace_data_file` (see "A process of the app once the policy is
permissive: the context of the shell domain, what is read and opened, and what the log
shows").

## Becoming root from the shell user

**A run as the shell user proves nothing on this image.** It is a userdebug build:
`/system/xbin/su` is setuid root and the domain `shell` may run it, so the shell user is root
for the asking and so is a program run as the shell user. The user is for looking around.

`/system/xbin/su` is there (mode 4750, uid 0 and gid 2000), setuid root and the domain `shell`
may run it. A program of the shell user that executes `/system/xbin/su 0 <its own path>` goes on
as root in `u:r:su:s0` (the kernel's log names the domain), without a seccomp filter
(`Seccomp: 0`). No call of it was ended by a filter of seccomp: it opened events of perf and
wrote tracefs. It wrote `/sys/fs/selinux/enforce` and `/proc/sys/kernel/kptr_restrict` (the
kernel's log: `type=1404 audit(...): enforcing=1 old_enforcing=0 ... res=1`).

## Root

Root is adbd after `adb root`, in the domain `su` with every capability. A program of the shell
user that has executed `/system/xbin/su` goes on as root in `u:r:su:s0`,
`CapEff 000001ffffffffff`, cgroups at the root (`cpuset:/`, `cpu:/`, `blkio:/`),
`RLIMIT_NOFILE 32768/32768`, `RLIMIT_SIGPENDING 15543/15543`. A process of root has no `cpu.max`
under `/sys/fs/cgroup/system/uid_0/pid_<pid>/` (`open errno 2`). `setpriority(-20)` is granted
to root.

Root there reads `/proc/iomem`, `/proc/slabinfo`, `/proc/buddyinfo`, `/proc/cmdline`, and
`perf_event_paranoid`, which is -1. Root reads `events/kmem/*/id`. Of the 266 paths, 149 open
for root: the serial ports `hvc` above `hvc20` answer ENODEV and the sockets under `/dev/socket`
ENXIO to an `open`. On the kernel of android16-6.12-2025-09_r32, the shell user with `su` read
`/system/lib64/bootstrap/` and what is under it ("The libraries of the system on this image:
which an app may read, and how the C library is built").

A tracepoint event of perf records for root. The system's own tool records on the same
tracepoint: `simpleperf record -e kmem:kmem_cache_alloc -- /system/bin/toybox --version` took
1426 samples, all in `__traceiter_kmem_cache_alloc`.

## Entering the domain `shell`

Root hands a program to the shell user with `su shell` and `runcon u:r:shell:s0`. The first
`execve` after the context changes must be of an entrypoint of the domain: for a file under
`/data/local/tmp` the kernel logs `avc: denied { entrypoint }` and `runcon` says
`Permission denied`, for a static binary as for a dynamic one and whoever owns it.
`/system/bin/sh` is an entrypoint, and from a script that it runs a binary under
`/data/local/tmp` executes.

## What root may write: the enforcing switch of SELinux

A process in a domain allowed to write `/sys/fs/selinux/enforce` may set it to 0. The app is
not, and root's domain is: with control of a root process the file can be written. On the
kernel of android16-6.12-2025-09_r32, `type=1404 audit: enforcing=0 old_enforcing=1` is logged
for the write that turns enforcing off, with the uid, the comm and the context of the writer
(`uid=0 ... comm="exploit" subj=u:r:su:s0` in that boot).
