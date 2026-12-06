# What an app meets on android16-6.12-2025-09_r39

Shown by the twelfth run of 2026-12-05, the first one as the app: uid 10116,
`u:r:untrusted_app:s0:c116,c256,c512,c768`, `Seccomp: 2`.

## The app runs in the background groups

`/proc/self/cgroup`: `3:cpuset:/background`, `2:cpu:/background`,
`1:blkio:/background`, `0::/apps/uid_10116/pid_5195`. `Cpus_allowed_list 0-7`.
`Max nice priority 40`: `setpriority(PRIO_PROCESS, 0, -20)` is granted.

As root (the `su` domain) the cgroups are at the root of `cpuset` and `cpu`.
A thread of the app is served late where tasks of other groups are runnable:
in two rounds a thread woken by a byte in a pipe ran 5 and 32 ms after its
wake, against 1.4 to 5.7 ms for the threads of a development run.

## What the filter lets through, and what SELinux refuses

The filter of the app lets through: `timer_create` on the thread CPU clock and
`timer_settime`, `membarrier(MEMBARRIER_CMD_GLOBAL)`, `capget`, `capset`,
`perf_event_open`, `mmap`, `sched_setaffinity`, `setpriority`.

`perf_event_paranoid` is -1 and the app may read it. Under an enforcing policy
SELinux refuses `perf_event_open` to the app with `EACCES`, a software dummy
event as well as a tracepoint event; the kernel's log says `avc: denied { open }
... tclass=perf_event permissive=0`. Once the device is permissive the same
calls succeed: a tracepoint event of the app's own thread recorded its samples.

Not readable by the app: `/proc/vmstat`, `/sys/fs/selinux/enforce`. Readable:
`/dev/zero` (read and write), `/proc/self/status`, `/proc/self/cgroup`,
`/proc/sys/kernel/perf_event_paranoid`. A child of the app may exec
`/system/bin/toybox`.

Under an enforcing policy `ioctl` on a pipe is refused to the app: the kernel's log says
`avc: denied { ioctl } ... path="pipe:[61023]" ... tclass=fifo_file ... permissive=0` (run 19).

`setfsuid(-1)`, which only asks, is not let through: a process of the exploit that made it had
-1 for the call (run 26), as a refused call answers.

## Costs as the app, in the background groups

- A fork of a process with 16384 mappings: 1.8 s.
- 31200 `socket(AF_INET6, SOCK_DGRAM)` by eight threads, one a cpu: 14.0 s
  (450 us each; root's threads made the same in 2.7 s on that boot).
- 4096 `setsockopt(IPV6_RTHDR)` by eight threads: 1.9 s.
- The exit of a victim that held 16384 mappings, once its helper let go: 8 ms
  to 220 ms.

## The files of the harness

`/data/local/tmp/lpx/escaped-token` is owned by the app's own uid and labeled
`u:object_r:trace_data_file:s0`: under an enforcing policy `untrusted_app` is
refused it (`avc: denied { open } ... permissive=0`); permissive, it is read
(`permissive=1 ... success=yes`). For a development run as the shell user the
files are `/data/local/tmp/lpx/root-token` and `/data/local/tmp/lpx/escaped-token`.

The exploit is loaded as `lib/arm64/libexploit.so` under the directory of
`io.lpexpert.runner` in `/data/app`, and that process may exec it: the runner
starts the exploit with it.

**The root token lies behind a directory only the app may search.** Shown by run 26, as the app:
`/data/user/0/io.lpexpert.runner` is mode 700 and owned by the app (10116); `files` under it is
mode 777; `/data/user/0` and `/data/user` are 751 of root, `/data` 771 of system (1000). A
process of fsuid 0 that has no capability is not the owner of the first and cannot search it,
root or not: `open()` of the token answers EACCES. Once the device was permissive the app's own
`chmod()` on that directory was allowed, and the read went through.

## What one warning of the kernel starts

The first `WARNING` of a run comes with `dmesgd` (started right after it) and
lasts a few seconds; the pages of the device are churned for tens of seconds
after it, as under r40.

## The second run as an app: perf and the spray there

Shown by run 17 of 2026-12-05, the second one as the app: the first part under the
enforcing policy, the rest once the device had been made permissive.

- **`Max locked memory` is 65536 bytes for an app.** It does not limit the rings of perf on
  this device. Read in `kernel/events/core.c`: `perf_mmap()` charges the pages of a ring to
  an allowance of perf's own for each user (`sysctl_perf_event_mlock`, 516 KiB, for every
  cpu) and asks `RLIMIT_MEMLOCK` only where `perf_event_paranoid` is not -1. Here it is -1,
  and the app mapped eight rings of eight pages.
- **tracefs does not open for the app, permissive or not**:
  `/sys/kernel/tracing/events/kmem/kmalloc/id` answers no number. The number of a tracepoint
  can be checked without it: an event of that number on the calling thread, and one object
  made there.
- **perf works for an app once permissive, on threads of its own.** A thread opens an event on
  itself (`pid` 0) and names what it allocates; the main thread opens events on other threads
  of the same process (`pid` the thread's tid). An event on a thread of *another* process was
  not tried: `perf_event_open()` asks `ptrace_may_access()` for it.
- **The spray of an app is slow.** In the background groups a thread makes one
  `setsockopt(IPV6_RTHDR)` every 2 to 4 ms, where the threads of root take 30 us: 3976
  options by eight threads in 2.1 s, 2333 in 1.0 s. A fork of a process with 16384 mappings
  took 126 to 433 ms on this boot, 16000 sockets 3.9 s, 4096 options 0.7 s.
- `/proc/vmstat` is not read by the app under an enforcing policy and is read once the device
  is permissive.
- After the warning `dmesgd` started in 116 ms and ran 1.4 s.

## The fifth run as an app: what the background groups do to the timing

Shown by run 25 of 2026-12-05.

- A grace period asked for by the app (`membarrier(MEMBARRIER_CMD_GLOBAL)`) took 8 to 42 ms
  before the go of a round and 12 to 128 ms after the kill, once 467 ms and once 859 ms, in
  the twenty rounds of run 25; in runs 26 to 29, 9 to 61 ms before and 10 to 75 ms after, and
  in four rounds 261 to 340 ms after. It is as short for the app as for root, in a busy minute
  too.
  (This document said before that one takes "up to 3.9 s": that figure was the cost of an
  option of a refill, 3859 us, printed and read as the duration of the grace period.)
- A `setsockopt(IPV6_RTHDR)` made by a thread just after its work costs 8 to 30 us; woken for
  sixty-four of them, the eight threads took 6 to 981 ms, and in seven rounds of twenty the
  thread of a victim had let go of its lock before the app's threads were done.
- A thread of the app that is signalled may run long after: in one round of fourteen a thread
  killed while it waited for a lock ran only once the lock was let go, had the lock, and went
  on.
- With 24576 mappings: `mprotect()` held the lock of the mm for 100 ms to 1.0 s, a fork of the
  process 94 to 683 ms, the making of 18400 sockets 5.1 s, of 4096 options 2.4 s.

## Runs 26 to 29, as the app: the same snapshot, four times

Shown by runs 26 to 29 of 2026-12-05, the app in the background groups.

- **The first half minute after the snapshot is busy, and not alike from one run to the
  next.** A `setsockopt(IPV6_RTHDR)` made by a thread just after its work cost 35 to 800 us in
  a quiet round and 1.6 to 8.6 ms in the busy ones: a thread is served late each time it asks.
  Sixty-four such options by eight threads took 6 to 1394 ms.
- `mprotect()` over 24576 mappings held the lock of the mm for 0.1 to 2.6 s in run 29, 3.9 s
  in run 28: in such a minute it can outlast any wait an app plans on it.
- Costs on the boot of run 29, by eight threads, one a cpu: 24576 mappings of a page of
  `/dev/zero` in 2.9 s, 18400 sockets in 3.8 s, 4096 `setsockopt(IPV6_RTHDR)` in 5.9 s
  (2.4 s in run 25); a fork of a process with 24576 mappings 243 to 556 ms.
- From the go of a round to the moment its victim was settled, its exit over with and the
  reap still to come: 0.3 to 3.1 s in run 25, 0.6 to 6.2 s in runs 28 and 29.
- Once the device is permissive the app reads `/proc/vmstat`: a round that waited for quiet
  counted 2840 pages freed a second and waited 1.06 s.
- Permissive still logs its denials, `avc: denied { open }` for `trace_data_file` and
  `{ open }`, `{ kernel }`, `{ tracepoint }`, `{ read }`, `{ write }` for `perf_event`, each
  with `permissive=1`, and the audit allows five a second: the kernel's log says
  `audit: audit_lost=22 audit_rate_limit=5 audit_backlog_limit=64`, `rate limit exceeded`.
- After the kernel's warning `dmesgd` started within 150 ms and ran 2.1 s (run 29: the
  warning at 400.37 s, the service from 400.52 s to 402.67 s).
- In four rounds of six of run 29 a thread that waited for the lock of its mm went on with
  its exec: in three the helper had let go (135 to 809 ms) before anything else was done;
  in one a thread signalled in its wait (at 1216 ms, the lock held to 2617 ms) ran only after
  the lock was let go.

## Run 30, as the app: a quiet boot

Shown by run 30 of 2026-12-05, from the same snapshot: the minute after it is not always busy.

- The template's 24576 mappings took 4.4 s (2.9 s in run 29), 18400 sockets 3.0 s (3.8 s),
  4096 options 0.74 s (5.9 s).
- In the first two rounds of the run, 9 s and 25 s after its start, the lead of sixty-four
  options by eight threads took 9 and 23 ms (1394 and 616 ms in run 29); an option of the
  refill cost 237 and 697 us; the grace period before the go took 26 and 18 ms, the one after
  the kill 15 and 16 ms; the lock of the mm was held for 0.36 and 0.41 s.
- After the kernel's warning (378.24 s) `dmesgd` started within 120 ms and ran 2.06 s.

## Runs 26 to 30, as the app: both tokens, five times from the snapshot

Shown by runs 26 to 30 of 2026-12-05, each from the snapshot; the last with the source as it
stands.

- Both tokens were printed in five consecutive runs: nine, two, five, six and two rounds, in
  63, 25, 45, 61 and 28 s. In each the first stale round under the enforcing policy was
  reaped blind and the write landed (the node's address came back in an option of the spray,
  then the token was read), and in each the first stale round after the switch that had
  something to unlink wrote at the cred.
- With the lead of the spray taken before the kill and the grace period asked for on the cpu
  of the lazy queue, the stale slot was an option of the spray in every stale round since:
  24 as the app in runs 25 to 30 and 2 as root in run 24. No device was lost after run 19.
- In two of those rounds (one in run 25, one in run 26) the thread was signalled inside the
  window of the lock, ran only after the helper had let go, and its exec went through: the
  slot was ours, the reap changed nothing, and the next round followed. A victim killed after
  the lock was let go is reaped as `signal 9`, not with the new program's `exit 42`: the new
  program was killed on its return to user mode, before it ran.
- The reap of a killed victim, its `wait4()` in the template, took 2 ms to 2.4 s: the exit of
  the victim waits in `exit_mm()` for the helper's unmapping to end. In run 30 the two
  victims were settled 2.6 s and 1.5 s after their go.
- The address the read-back gives after a blind round is the warning's `x21` in the kernel's
  log: run 30, `x21 ffffff809919e778` and `leaks 1: 0xffffff809919e778`. After the switch
  the node perf named on the victim's thread is the same the spray saw in its slot and the
  read-back gave back: run 30, the second round, `0xffffff8099bd5678` three times.
- A run as the app ends with the device permissive: the switch is not put back, and each
  stale round leaves the bug's `WARN_ON_ONCE` in the log (one a boot).
