# What an app is on this image: its uid, its label, its capability sets, its cgroups and its limits

Where a process of an app stands on this image when it starts: its identifiers, its label, its
capability sets, the groups the image puts it in and what they weigh, and its limits. All of it
is what the image gives a process of an app, whatever the kernel under it. Measured as the app,
on the kernels of the four releases of the branch `android16-6.12-2025-09` measured in this
image (r35, r38, r39 and r40), and as root for the files of the groups, which the app cannot
read; its identifiers, its label, its capability sets and its cgroups were read as the app on
the kernel of android16-6.12-2025-09_r32 as well. How many cpus a process of the app may run on
is the machine's, not the image's. What the app may read and call from there is in "What an app
may read and open on this image while the policy enforces, and what is refused to it with errno
13" and "What an app may call on this image while the policy enforces, and what is refused to
it".

## Its identifiers, its label and its capability sets

uid and gid 10116, `u:r:untrusted_app:s0:c116,c256,c512,c768`, with the categories differing
from one app to the next. `CapInh`, `CapPrm`, `CapEff` are zero, **and `CapBnd` is zero as
well**: the bounding set is empty. Its status reads `Seccomp: 2`: the process carries a filter
of seccomp, which is the image's (see "The filter of seccomp of an app on this image: what ends
the process and what is let through").

On the kernel of android16-6.12-2025-09_r32 this was read by a static executable started as the
app `io.lpexpert.runner`: the same uid and gid, the same label, `CapInh`, `CapPrm`, `CapEff`
and `CapBnd` at `0000000000000000`, `Seccomp: 2`, `NoNewPrivs: 0` and `Threads: 1`, and
`Name: libexploit.so`, the name being that of the file it is started as.

## The groups it runs in

`/proc/self/cgroup`: `3:cpuset:/background`, `2:cpu:/background`, `1:blkio:/background`,
`0::/apps/uid_10116/pid_<pid>`. The line was read as well on the kernel of
android16-6.12-2025-09_r32.

**The group of the app is weighed as the root group and limited in no time.**
`/dev/cpuctl/background/cpu.shares` is 1024, `cpu.cfs_quota_us` -1 with `cpu.cfs_period_us`
100000, and `cpu.stat` counts no period and nothing throttled (read as root). The app cannot
read these, nor `/sys/fs/cgroup/apps/uid_10116/pid_<pid>/cpu.max` or `cpu.stat`
(`open errno 13`).

## Its limits

`RLIMIT_NOFILE 32768/32768`, `RLIMIT_SIGPENDING 15543/15543`, `RLIMIT_NPROC 15543/15543`. The
last two are not fixed by the image: the kernel takes `RLIMIT_NPROC` at its start from the memory
it counts (half of `max_threads`, `kernel/fork.c`) and copies it to `RLIMIT_SIGPENDING`.
`RLIMIT_NICE` 40 (`Max nice priority 40`): `setpriority(PRIO_PROCESS, 0, -20)` is granted, and a
thread of the app shows `nice -20`. **`Max locked memory` is 65536 bytes for an app.** What that
limit does to the rings of perf is the kernel's (see "perf_mmap() charges the pages of a ring to
an allowance of perf's own, and asks RLIMIT_MEMLOCK only where perf_event_paranoid is not -1",
under the kernel of android16-6.12-2025-09_r39).
