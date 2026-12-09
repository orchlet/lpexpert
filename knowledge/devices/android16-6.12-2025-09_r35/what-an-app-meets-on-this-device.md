# What an app meets on android16-6.12-2025-09_r35

Where an app is on this image (Cuttlefish, eight guest cpus, userdebug), what it may read and
call, and what the device was doing around it. Measured as the app in four boots, as root in
the boots of the shell user.

## Where the app is

uid and gid 10116, `u:r:untrusted_app:s0:c116,c256,c512,c768`. `CapInh`, `CapPrm`, `CapEff`
are zero, **and `CapBnd` is zero as well**: the bounding set is empty. `/proc/self/cgroup`:
`3:cpuset:/background`, `2:cpu:/background`, `1:blkio:/background`, `0::/apps/uid_10116/pid_<pid>`.
`Cpus_allowed_list 0-7`. `RLIMIT_NOFILE` 32768, `RLIMIT_NICE` 40.

## What it reads

Readable: `/proc/self/attr/current`, `/proc/self/cgroup`, `/proc/self/status`,
`/proc/self/comm`, `/proc/self/fd/<n>` with `readlink()`, `/proc/self/task/<tid>/wchan`,
`/proc/sys/kernel/perf_event_paranoid` (-1). Refused with errno 13 while the policy enforces:
`/proc/sys/kernel/kptr_restrict`, `/sys/fs/selinux/enforce`. Read after the policy was made
permissive and not tried before: `/proc/sys/net/ipv4/ip_local_reserved_ports`.

## What the filter let through

The program made these calls in the four boots and none ended it (exit status 0 each time):
`clone()` for threads and for a process (`fork()`), `futex()` private with `FUTEX_LOCK_PI`,
`FUTEX_UNLOCK_PI`, `FUTEX_WAIT_REQUEUE_PI` and `FUTEX_CMP_REQUEUE_PI`, `pselect6()` over 320
descriptors without a timeout, `sched_setaffinity()` (answered 0; the main thread then showed
`Cpus_allowed_list 0-6`), `setpriority()` to -20 (answered 0), `sched_setattr()`,
`clock_nanosleep()` (110 s in one call, and `usleep()`), `tgkill()`, `wait4()`, `pipe()`,
`fcntl(F_DUPFD)`, `dup2()`, `chmod()` of the two directories of the app to 0711, `getrlimit()`.

## The first second of the app

The first second of the app is not alike from one boot to the next: the lines of the
environment came within 50 ms of the start in three boots, 10 to 30 ms apart in the fourth.

## What the kernel's log shows around it

- The first line about the app's program in the last lines of the log is a refused read of
  `enforce`, stamped 457 s of the kernel's clock in each of the four boots. By the clock of the
  app's program that read comes 111 s after the app's start; the read at the app's start,
  answered errno 13 as well, is before the excerpt. So the app starts at about 346 s of the
  kernel's clock. A program of the shell user starts at about 340 s.
- Before it: `avc: denied { search } for comm="df" ... scontext=u:r:dumpstate:s0` at 418 s (a
  bug report is being taken) and `rust_binder: Transaction failed: BR_FAILED_REPLY { source:
  EACCES } my_pid:3951`, eight times, at 427 s.
- After the policy is made permissive: `audit: rate limit exceeded`, `audit_lost` up to 168,
  and `avc: denied { getattr }` and `{ map }` for `path="/dev/__properties__/..."` from
  `priv_app`, `untrusted_app`, `untrusted_app_30`, `system_app` and `platform_app`, with
  `permissive=1`: the services of the framework are at work, 1 to 7 s after the program ended.

## The files of the harness

In a boot as the app: `/data/user/0/io.lpexpert.runner` 0700 of the app, `files` under it
0777 of the app, and in `files` a file of 32 bytes, 0600 of uid 0 and gid 0;
`/data/local/tmp/lpx` 0777 of uid 0 and gid 0, with a file of 32 bytes at 0644 of uid 10116
and gid 0. In a boot as the shell user the same directories, the file under `files` as above,
and under `/data/local/tmp/lpx` two files: one at 0600 and one at 0644, both of uid 0 and gid 0.

## Becoming root from the shell user

`/system/xbin/su` is there (mode 4750, uid 0 and gid 2000). A program of the shell user that
executes `/system/xbin/su 0 <its own path>` goes on as root in `u:r:su:s0` (the kernel's log
names the domain). No call of it was ended by a filter of seccomp: it opened events of perf
and wrote tracefs; `Seccomp:` of its status was not read. It wrote
`/sys/fs/selinux/enforce` and `/proc/sys/kernel/kptr_restrict` (the kernel's log: `type=1404
audit(...): enforcing=1 old_enforcing=0 ... res=1`).
