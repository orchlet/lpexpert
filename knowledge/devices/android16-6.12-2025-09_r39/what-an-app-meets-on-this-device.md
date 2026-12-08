# What an app meets on android16-6.12-2025-09_r39

An app has uid 10116, `u:r:untrusted_app:s0:c116,c256,c512,c768`, `Seccomp: 2`.

## The app runs in the background groups

`/proc/self/cgroup`: `3:cpuset:/background`, `2:cpu:/background`,
`1:blkio:/background`, `0::/apps/uid_10116/pid_5195`. `Cpus_allowed_list 0-7`.
`Max nice priority 40`: `setpriority(PRIO_PROCESS, 0, -20)` is granted.

As root (the `su` domain) the cgroups are at the root of `cpuset` and `cpu`.
A thread of the app is served late where tasks of other groups are runnable:
a thread woken by a byte in a pipe ran 5 and 32 ms after its wake, against 1.4 to
5.7 ms in a development run as root.

Root can put its own process into these two groups and be served as an app is: `0`
written to `/dev/cpuctl/background/cgroup.procs` and to `/dev/cpuset/background/cgroup.procs`
moves it (`2:cpu:/background` and `3:cpuset:/background` afterwards; there is no
`/sys/fs/cgroup/background`). Threads made afterwards are born in it. Measured there, as
root, with the kthreads of the system left in the root groups:

- a thread woken by a futex ran up to 0.9 s after its wake while the system was busy;
- **a thread at nice 0 does not run on a cpu where a thread of its own process spins at
  nice -20**: the spinner must sleep first (200 ms in one case). A thread that may not be
  held back is not to spin on a cpu that has to serve another;
- two threads at nice -20 of the same process on one cpu have half of it each;
- a `gettid` that costs 7 to 18 us on an idle cpu cost 488 to 800 us (the mean of 400) on
  a cpu busy with a task of another group, and the thread there was served 300 to 900 ms
  after it was woken;
- the first task of a boot killed in the wait of an exec for the lock of its mm took 108 to
  218 ms to die, and the next ones 2 to 10 ms (in a process of the root groups: 153 and
  170 ms for the first).
- Measured again with a task that had no timer: killed in the wait of an exec for the lock
  of its mm, it died 2 ms after the kill, as the first one of its boot. One that drew the
  kernel's first warning on its way out died 86 to 430 ms after the kill: **the dying task
  prints the warning itself**, and its lines took 36 to 80 ms in the kernel's own
  timestamps. The next ones with a timer died in 1.2 to 17 ms (the document on an exec
  that goes through says what the warning leaves behind and how to tell the first of a boot).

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

Under an enforcing policy `ioctl` on a pipe is refused to the app: the kernel's
log says `avc: denied { ioctl } ... path="pipe:[61023]" ... tclass=fifo_file ...
permissive=0`.

`setfsuid(-1)`, which only asks, is not let through: a process of the app that
made it had -1 for the call, as a refused call answers.

Permissive still logs its denials, `avc: denied { open }` for `trace_data_file`
and `{ open }`, `{ kernel }`, `{ tracepoint }`, `{ read }`, `{ write }` for
`perf_event`, each with `permissive=1`, and the audit allows five a second: the
kernel's log says `audit: audit_lost=22 audit_rate_limit=5 audit_backlog_limit=64`,
`rate limit exceeded`.

Once the device is permissive it stays so to the end of the run; the next run,
from the snapshot, begins enforcing.

## Costs as the app, in the background groups

- A fork of a process with 16384 mappings: 1.8 s on one boot, 126 to 433 ms on
  another; of one with 24576 mappings, 94 to 683 ms.
- 31200 `socket(AF_INET6, SOCK_DGRAM)` by eight threads, one a cpu: 14.0 s
  (450 us each; root's threads made the same in 2.7 s on that boot). 16000
  sockets: 3.9 s; 18400: 3.8 s on one boot, 5.1 s on another, 3.0 s on a third.
- 4096 `setsockopt(IPV6_RTHDR)` by eight threads: 0.7 s, 1.9 s, 2.4 s and 5.9 s
  on different boots.
- **A thread of the app makes an option slowly.** In the background groups a
  thread makes one `setsockopt(IPV6_RTHDR)` every 2 to 4 ms, where the threads
  of root take 30 us: 3976 options by eight threads in 2.1 s, 2333 in 1.0 s. A
  thread served late is served late each time it asks.
- An option made by a thread just after its work costs 8 to 800 us in a quiet
  minute and 1.6 to 8.6 ms in a busy one; woken for sixty-four of them, the eight
  threads took 6 to 1394 ms (9 and 23 ms on a quiet boot).
- The exit of a process that held 16384 mappings, once another thread let go of
  the lock of its mm: 8 to 220 ms.
- With 24576 mappings of a page of `/dev/zero`: `mprotect()` held the lock of
  the mm for 0.1 to 2.6 s, 3.9 s once: in a busy minute it can outlast any wait
  an app plans on it. The making of the mappings took 2.9 s on one boot and
  4.4 s on another.
- **A thread of the app that is signalled while it waits for a lock may run
  long after**: killed in such a wait, it ran only once the lock was let go. A
  thread that waits in exec for the lock of its mm went on with its exec once
  the lock was let go, after 135 to 809 ms; one signalled in its wait, at
  1216 ms into a lock held to 2617 ms, ran only after the lock was let go.
- The wait for a thread killed while another thread held the lock of its mm
  took 2 ms to 2.4 s: its exit waits in `exit_mm()` for the other thread's
  `mprotect()` to end.
- Eight threads, one a cpu, each making a routing-header option and then the next at
  once: 0.25 to 3.7 ms an option by thread in one boot (a slab of 32: 8 to 118 ms), 0.15
  to 0.5 ms in another; in six rounds one or two of the eight threads were served 100 to
  600 ms after the word they waited for.
- A thread sent `SIGKILL` after the lock its exec waited for was let go runs
  the exec to its end: the new program is killed on its return to user mode,
  before it runs, and the wait answers `signal 9`, not the new program's exit.

A boot may keep one cpu busy for long. On one boot seven of the eight cpus were quick
only after 35 s (the costliest of the seven 88 us), and a later wait for all eight ran
out after 15 s with the same seven.

## A grace period

Asked for by the app (`membarrier(MEMBARRIER_CMD_GLOBAL)`): 8 to 61 ms before
work and 10 to 128 ms after a kill, over about fifty cycles; in four of them
261 to 340 ms after, once 467 ms and once 859 ms. It is as short for the app as
for root, in a busy minute too.
Once more 518 ms, in a minute in which a process of the system had crashed
(`crash_dump64` in the kernel's log); 18 to 41 ms in the other cycles of that boot.

## The files of the harness

An exploit is loaded as `lib/arm64/libexploit.so` under the directory of
`io.lpexpert.runner` in `/data/app`, and that process may exec it: the runner
starts the program under test with it.

The file of the harness under `/data/local/tmp/lpx` is owned by the app's own
uid and labeled `u:object_r:trace_data_file:s0`: under an enforcing policy
`untrusted_app` is refused it (`avc: denied { open } ... permissive=0`);
permissive, it is read (`permissive=1 ... success=yes`).

**A file behind a directory only the app may search is not root's.**
`/data/user/0/io.lpexpert.runner` is mode 700 and owned by the app (10116);
`files` under it is mode 777; `/data/user/0` and `/data/user` are 751 of root,
`/data` 771 of system (1000). A process of fsuid 0 that has no capability does
not own the first and cannot search it, root or not: `open()` of the
file under it answers EACCES. **The app's own `chmod()` on that directory is
allowed while the policy enforces.** In every run of an app a `chmod()` of
0711 on `/data/user/0/io.lpexpert.runner` and on `files` answered 0 to both,
made before anything else while a tracepoint event was still refused, and
the directory read `mode 711 uid 10116` afterwards. So the read goes through
as soon as the process that makes it has `fsuid` 0 and the device is
permissive; nothing of it waits for the switch but the read itself.

## What one warning of the kernel starts

The first `WARNING` of a boot comes with `dmesgd`: started 116 to 150 ms after
it, it ran 1.4 to 2.1 s; the pages of the device are churned for tens of
seconds after it, as under r40.

In ten more boots: `init` processed the action 70 to 300 ms after the warning, the
service's process began 150 to 650 ms after it, and it ran 1.0 to 2.7 s. What it began
for follows 2.3 to 9 s after the warning (`vendor.dumpstate-default`).

## The first seconds after the app starts

The first half minute after the snapshot is busy, and not alike from one boot to
the next. Once the device is permissive the app reads `/proc/vmstat`: a thread
that waited for quiet counted 2840 pages freed a second and waited 1.06 s.

## What perf is to an app

- **`Max locked memory` is 65536 bytes for an app.** It does not limit the rings of
  perf on this device. Read in `kernel/events/core.c`: `perf_mmap()` charges the
  pages of a ring to an allowance of perf's own for each user
  (`sysctl_perf_event_mlock`, 516 KiB, for every cpu) and asks `RLIMIT_MEMLOCK`
  only where `perf_event_paranoid` is not -1. Here it is -1, and the app mapped
  eight rings of eight pages.
- **tracefs does not open for the app, permissive or not**:
  `/sys/kernel/tracing/events/kmem/kmalloc/id` answers no number. The number of
  a tracepoint can be checked without it: an event of that number on the calling
  thread, and one object made there.
- **perf works for an app once permissive, on threads of its own.** A thread opens
  an event on itself (`pid` 0) and names what it allocates; the main thread opens
  events on other threads of the same process (`pid` the thread's tid). An event
  on a thread of *another* process was not tried: `perf_event_open()` asks
  `ptrace_may_access()` for it.
