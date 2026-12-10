# What the background groups cost a thread of the app on the emulator

What it costs a thread of the app, on the emulator, to be in the groups the image puts it in,
`cpu:/background` and `cpuset:/background` ("What an app is on this image: its uid, its label,
its capability sets, its cgroups and its limits", "What an app is on this image" under the image
`aosp_cf_arm64_only_phone-userdebug-17087704`), and what root loses when it is put into them:
how late a thread is served, and what a call and a batch of calls cost as the app against as
root. Measured on the kernels of android16-6.12-2025-09_r38 and android16-6.12-2025-09_r39 in
the image `aosp_cf_arm64_only_phone-userdebug-15581820`, and on the kernel of
android17-6.18-2026-09_r13 in the image `aosp_cf_arm64_only_phone-userdebug-17087704`, as the
app and as root.

## On the kernel of android16-6.12-2025-09_r38: what the groups do to a thread of the app

- **A thread of the app that is always runnable does not keep its cpu.** Eight threads, one
  a cpu, each making 128 objects of 256 bytes as fast as the call allowed, were all done
  after 37 to 256 ms, where the same took 12 to 29 ms as root. Eight threads that wait for
  the end of one grace period see it 61 to 105 ms after it was asked. The threads are in
  `cpu:/background`.
- **Sockets.** A `socket(AF_INET6, SOCK_DGRAM)` cost a thread of the app 690 to 5472 us
  when it made 128 alone in its first seconds (1067 us as root, 137 ms for the
  128); 19456 made by eight threads in passes of 128 when asked took 9 s as root and 10 to
  15 s as the app, and the slowest thread of a pass 143 ms as root and 565 to 1145 ms as
  the app.
- A thread of the app makes 768 objects of 256 bytes in 15 to 289 ms while the eight
  threads of its process are busy at once; as root the eight threads made 768 each in 41
  to 120 ms, and a thread alone made one in about 60 us (32 in 1.6 to 2 ms).

## On the kernel of android16-6.12-2025-09_r39: how late a thread is served

A thread of the app is served late where tasks of other groups are runnable: a thread woken
by a byte in a pipe ran 5 and 32 ms after its wake, against 1.4 to 5.7 ms in a development run
as root.

Root can put its own process into these two groups and be served as an app is: `0` written to
`/dev/cpuctl/background/cgroup.procs` and to `/dev/cpuset/background/cgroup.procs` moves it
(`2:cpu:/background` and `3:cpuset:/background` afterwards; there is no
`/sys/fs/cgroup/background`). Threads made afterwards are born in it. Measured there, as root,
with the kthreads of the system left in the root groups:

- a thread woken by a futex ran up to 0.9 s after its wake while the system was busy;
- **a thread at nice 0 does not run on a cpu where a thread of its own process spins at
  nice -20**: the spinner must sleep first (200 ms in one case). A thread that may not be
  held back is not to spin on a cpu that has to serve another;
- two threads at nice -20 of the same process on one cpu have half of it each;
- a `gettid` that costs 7 to 18 us on an idle cpu cost 488 to 800 us (the mean of 400) on
  a cpu busy with a task of another group, and the thread there was served 300 to 900 ms
  after it was woken.

What a thread killed in the wait of an exec costs in these groups is in "How long one mprotect
over many one-page mappings holds the lock of the mm on the emulator, and what a thread parked
on it costs".

## On the kernel of android16-6.12-2025-09_r39: the costs as the app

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
- Eight threads, one a cpu, each making a routing-header option and then the next at
  once: 0.25 to 3.7 ms an option by thread in one boot (a slab of 32: 8 to 118 ms), 0.15
  to 0.5 ms in another; in six cycles one or two of the eight threads were served 100 to
  600 ms after the word they waited for.

As root, measured on the same kernel: a fork of a process with 16384 mappings took 218 to
1791 ms, and the exit of a process that held 16384 mappings while another thread ran a
`mprotect()` over them 0.05 to 4 s.

## On the kernel of android17-6.18-2026-09_r13: the costs as the app, in a run

16384 one-page mappings (half of `/dev/zero`, half of nothing) by one process took 1.9 to
2.0 s, and 0.7 s as root; 32768 UDP6 sockets on eight threads, 4096 each, 1.7 s as the app and
0.85 s as root; 276 POSIX timers made by one thread 46 to 84 ms, deleted in 20 to 64 ms; 1280
routing headers of 192 bytes, 160 on each of eight threads, 13 to 85 ms.
