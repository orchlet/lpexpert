# What an app is on this image

What a process of an app is on this image before it calls anything: its uid and gid, its label, the
directory it is given and what the policy lets it do there, its cgroups, its limits and the signals
it has blocked at its start. It was measured as the app, as the harness starts it: a plain app with
no permission but the Internet, on the kernel of android17-6.18-2026-09_r13 and on that of
android17-6.18-2026-09_r2. Its capability sets were not read.

## Its uid, gid and label

The app is `untrusted_app_34` with the Internet permission and no other, uid 10xxx, under the filter
of seccomp.

On the kernel of android17-6.18-2026-09_r2 the app was uid 10124, with gid 10124 (the table below),
and its label was `u:r:untrusted_app_34:s0:c124,c256,c512,c768`.

On the kernel of android17-6.18-2026-09_r13, `/proc/self/attr/current` reads
`u:r:untrusted_app_34:s0:c125,c256,c512,c768`, with the categories differing from one app to the
next.

## Its directory

What the app met at its start, on the kernel of android17-6.18-2026-09_r2:

| path | mode | uid | gid |
|---|---|---|---|
| the directory of the app under `/data/user/0/` | 700 | 10124 | 10124 |
| its `files` | 777 | the app's | the app's |

- The directory `files` of the app has mode 777 and is owned by the app (uid 10xxx), and `stat` of a
  file of root in it, one the harness plants, works.

- A file of root in that directory, one the harness plants, is labeled
  `u:object_r:app_data_file:s0:c124,c256,c512,c768`, the context of the app itself, and
  `getxattr(security.selinux)` on it works for the app.

The directories above, `/data`, `/data/user` and `/data/user/0`, were passed by a thread with a
`fsuid` of 0 and no capability as well, so on this image each is searchable by others or has root
for owner.

## Its cgroups

The app is in the cgroups `cpuset:/background` and `cpu:/background`.

- The app cannot read the memory counter of its own cgroup: the app runs in
  `/sys/fs/cgroup/apps/uid_<uid>/pid_<pid>` and `memory.current` there answers `Permission denied`.

- On some boots the app has a cpuset of a single cpu (`get_nprocs` 1, affinity {0}); on others it
  shows 8. What is sized per cpu follows the affinity mask.

## Its limits

The limits of the app are 32768 files at a time and 524288 at most, and 15803 processes. The
last is not fixed by the image: the kernel takes `RLIMIT_NPROC` at its start from the memory it
counts (half of `max_threads`, `kernel/fork.c`) and copies it to `RLIMIT_SIGPENDING`.

On the kernel of android17-6.18-2026-09_r2, 28000 sockets were held without problem (`RLIMIT_NOFILE`
is 524288).

## The signals it has blocked at its start

The mask of the process of the app has signals 3, 10, 13 and 32 blocked (read by a program of the
app from `sigprocmask()` at its start). A thread made after that inherits the mask, so a wake sent
as one of those signals is left pending and the thread sleeps on.

With every signal unblocked first (`sigprocmask(SIG_SETMASK, empty)` before any thread is made), a
wake sent as signal 10 reaches its thread. A thread that is to be parked by a signal blocks that
signal itself afterwards, around the parking call only.
