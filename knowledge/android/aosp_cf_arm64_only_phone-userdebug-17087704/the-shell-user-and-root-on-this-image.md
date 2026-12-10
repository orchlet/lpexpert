# The shell user and root on this image

What the shell user and root may read, write and call on this image, a userdebug build, and how each
is had. The shell user is uid 2000 in `u:r:shell:s0`, with no filter of seccomp; root is adbd after
`adb root`, in the domain `su` with every capability. It was measured as the shell user and as root,
on the kernel of android17-6.18-2026-09_r13 and on that of android17-6.18-2026-09_r2. What each user
opens in `/dev` and what root reads were probed on this image; the calls of the shell user and the
way into its domain were read on another build of the same Cuttlefish userdebug image, under a
kernel of an earlier branch, and not again on this image.

## The shell user

No filter: what is not a permission is the shell user's to call. `io_uring_setup` answers EPERM,
`add_key` EACCES. The domain `shell` reads what the domain of an app cannot:
`/sys/fs/selinux/enforce`, `modules` with every address zero, `config.gz`, `cmdline`, `tracing_on`;
it writes `trace_marker`. It cannot read `kallsyms`, `buddyinfo`, `iomem` or the policy, and a read
of `trace_pipe_raw` blocks while tracing is off. In `/dev` it has what the app lacks: `/dev/uhid`,
`/dev/uinput`, the event devices, the files of the cpuset and blkio cgroups, `/dev/block/by-name`,
`/dev/bus/usb`. It has no more ashmem, tun, fuse, userfaultfd or udmabuf than the app.

The shell user passes `open` (a dummy event opened) and is refused `kernel` for a tracepoint event
without the flag: `avc: denied { kernel } ... tclass=perf_event permissive=0`.

`RLIMIT_SIGPENDING` is 15803 for the shell user.

## What the shell user may do is not the same from one boot to the next

**What the shell user may do was not the same from one boot to the next.** On one, `slabinfo` was
open to it and it could turn tracing on; on another, writing `/sys/kernel/tracing/tracing_on` (and
`current_tracer`, `set_ftrace_filter`) answered `Permission denied`, and so did a read of
`slabinfo`, of `klogctl` and of `/dev/kmsg`, while `perf_event_open` on a tracepoint answered EACCES
for the shell user as for an app. So no kernel-side view of a run (log, trace, slab counters) can be
counted on from the shell user: only the files of `/proc` about its own children are. The same holds
of the slab's own files: `/sys/kernel/slab/<name>` (the symlink and the
`object_size`/`objs_per_slab`/`order` files under it) answered `Permission denied` for the shell
user, so whether two named caches are merged cannot be read from this image either. `/proc/zoneinfo`
is open to the shell user; that it prints no per-cpu pageset blocks is of the kernel (see
"`/proc/zoneinfo` prints no per-cpu pageset blocks"), so the page lists of the allocators cannot be
counted from it.

## Becoming root

**A run as the shell user proves nothing on this image.** It is a userdebug build: `/system/xbin/su`
is setuid root and the domain `shell` may run it, so the shell user is root for the asking, and a
privilege escalation tried as the shell user proves nothing either. The user is for looking around.

On the kernel of android17-6.18-2026-09_r2, the shell user executes a program as root with
`/system/xbin/su 0 <program> <arg>`.

- `/system/xbin/su` is mode 4750, root:shell. An app is in neither class that may execute it: with
  the policy permissive or not, `su` is no way to root for the app.

## Entering the domain `shell`

From root, a program is handed to the shell user with `su shell` and `runcon u:r:shell:s0`. The
first `execve` after the context changes must be of an entrypoint of the domain: for a file under
`/data/local/tmp` the kernel logs `avc: denied { entrypoint }` and `runcon` says `Permission
denied`, for a static binary as for a dynamic one and whoever owns it. `/system/bin/sh` is an
entrypoint, and from a script that it runs a binary under `/data/local/tmp` executes.

## What the shell user may not

- A file of root the harness plants under `/data/local/tmp` of mode 644 and type `trace_data_file`
  (32 bytes) is readable by owner only in the policy.

- The shell user may not `stat` the directory of an app or a file of root in it: Permission denied.

## Root

- Of the 273 paths, 159 open for root: the serial ports `hvc` above `hvc20` answer ENODEV and the
  sockets under `/dev/socket` ENXIO to an `open`.

- **SELinux can be turned off by a write.** A process in a domain allowed to write
  `/sys/fs/selinux/enforce` may set it to 0. The app is not, and root's domain is: with a write into
  the kernel the value can be changed where it lives, and with control of a root process the file
  can be written.

- With the policy unloaded, a task that is root may write any name to `/proc/self/attr/current`, and
  the file then reads `kernel`: see "A process of the app once the policy is permissive, and once
  the policy is unloaded".

- The values root reads at boot are in "What the image ships and sets at boot".
