# What an app may call on this image while the policy enforces, and what is refused to it

The calls a process of an app may make on this image while the policy enforces and those the
policy refuses; what the kernel answers by its own check to a call is the kernel's and is only
pointed to. The refusals of the policy are answers of `EACCES` at the call, and the kernel's log
names the permission refused. Measured as the app, on the kernels of the four releases of the
branch `android16-6.12-2025-09` measured in this image (r35, r38, r39 and r40), with one program
that tried each thing and printed its error (266 paths of `/dev` opened, sockets of every
family) and with the programs whose calls are named. What is said of the kernel of
android16-6.12-2025-09_r32 was measured on it alone, by a static executable, started as the
app, that printed what it could do. What the filter of seccomp ends or lets through, which
comes before the policy, is in "The filter of seccomp of an app on this image: what ends the
process and what is let through".

## Sockets

- **Sockets.** INET and INET6 work: the app holds the Internet permission. Unix sockets work,
  and netlink of the route family. Packet sockets, netlink of the user family and AF_ALG answer
  EACCES.

On the kernel of android16-6.12-2025-09_r32 the app was `io.lpexpert.runner`, which has no
permission but the Internet.

## What the policy refuses

- **Refused, each measured:** `bpf` (EACCES), `perf_event_open` (EACCES), `fsetxattr` (EACCES).

On the kernel of android16-6.12-2025-09_r32, to change the mode of a memory file of its own
(`fchmod` on a `memfd`) is refused to the app while the policy enforces: the kernel's log says
`avc: denied { setattr } ... name="memfd:lpx-h" dev="tmpfs" ...
tcontext=u:object_r:appdomain_tmpfs:s0:c116,c256,c512,c768 tclass=file`. So a memory file of an
app is of the type `appdomain_tmpfs`, with the categories of the app, and the app may not
change what a `setattr` changes on it ("The mount of /data and the memory files of an app on
this image").

`unshare` answers EINVAL for a user namespace, of which GKI has none, and EPERM for the network
namespace and a mount namespace. The EINVAL is the kernel's own answer. The EPERM may be the
kernel's own check or the policy refusing a capability, which SELinux answers with EPERM: the
two were not told apart. The `EPERM` of `userfaultfd` and of the seals of a memfd and the
`EINVAL` of `madvise(MADV_COLLAPSE)` are the kernel's own answers too (see "What the kernel
answers by itself to a call of a process of the app: EPERM and EINVAL, which are not the EACCES
of the policy", under the kernel of android16-6.12-2025-09_r40).

Under an enforcing policy `ioctl` on a pipe is refused to the app: the kernel's log says
`avc: denied { ioctl } ... path="pipe:[61023]" ... tclass=fifo_file ... permissive=0`.

## Built in and refused to the app

Among what the kernel builds in, xfrm and the netfilter of iptables are refused to the app, and
so are `TUN`, `UHID` and `FUSE_FS`: their nodes `/dev/tun`, `/dev/uhid` and `/dev/fuse` are
closed to the app (see "What an app may read and open on this image while the policy enforces,
and what is refused to it with errno 13"). io_uring and the keys are closed by the filter alone
(see "The filter of seccomp of an app on this image: what ends the process and what is let
through"), bpf and packet sockets answer EACCES and `userfaultfd` EPERM.

## What it may call

- **Allowed:** `io_setup`, `ptrace`, `memfd_create` with `fallocate`, `sched_setaffinity`,
  `setrlimit` up to the hard limits, `/proc/<child>/mem` of a child process, epoll, inotify,
  timerfd, signalfd, eventfd, `pselect6`, `splice`, `vmsplice`, `socketpair`,
  `process_vm_readv`, and `mmap` of 64 GiB.

On the kernel of android16-6.12-2025-09_r32, as the app: `fork`, as often as it liked; `splice`
from a file and from a `memfd` into a pipe and from the pipe into a socket it had connected to
itself on 127.0.0.1; `memfd_create`, `mmap`, `pipe2`, `clock_gettime`, `nanosleep`, `open`,
`read`, `write`, `fstat`, `unlink`; to receive signal 37, sent by another process with `kill`,
in a handler set with `sigaction` (`SA_SIGINFO`): `si_pid` and `si_uid` in it said who had sent
it; and `ioctl` on `/dev/binder`, which it may open and `mmap`. A system call outside the
filter of seccomp ends the process, and none of those did.

As the app, `setsockopt(SOL_SOCKET, SO_ATTACH_FILTER)` on a socket of UDP of its own was
allowed. An answer of `ENOTSOCK` ("Socket operation on non-socket") was seen as well, from a
call on descriptor 0, the standard input: an error of the program that called, not a refusal by
the image. `setsockopt(IPPROTO_UDP, UDP_ENCAP, 2)` on a socket of UDP is allowed.

**The app's own `chmod()` on `/data/user/0/io.lpexpert.runner`, its own directory, and on
`files` under it is allowed while the policy enforces.** In every boot as the app a `chmod()` of
0711 on `/data/user/0/io.lpexpert.runner` and on `files` answered 0 to both, made before
anything else while a tracepoint event was still refused, and the directory read
`mode 711 uid 10116` afterwards.
