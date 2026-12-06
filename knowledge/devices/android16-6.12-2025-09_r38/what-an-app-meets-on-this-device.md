# What an app meets on android16-6.12-2025-09_r38

Shown by run 1 of 2026-12-06, the first one as the app: uid 10116, gid 10116,
`u:r:untrusted_app:s0:c116,c256,c512,c768`, `CapEff` 0.

## Where the app is

`/proc/self/cgroup`: `3:cpuset:/background`, `2:cpu:/background`, `1:blkio:/background`,
`0::/apps/uid_10116/pid_5176`. `Cpus_allowed_list 0-7`, eight cpus. Limits:
`RLIMIT_NOFILE 32768/32768`, `RLIMIT_SIGPENDING 15543/15543`, `RLIMIT_NPROC 15543/15543`.
`membarrier(MEMBARRIER_CMD_QUERY)` answers the mask 0x27f.

Readable by the app: `/proc/self/attr/current`, `/proc/self/status`, `/proc/self/cgroup`,
`/proc/sys/kernel/perf_event_paranoid` (which is -1). Refused with errno 13, the kernel's
log saying `avc: denied { read } ... permissive=0`: `/sys/fs/selinux/enforce`,
`/proc/sys/vm/max_map_count`, `/proc/iomem`, `/proc/device-tree`.

The filter lets the app through, each called in that run without a `SIGSYS`:
`timer_create` on the thread CPU clock, `timer_settime`, `timer_gettime`, `timer_delete`,
`membarrier(MEMBARRIER_CMD_GLOBAL)`, `sched_setaffinity`, `setpriority`, `clone` with
`CLONE_VM`, `mmap`, `mprotect`, `tgkill`, `kill`, `waitid`, `wait4`, `futex`,
`socket(AF_INET6, SOCK_DGRAM)`, `setsockopt` and `getsockopt` of `IPV6_RTHDR`.

The exploit is loaded as `lib/arm64/libexploit.so` under the directory of
`io.lpexpert.runner` in `/data/app` (the audit lines name it), and the app may exec that
path: a thread of it that exec'd it got as far as the exchange of tids.

## The files of the harness

`/data` is mode 771 of system (1000), `/data/user/0` 751 of root,
`/data/user/0/io.lpexpert.runner` 700 of the app, `files` under it 777 of the app,
`files/root-token` 600 of root, `/data/local/tmp/lpx` 777 of root,
`/data/local/tmp/lpx/escaped-token` 644, owned by the app's uid and gid 0.

## The first half minute is slow, as in r39

The whole run took 36 s, all of it slow: the lines of the probe came 15 ms apart; a
process made 16384 mappings of a page with `MAP_FIXED` in 3.7 to 6.2 s; one `mprotect()`
over them, by a thread of the app, held the lock of the mm for 295, 531 and 578 ms (seven
calls in the last); 96 `setsockopt(IPV6_RTHDR)` of a thread woken for them took 664, 264
and 1580 ms; a grace period asked by the main thread (`membarrier(MEMBARRIER_CMD_GLOBAL)`)
took 7, 20, 79 and 487 ms. A thread that was signalled in a killable wait was seen to have
slept again (the count of its voluntary changes of context in `/proc/<pid>/status`) at once
in one round, 330 ms after the signal in another and 3.4 s in a third. The kernel's log has
`audit: rate limit exceeded` (five denials a second).

## Run 2, as the app: what was slow, and a service of the system behind it

Shown by run 2 of 2026-12-06, as the app.

- **A service of the system runs for 111 s after the snapshot.** The kernel's log:
  `init: Service 'artd' (pid 5045) exited with status 0 oneshot service took 111.546997 seconds
  in background`. It ended at 450.8 s of the kernel's clock, with the run begun at about
  355.6 s: the whole of run 2 and the whole of run 1 lie inside it.
- In its first 32 s a `gettid` of the app cost 8 to 14 us (223 us in one sample) and an
  option 15 to 143 us, measured in a loop on one cpu; `setpriority(PRIO_PROCESS, 0, -20)` is
  granted, as in r39.
- Costs in that minute, as the app: 16384 `mmap(MAP_FIXED)` of a page by one thread took
  12.7 to 15.8 s (3.7 to 6.2 s in run 1); 384 options by each of eight threads, one a cpu,
  4.7 s, 1.4 s and 70 ms; 192 options by each of them 2.0 s, 230 ms and 36 ms; a grace
  period asked after a kill 30, 12 and 79 ms; 15136 `socket(AF_INET6, SOCK_DGRAM)` made by
  eight threads in 1.9 s.
- One `mprotect()` (from no protection to read and write) over 16384 single-page mappings
  that hold no page, by a thread of the app: 2.1 s, 285 ms and 166 ms.
- An option of 184 bytes set with `IPV6_RTHDR` is read back whole by `getsockopt`: 184
  bytes, its header as it was set.
- `sched_setaffinity()` lands where it asks: `sched_getcpu()` named the pinned cpu for all
  eight threads.

## Run 3, as the app: the service's length changes with the boot, and a cheap call of one thread says nothing about the system

Shown by run 3 of 2026-12-06, as the app.

- **The service behind the slow start took 81 s on this boot.** The kernel's log: `init:
  Service 'artd' (pid 5045) exited with status 0 oneshot service took 81.244003 seconds in
  background`, at 420.86 s of the kernel's clock (111.5 s and 450.8 s in run 2). A run
  starts at about 355.6 s on that clock (the audit lines of run 1), so the service ended
  about 65 s into a run on this boot and 95 s into a run on the boot of run 2.
- **A `gettid` in a loop on one cpu does not say that the system is idle.** At 39 and 40 s
  of the run it cost 4.6 and 5.2 us (4.0 idle) and an option 18 us, while the service still
  ran. In the first 10 s of the run it cost 14 to 31 us.
- Costs as the app: 4096 `mmap(MAP_FIXED)` of a page by one thread 1.05 s, at the start of
  the run; 31744 `socket(AF_INET6, SOCK_DGRAM)` made by eight threads, one a cpu, 38.8 s;
  384 options of 184 bytes by each of the eight threads 898, 631 and 528 ms, at 40 to 57 s
  of the run. In the same time one option in three or two of theirs came more than 200 us
  after the one before it.
- One `mprotect()` (from no protection to read and write) over 4096 single-page mappings
  that hold no page, by a thread of the app, held the lock of the mm for 34 ms.
- Eight threads asleep on a futex, woken for a command and answering it: 30, 139 and 39 ms
  for all eight.
- A grace period asked by the main thread (`membarrier(MEMBARRIER_CMD_GLOBAL)`) after a
  kill: 75, 19 and 8 ms.
- An exec of this static binary by a thread woken for it: the tids were exchanged 2 ms, 7 ms
  and 250 ms after the wake.

## Run 4, the shell user made root: a trace prints a pointer hashed, and other costs

Shown by run 4 of 2026-12-06: the shell user through `/system/xbin/su 0 <the binary>`, as
root in `u:r:su:s0`, `CapEff 000001ffffffffff`, cgroups at the root (`cpuset:/`, `cpu:/`,
`blkio:/`), `RLIMIT_NOFILE 32768/32768`. A run as the shell user began at 342.97 s of the
kernel's clock.

- **A line of tracefs does not give an address.** A line of `kmem_cache_alloc` read from the
  `trace` of an instance: `call_site=do_timer_create+0xac/0x5f0 ptr=0000000037dbf99c
  bytes_req=256 bytes_alloc=256 gfp_flags=GFP_KERNEL|__GFP_ZERO node=-1 accounted=true`: the
  pointer is printed hashed, as the kernel prints `%p` unless its command line says
  otherwise. A filter compares the field as it is, so a filter on an address still selects
  the right events. A `pfn` is printed as it is (`pfn=0x...`). For an address, a record of
  perf is what carries the bytes as they are (as the document of r39 says).
- Costs as root in the first 43 s of the run: a `gettid` 5 to 19 us and an option of 184
  bytes 20 to 57 us, measured in a loop on one cpu; 31744 `socket(AF_INET6, SOCK_DGRAM)`
  made by eight threads, one a cpu, 40.9 s; making two instances of tracefs and writing
  their filters 620 ms.
- Another service of the system is at work long after the snapshot: `init: Service
  'bugreportd' (pid 3989) exited with status 0 oneshot service took 311.763000 seconds in
  background`, at 589.2 s of the kernel's clock.
- For the shell user the two tokens are in `/data/local/tmp/lpx`; `escaped-token` there is
  0644 of uid 0 and gid 0.

## Run 5, as root: a ring of perf is mapped with 1 + 2^n pages or not at all

Shown by run 5 of 2026-12-06, the shell user made root.

- **A ring of perf is mapped only with a control page and a power of two of data pages.**
   `mmap()` of 16 pages and of 128 pages on the descriptor of the event answered `EINVAL`
   for nine events (`kernel/events/core.c`: "If we have rb pages ensure they're a
   power-of-two number"). 17 and 129 pages are what is to be asked for.
- **A task killed while it sleeps in `exit_mm()` on a lock goes on only when the lock is
  let go, and is a zombie after `exit_itimers()`.** A thread with 4096 single-page
  mappings, killed in an exec and waiting in `exit_mm()` for the lock of a helper, was a
  zombie 30, 112, 44 and 33 ms after the kill (the helper's lock is let go 29 to 43 ms
  after its word). Until then nothing it frees through RCU is queued: a grace period
  asked earlier does not have it.
- Costs as root in the first 42 s of the run: a `gettid` 5 to 127 us (117 and 127 at 31
  and 33 s), an option of 184 bytes 17 to 147 us; 31744 `socket(AF_INET6, SOCK_DGRAM)` by
  eight threads 41.0 s. A grace period asked by the main thread after the zombie: 11, 21,
  43 and 25 ms.
- A run as the shell user began at 341.7 s of the kernel's clock in this run.

## Run 6, as root: a bug report keeps the device busy until about 130 s into a run

Shown by run 6 of 2026-12-06, the shell user made root, begun at 343.054 s of the kernel's
clock.

- **A bug report is taken on every boot, and the run begins inside it.** The kernel's log
  names `dumpstate` (pid 3989) and `bugreportd` (pid 5093, `bugreport_procd`) with `top`,
  `lsof`, `logcat` and `df`; the last of their denials is at about 456 s of the kernel's
  clock and their work ends a little after. With it `surfaceflinger` took up to 1556 % of
  a cpu, `system_server` 585 %, `systemui` and the launcher hundreds: all the cpus together
  were 91 to 97 % busy for the first 40 s of the run and 5 % at 142 s. A run as the app
  begins at about 355.6 s on that clock, so the device lies still only from about 130 s of
  a run as the app; a run is stopped at 180 s.
- **Root reads the share of all the cpus that was busy from the first line of
  `/proc/stat`**: the time the cpus spent in each state, read twice a second apart.
- **An object made by the spray on a fresh socket cost 36 to 45 us** with the cpus idle
  (the objects a thread made in the grace period, less those of its dying phase at one
  every 200 us), where an option set and cleared on one socket in a loop cost 17 to 20 us.
- Rings of 17 pages (the victim's thread) and 129 pages (each thread of the spray) were
  mapped by perf without an error.
- A grace period asked by the main thread after the zombie: 22, 140, 17 and 42 ms, with the
  cpus idle.

## Run 7, as root: a page given back by a kthread of RCU is taken at once by a slab on that cpu

Shown by run 7 of 2026-12-06, the shell user made root, begun at 342.845 s of the kernel's
clock.

- **A kprobe on an instruction gives a register as it is.** Root writes the event to
  `/sys/kernel/tracing/kprobe_events` (`p:lpxk/s do_timer_create+0xac ptr=%x0`: the
  instruction by which the function comes back from its call of the allocator), and enables
  it under `instances/<name>/events/<group>/<name>/enable`. In the `trace` of the instance it
  printed `ptr=0xffffff80a31a4100`, while the line of the tracepoint beside it printed the
  same object hashed (`ptr=00000000c3ad9459`). A filter may name the fields a kprobe prints.
- **An instance counts its time on `mono` here, the clock of the exploit's own
  `CLOCK_MONOTONIC`; the samples of perf are on another clock.** `trace_clock` takes `mono`.
  An event of perf stamps its samples with the clock of the scheduler unless it asks for
  another (`use_clockid` with `CLOCK_MONOTONIC`). Run 8 found the two about 137 ms apart at
  485 s after boot: the object that took a slot, which the instance shows made between
  485.210525 and 485.212174, was stamped 485.347367 by perf.
- The numbers of the tracepoints in that boot: `kmem_cache_alloc` 318, `kmalloc` 319,
  `mm_page_alloc` 324, `mm_page_pcpu_drain` 326, `mm_page_alloc_extfrag` 327.
- **A page of order one given back by `rcuop/3` was taken again 2.2 to 4.0 ms later (31 ms
  once) by a thread making 256-byte objects on the cpu the kthread ran on**, in four rounds
  of four, with the cpus idle; that thread then made its 32 objects in the page in 0.8 to
  3 ms. `rcuop/3` ran on cpu 1 in three rounds and on cpu 0 in one: it is bound to no cpu.
  No page of order one was taken from a block of another kind in any round, and the page
  left a cpu list from the list of the unmovable the one time it left one.
- What `/proc/pagetypeinfo` said before the rounds: in DMA32 the free blocks of order one
  lay 136 to 381 on the unmovable list and 2838 to 3962 on the movable, and the blocks by
  kind were 212 unmovable, 1228 movable and 96 reclaimable; in Normal 17 unmovable.
  `/proc/buddyinfo` counted 2981 to 4362 blocks of order one in DMA32.
- The wait for quiet ended at 145.7 s of the run, the cpus 17 to 36 % busy from 131 s to
  137 s. A grace period asked by the main thread after the kill of a thread: 176, 157, 157
  and 171 ms, with the cpus idle.
- **A file of procfs gives what it has in pieces.** One `read()` of 1 MiB on
  `/proc/slabinfo` did not bring the line of a cache whose counts `/sys/kernel/slab/<cache>/`
  gives (run 7); read to its end in a loop, the line came (run 8): `posix_timers_cache`: 289
  alive of 480 slots, an object of 256 bytes, 32 a slab of 2 pages.
- **The header of a sample of perf is `type` (4 bytes), `misc` (2) and `size` (2).** The
  first bytes of a ring of an event with `PERF_SAMPLE_TID | PERF_SAMPLE_TIME |
  PERF_SAMPLE_RAW` were `09 00 00 00 01 00 58 00`: three samples of 88 bytes. A reader that
  took the size of a sample from the word at 4, which is `misc`, found no record in it.

## Run 8, as root: where the cpus went on this boot

Shown by run 8 of 2026-12-06, the shell user made root, begun at 342.737 s of the kernel's
clock.

- **The bug report is taken by `bugreport_procd` (pid 5093) at 320 to 500 % of a cpu until
  about 90 s of the run**, with `lsof` at 490 % around 46 to 67 s, `top`, and `surfaceflinger`
  up to 1449 % and `ndroid.systemui` up to 827 % in the first 72 s; from about 98 s to 135 s
  `binder:3989_2`, `logcat` and `logd` at 125 to 370 % of a cpu. The cpus were 98 % busy at
  8 s, 63 % at 24 s, 52 % at 46 s, 21 % at 83 s and 6 % at 141 s. The wait for quiet ended at
  141.8 s; the sockets were made 139.6 s after the threads were started.
- The number of the tracepoint `kmem_cache_alloc` (318) in a ring of perf gave the address
  of an object, and a kprobe on the return of the same call gave the same address.
- A page of order one given back by `rcuop/3` was taken again 0.9 to 1.5 ms later by the
  thread making objects on that cpu (cpu 6, cpu 5 and cpu 1 in the first three rounds).
- A grace period asked by the main thread after the kill of a thread: 16, 22, 16 and 18 ms,
  with the cpus idle.
- `/proc/pagetypeinfo` before the rounds: in DMA32 the free blocks of order one lay 128 to
  315 on the unmovable list and 3606 to 4616 on the movable.

## Run 9, as root: where the image lies above RAM, and CPU timers that notify nothing

Shown by run 9 of 2026-12-06, the shell user made root, begun at 342.808 s of the kernel's
clock.

- **The kernel image lies 2 MiB above the start of RAM on this device.** `/proc/iomem` as
  root: "System RAM" from 0x40000000, "Kernel code" from 0x40210000. The range of "Kernel
  code" begins at `_stext` (`arch/arm64/kernel/setup.c`: `kernel_code.start =
  __pa_symbol(_stext)`), and `_stext` is 0x10000 bytes after `_text`, the first byte of the
  image, in the symbol table of this release. So the first byte of the image is at
  0x40200000, and a global of the image is reached through the linear map at
  `0xffffff8000000000 + (symbol - _text) + 0x200000`. To take 0x210000 for the height is to
  write 64 KiB above where meant: it was done four times in this run, into `.bss` where no
  symbol stands, without a crash.
- **A CPU timer made with `SIGEV_NONE` is never armed in this kernel.** With a per-thread
  timer made so, the reap of its task had nothing to unlink (run 8). With one made with
  `SIGEV_SIGNAL`, the SCHED queue of the task held its node at the reap and the reap
  unlinked it, four rounds of four (run 9). `posix_cpu_timer_set()`: "SIGEV_NONE timers
  are never armed"; such a timer keeps its time in the timer object, and `timer_gettime()`
  answers for it all the same.
- **Kprobes with arguments read from memory print them in hex**, and the offsets of the
  types listing are those of the running kernel: `p:lpxk/pe posix_cpu_timers_exit tsk=%x0
  root=+2192(%x0):x64 leftmost=+2200(%x0):x64` printed `tsk=0xffffff808d073cc0
  root=0xffffff80a046ab78 leftmost=0xffffff80a046ab78`, and the head that
  `timerqueue_del()` was given in the same reap was 0x890 above the task
  (`task_struct.posix_cputimers` at 2136, the SCHED queue at 48, its root at 56).
- With `use_clockid` and `CLOCK_MONOTONIC` on an event of perf, its samples carry the times
  of an instance on `mono`: the object that took a slot was stamped 485.815404 by perf and
  made, by the instance, among 32 between 485.814099 and 485.815886.
- An event of perf on `kmalloc` for a thread records both allocations of an IPv6 option;
  a ring of 129 pages (6174 samples of 88 bytes) is gone round by a thread that has made
  3400 options, and its first records are lost.
- `bugreport_procd` took 357 to 493 % of a cpu until about 84 s of the run and `lsof` 490 %
  around 46 to 68 s; the cpus were 99 % busy at 8 s, 29 % at 84 s and 7 % at 141 s. The
  wait for quiet ended at 142.3 s. A grace period asked by the main thread after the kill
  of a thread: 13, 24, 11 and 172 ms.

## Runs 10 and 11, as the app: perf is allowed once SELinux is permissive, and a thread of the app does not keep its cpu

Shown by runs 10 and 11 of 2026-12-06, as the app, begun at 354.914 s and 356.198 s of the
kernel's clock.

- **With SELinux permissive the app opens an event of perf.** The kernel's log has `avc:
  denied { open } for comm="lpx-reader" ... tclass=perf_event permissive=1` beside an event
  in use: the number of the tracepoint `kmem_cache_alloc` (318) is that of the runs as root.
  In the same state the app opened a file of the type `trace_data_file` (`avc: denied {
  open } ... tclass=file permissive=1`), and what the policy would refuse is logged, with
  `audit: rate limit exceeded`.
- `/proc/stat` and `/proc/loadavg` are refused to the app under enforcing (`open errno 13`):
  it cannot read the share of the cpus that is busy.
- **A thread of the app that is always runnable does not keep its cpu.** Eight threads, one
  a cpu, each made its last 128 objects as fast as the call allowed, and all were done
  after 37, 157, 210 and 256 ms (four rounds of runs 10 and 11), where the same took 12 to
  29 ms in the eight rounds of runs 7 to 9 as root. In one round a thread saw the end of
  the grace period 105 ms after the kill where the first saw it 61 ms after. The threads are
  in `cpu:/background`.
- The wait for quiet ended at 142.0 s and 141.1 s of the run. A `gettid` cost 5 to 14 us in
  the last 45 s of the wait, and 387 us at 55 s (run 10); before the first round it cost 11
  and 176 us and was waited for (run 11). A grace period asked by the main thread after the
  zombie: 15 and 31 ms (run 10), 12 and 17 ms (run 11).
- An exec of this static binary by a thread woken for it: the tids were exchanged 5 ms
  (twice), 25 ms and 3 ms after the wake.

## Run 12, as the app: a reap whose node lies in a slot that is not allocated is a panic

Shown by run 12 of 2026-12-06, as the app: the device did not answer after the exploit, and
the output of the exploit was lost.

- The kernel's log: `Unable to handle kernel paging request at virtual address
  0018e18e46f22554`, `pc : rb_next+0x24/0x54`, `lr : timerqueue_del+0x38/0x74`, `x19 :
  ffffff809b171678` (the node), `x0 : 9918e18e46f22544` (what lay at +8 of the node),
  `Comm: lpx-template`, the call trace `rb_next`, `posix_cpu_timers_exit+0x60`,
  `release_task+0xf0`, `wait_consider_task`, `__do_wait`, `kernel_wait4`,
  `__arm64_sys_wait4`; `Kernel panic - not syncing: Oops: Fatal exception`.
- The instruction that faulted reads the left child of a pointer that was the right child
  of the node: the slot held, at +128, what SLUB leaves in a free object of a 256-byte
  cache (the next free object, encoded), or the bytes of an object whose page went back to
  the buddy allocator and was not taken again (the free of the object wrote that pointer).
- It came 11.3 s after the reader of the exploit had opened its event of perf
  (`permissive=1` at 510.99 s, the panic at 522.32 s): in a later round, on a device that
  was busy then (`logd: Skipping entries from slow reader`).

## Run 13, as the app: eight threads looping together never saw a `gettid` under 16 us (what eight busy cpus get: runs 14 and 15)

Shown by run 13 of 2026-12-06, as the app, begun at 354.346 s of the kernel's clock.

- **On at least one of the eight cpus a `gettid` in a loop never cost under 16 us in the
  30 s from 139.8 s to 170.6 s of the run.** Eight threads of the app, one a cpu, and the
  main thread (on the cpu of the first) each measured the cost of 2000 `gettid` (10 ms on
  an idle cpu) every 250 to 500 ms, in four rounds: the costliest of the nine was 16.4 to
  199.5 us in 57 samples. On the main thread's cpu it was 4.9 to 7.3 us in the wait for
  quiet (132 and 137 s), calm at once in two of the rounds, and 9.3 to 98.4 us in the other
  two (waited for, up to 5.4 s). That is what eight busy cpus get for a `gettid` (runs 14
  and 15), not the state of one cpu: the threads were all looping whenever one measured.
  What one thread of the app alone gets on its cpu in that window, runs 16 to 20 say: 4 to
  8 us on most cpus, 10 to 120 us on one to three at a time.
- The kernel's log at the end of the run: `apexd` (pid 6835) "88 packages restored" at
  524.89 s, `init: Service 'apexd' (pid 6835) exited with status 0 oneshot service took
  6.955000 seconds in background` at 530.76 s; `init: Sending SIGKILL to service 'idmap2d'
  (pid 6795)` at 529.76 s; `init: starting service 'virtualizationservice'` at 532.43 s:
  170 to 178 s of the run.

## Run 14, as root: the group of the app is weighed as the root and not limited in time; eight threads looping at once are each four times slower than one

Shown by run 14 of 2026-12-06, the shell user made root, begun at 341.921 s of the kernel's
clock.

- **The group of the app is weighed as the root group and limited in no time.**
  `/dev/cpuctl/background/cpu.shares` is 1024, `cpu.cfs_quota_us` -1 with
  `cpu.cfs_period_us` 100000, and `cpu.stat` counts no period and nothing throttled (read
  as root). `RLIMIT_SIGPENDING` is 15543/15543 for root too. A process of root has no
  `cpu.max` under `/sys/fs/cgroup/system/uid_0/pid_<pid>/` (`open errno 2`).
- **Eight threads of one process looping `gettid` together, one a cpu, each saw 13 to
  16 us a call in 29 samples from 58 s to 148 s of the run, where the main thread alone on
  its cpu saw 3.8 to 8.5 us in the same time (mostly 4 to 5) and the cpus were 9 to 49 %
  busy.** At 32.5 s of the run, the cpus 97 % busy, 110 to 129 us on all eight. So a cost
  measured with all the threads of a process running at once is not the cost on a cpu:
  eight busy cpus are each served at about a quarter of the speed of one, on this device.
- The 31744 sockets (`AF_INET6`, `SOCK_DGRAM`) of eight threads, 3968 each, were made in
  148.1 s (38.8 to 41.0 s in runs 3 to 5).
- The wait for quiet ended at 150.9 s. A run as root whose last line comes at 177.6 s is
  killed at 180 s while it ends (exit status 137); the runs before, whose last line came at
  145 to 152 s, ended with 0.
- Of 716 objects of 256 bytes of one cache made in order on one cpu and 704 of them freed
  in order on it, twelve left alive one in each of twelve of the first slabs: the twelve
  slabs are on the node's list afterwards, each with its one object (`/sys/kernel/slab/
  <cache>`: `node partial 13`, `in partial 13`, with one more slab of one object). A slab
  put on the list of a cpu when its first object is freed goes to the node's list when four
  are there, and stays on it while an object of it is alive.

## Run 15, as root: four busy cpus are served as one, eight at about a third; a kthread of RCU woken on idle cpus gives its pages to the cpu it ran on

Shown by run 15 of 2026-12-06, the shell user made root (nice -20), begun at 344.193 s of
the kernel's clock.

- **Eight threads measured one at a time (each alone on its cpu, the other seven idle:
  2000 `gettid`) cost 3.9 to 8.7 us on every cpu at each tick from 96 s to 146 s of the
  run.** Before 96 s one or two cpus showed 10 to 145 us at a tick (125.5 us at 31 s,
  145.0 us at 36 s, 136.1 us at 61 s) while the others showed 4 to 15: a cpu that is idle
  when asked is not left idle for the 10 ms of the measure.
- **With 1, 2, 4 and 8 threads looping `gettid` at once, one a cpu, the costliest saw in
  eight samples (2.8 s to 140.7 s): 1: 4.7 to 14.1 us; 2: 5.9 to 15.6; 4: 5.6 to 10.8;
  8: 17.3 to 27.8 (131.1 at 2.8 s).** So four busy cpus are served as one is, and eight
  busy cpus are each served at about a third of the speed of one.
- **A bug report ran from the start of the run to about 140 s**: `bugreport_procd` (pid
  5096, begun just before the exploit's pid 5101) with `top`, `lsof`, `logcat`, `df` and
  `crash_dump64` (pids 4821 and 5701); `surfaceflinger` up to 1370 % of a cpu,
  `ndroid.systemui` 757 %, `system_server` 585 %. The cpus were 95 to 100 % busy from 2 s
  to 41 s, 62 to 76 % to 80 s, and 19 to 37 % from 86 s.
- **A `socket(AF_INET6, SOCK_DGRAM)` cost a thread 1067 us when it made 128 alone (137
  ms); eight threads together made 19456 in 9 s** (128 at a time when asked; the slowest of
  the eight 143 ms for its 128, 33 ms at the end).
- **A grace period asked by the main thread after the zombie of a killed thread: 9 to
  17 ms** (four rounds), with the cpus idle.
- **A kthread of RCU (`rcuop/3`) woken while at least five of the eight cpus were idle
  ran on an idle cpu each time (cpu 3, 5, 7 and 2 in four rounds), and the page of order
  one it gave back was taken again by the thread on that cpu 17 to 21 ms later.** In the
  same batch it gave back eight pages more in 0.1 ms, and that thread took them before the
  first. A thread making an object of 256 bytes while the eight threads of its process
  were busy at once made one in about 60 us (32 in 1.6 to 2 ms); eight threads made 768
  each in 41 to 120 ms.
- **The list of order one of a cpu that is full moves its oldest pages to the buddy
  allocator as the next is given back.** In the third round of the run 60 pages of order
  one were given back on cpu 7, and with the third of a batch of nine came
  `mm_page_pcpu_drain` for six and more pages (499.939072 to 499.939092), a page given
  back 0.085 ms before among them. The next page of order one that cpu asked the
  allocator for was that page.

## Run 16, as the app: eight threads measured one at a time cost 4 to 8 us on most cpus, and 10 to 120 us on one to three at a time, from 86 s to 140 s

Shown by run 16 of 2026-12-06, as the app, begun at 356.308 s of the kernel's clock.

- **`/dev/cpuctl/background/cpu.shares`, `cpu.cfs_quota_us`, `cpu.cfs_period_us`,
  `cpu.stat` and `/sys/fs/cgroup/apps/uid_10116/pid_<pid>/cpu.max`, `cpu.weight`,
  `cpu.stat` are refused to the app** (`open errno 13`), as `/proc/stat` and
  `/proc/loadavg` are. The probe of the exploit shows `nice -20` for a thread of the app.
- **Eight threads of the app measured one at a time (each alone on its cpu, the other
  seven idle: 2000 `gettid`): at the ticks from 86 s to 140 s of the run, 7, 8, 3, 5, 3,
  5, 3, 7, 4, 5, 6 and 7 of the eight were under 9 us.** At most ticks one to three cpus
  cost 10 to 120 us (91.0 us at 101 s, 118.9 us at 106 s, 102.7 us at 115 s, 20.0 us at
  131 s) and the others 4 to 8 us. In the first 80 s one or two cpus at a time showed 37
  to 316 us (316.0 and 302.0 at 36 s, 217.2 at 61 s, 171.1 at 46 s and 171.4 at 70 s).
- **With 1, 2, 4 and 8 threads of the app looping `gettid` at once, one a cpu, the
  costliest saw, from 61 s to 140 s: 1: 4.4 to 21.2 us; 2: 4.9 to 158.0; 4: 6.6 to 14.3;
  8: 18.2 to 40.9**; in the first 41 s eight threads saw 224.1 us at 3 s, 153.5 us at
  21 s and 718.6 us at 41 s.
- **A `socket(AF_INET6, SOCK_DGRAM)` cost a thread of the app 5472 us when it made 128
  alone at 3.7 s (700 ms); the 19456 were made in 15 s**, in passes of 128 by each of the
  eight threads when asked (the slowest thread of a pass 571 ms for its 128).
- The main thread of the app saw a `gettid` of 19.9, 13.3, 12.4 and 13.6 us at 143.0,
  143.6, 144.1 and 144.6 s of the run, and of 4.1 to 6.4 us at the ticks of 121 s, 131 s
  and 135 s.
- **With SELinux permissive the app opened an event of perf on a tracepoint for another
  thread of its own** (`avc: denied { open } for comm="lpx-reader" ... tclass=perf_event
  permissive=1`), as it had in runs 10 and 11.
- A grace period asked by the main thread after the zombie of a killed thread: 46 ms (one
  cpu at 112.9 us at the gate) and 15 ms (one at 9.7 us).
- An exec of this static binary by a thread woken for it: the tids were exchanged 3 ms and
  1 ms after the wake.
- The kernel's log at the end of the run: `logd: Skipping entries from slow reader` at
  472.3, 486.1, 503.0, 506.8 and 510.3 s of the clock of the device (116.0 to 154.0 s of
  the run), and `crash_dump64` for a process of the bluetooth service (uid 1002, `sig=6`
  at 516.7 s).

## Run 17, as the app: the same costs in the window; a kthread of RCU went to a cpu that had cost most in the measure

Shown by run 17 of 2026-12-06, as the app, begun at 357.002 s of the kernel's clock.

- Eight threads of the app measured one at a time: at the ticks from 85 s to 136 s, 8, 4,
  7, 5, 7, 7, 7, 8, 4, 7 and 7 of the eight were under 9 us (83.8 us on one cpu at 116 s,
  13.4 and 14.5 us on two at 91 s); at 140 s, 2 of 8 (6.7 to 21.0 us).
- With 1, 2, 4 and 8 threads looping at once, from 60 s to 140 s: 1: 5.1 to 28.6 us; 2:
  4.7 to 8.3; 4: 6.4 to 30.9; 8: 15.6 to 113.3 (113.3 at 100 s, 66.1 at 140 s).
- A `socket(AF_INET6, SOCK_DGRAM)` cost a thread 1633 us when it made 128 alone at 2.6 s;
  the slowest thread of a pass took 1145 ms for its 128 at 15 s; the 19456 were made in
  15 s.
- A grace period asked by the main thread after the zombie of a killed thread: 15 ms and
  15 ms. An exec of the static binary by a thread woken for it: the tids were exchanged
  5 ms and 16 ms after the wake.
- **A kthread of RCU woken about 0.1 s after a measure in which cpu 4 had cost 83.7 us and
  cpu 5 18.0 (five of the eight under 9 us) ran on cpu 4**, and its page was taken by the
  thread on cpu 4, which made its 768 objects in 238 ms where the others took 39 to 183.
  What that cpu cost in the measure does not say where the kthread goes: the two runs as
  the app with a cpu over 9 us at the measure had the kthread on the costliest once (this
  run) and the slot in the hands of the spray both times. In run 20, with three cpus over
  9 us at the measure, the slot was the spray's as well.

## Run 18, as the app: ticks where all eight cpus cost 10 to 52 us a `gettid`

Shown by run 18 of 2026-12-06, as the app, begun at 357.298 s of the kernel's clock.

- Eight threads of the app measured one at a time: at the ticks from 75 s to 135 s, 8, 4,
  8, 6, 8, 0, 7, 3, 7, 6, 7, 2 and 8 of the eight were under 9 us, and at 141 s, 0 of 8.
  **At 101 s all eight cost 9.6 to 17.0 us and at 141 s 9.8 to 52.0 us**: the device as a
  whole was busy then, for longer than the 10 ms of the measure.
- The main thread alone saw a `gettid` of 487.6 us at 30.7 s (2000 calls in 975 ms), of
  41.6 us at 50.9 s, of 21.8 us at 125.8 s and of 14.2 us at 130.2 s.
- With 1, 2, 4 and 8 threads looping at once, from 60 s to 141 s: 1: 4.6 to 15.2 us; 2:
  4.9 to 164.7 (164.7 at 141 s); 4: 6.9 to 21.5; 8: 15.4 to 314.0 (314.0 at 61 s, 30.5 at
  120 s).
- A `socket(AF_INET6, SOCK_DGRAM)` cost a thread 690 us when it made 128 alone at 3.6 s;
  the slowest thread of a pass took 565 ms for its 128; the 19456 were made in 15 s.
- A grace period asked by the main thread after the zombie of a killed thread: 9 ms and
  17 ms. An exec of the static binary by a thread woken for it: the tids were exchanged
  2 ms after the wake, twice. A thread of the app made 768 objects of 256 bytes in 15 to
  66 ms in one round and in 38 to 289 ms in another, the eight threads busy at once.

## Run 19, as the app: the same again; what the runs as the app say of the window

Shown by run 19 of 2026-12-06, as the app, begun at 355.006 s of the kernel's clock.

- Eight threads of the app measured one at a time: at the ticks from 76 s to 135 s, 8, 3,
  8, 5, 8, 3, 5, 7, 7, 3, 3, 7 and 4 of the eight were under 9 us, and at 140 s, 4 of 8
  (189.0 us on one cpu). The main thread alone saw a `gettid` of 128.2 us at 50.0 s, of
  181.1 us at 66.2 s and of 63.2 us at 95.2 s.
- With 8 threads looping at once: 300.6 us at 61.8 s, 34.6 us at 80 s, 56.4 us at 101 s
  and at 121 s, 27.5 us at 141 s.
- A `socket(AF_INET6, SOCK_DGRAM)` cost a thread 986 us when it made 128 alone at 3.5 s;
  the slowest thread of a pass took 656 ms for its 128; the 19456 were made in 15 s.
- A grace period asked by the main thread after the zombie of a killed thread: 16 ms and
  17 ms. An exec of the static binary by a thread woken for it: the tids were exchanged
  2 ms and 3 ms after the wake. A thread of the app made 768 objects of 256 bytes in 20 to
  230 ms in one round and in 34 to 82 ms in another, the eight threads busy at once.
- **Over the five runs as the app (16 to 20), in 66 ticks from 75 s to 141 s of a run, 22
  (33 %) had fewer than five of the eight cpus under 9 us a `gettid`, and 2 had none**
  (101 s and 141 s of run 18). The rest had five to eight. The bursts last longer than the
  measure and lie on one to three cpus, or on all eight for a moment; they come and go
  within seconds.

## Run 20, as the app: the same again

Shown by run 20 of 2026-12-06, as the app, begun at 356.951 s of the kernel's clock.

- Eight threads of the app measured one at a time: at the ticks from 75 s to 135 s, 5, 5,
  3, 8, 7, 5, 2, 7, 5, 5, 4, 7 and 4 of the eight were under 9 us, and at 141 s, 6 of 8.
  The main thread alone saw a `gettid` of 56.4 us at 95.5 s and of 19.3 us at 105.1 s.
- With 8 threads looping at once: 415.4 us at 22.7 s, 470.0 us at 42.8 s (405.4 us with
  4 threads), 28.0 us at 81 s, 37.0 us at 101 s, 20.1 us at 120 s and 146.7 us at 141 s.
- A `socket(AF_INET6, SOCK_DGRAM)` cost a thread 1392 us when it made 128 alone at 2.0 s;
  the 19456 were made in 10 s.
- A grace period asked by the main thread after the zombie of a killed thread: 11 ms and
  16 ms. An exec of the static binary by a thread woken for it: the tids were exchanged
  2 ms after the wake, twice.
