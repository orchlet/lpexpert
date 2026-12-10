# The filter of seccomp of an app on this image: what ends the process and what is let through

What the filter of seccomp that a process of an app carries on this image does with a call: the
calls that end the process with `SIGSYS`, and those the filter lets through, which are then for
the policy and the kernel to answer. The filter is the image's, put on every process of an app,
and it is not lifted by identifiers or capabilities (see "uid 0 is not root on Android: cred,
SELinux and seccomp"; the gates stand in the order of "Four gates stand between an app and a
kernel path"). Measured as the app, on the kernels of the four releases of the branch
`android16-6.12-2025-09` measured in this image (r35, r38, r39 and r40), with programs that made
each call and printed how they ended; `fork`, `mmap` and `kill` were let through on the kernel
of android16-6.12-2025-09_r32 as well. What the policy then allows or refuses is in "What an
app may call on this image while the policy enforces, and what is refused to it".

## What ends the process

`io_uring_setup`, `add_key`, `keyctl`, `msgget` and `klogctl` end the process with SIGSYS, and
its exit status is 159. `io_uring_disabled` is 0 and the kernel has io_uring and the keys built
in: the filter alone closes them.

## What is let through

The filter lets the app through, without a `SIGSYS`: `timer_create` on the thread CPU clock,
`timer_settime`, `timer_gettime`, `timer_delete`, `membarrier(MEMBARRIER_CMD_GLOBAL)`, `clone()`
for threads and for a process (`fork()`), `futex()` private with `FUTEX_LOCK_PI`,
`FUTEX_UNLOCK_PI`, `FUTEX_WAIT_REQUEUE_PI` and `FUTEX_CMP_REQUEUE_PI`, `pselect6()` over 320
descriptors without a timeout, `sched_setaffinity()` (answered 0), `setpriority`, `tgkill()`,
`kill`, `waitid`, `wait4`, `mmap`, `mprotect`, `socket(AF_INET6, SOCK_DGRAM)`, `setsockopt` and
`getsockopt` of `IPV6_RTHDR` and `perf_event_open`.

On the kernel of android16-6.12-2025-09_r32, as the app, a static executable made `fork`, `mmap`
and `kill` as well, and none of them ended the process; what it could do is in "What an app may
call on this image while the policy enforces, and what is refused to it".

The program made these calls in the four boots and none ended it (exit status 0 each time), on
the kernel of android16-6.12-2025-09_r35: `sched_setattr()`, `clock_nanosleep()` (110 s in one
call, and `usleep()`), `pipe()`, `fcntl(F_DUPFD)`, `dup2()` and `getrlimit()`.

`capget` and `capset` are within the filter of seccomp of the app: a child of the app that made
them ended with 0, and threads of the app that made them were not killed. `perf_event_open` is
let through as well, and it is the policy that refuses it while it enforces (see "What an app
may call on this image while the policy enforces, and what is refused to it").

## A call answered with -1

`setfsuid(-1)`, which only asks, is not let through: a process of the app that made it had -1
for the call, as a refused call answers. Which of the filter and the policy gives that answer
was not told apart.
