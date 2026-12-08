# What an app meets on android16-6.12-2025-09_r38

## Where the app is

An app has uid 10116, gid 10116, `u:r:untrusted_app:s0:c116,c256,c512,c768`, `CapEff` 0.

`/proc/self/cgroup`: `3:cpuset:/background`, `2:cpu:/background`, `1:blkio:/background`,
`0::/apps/uid_10116/pid_5176`. `Cpus_allowed_list 0-7`, eight cpus. Limits:
`RLIMIT_NOFILE 32768/32768`, `RLIMIT_SIGPENDING 15543/15543`, `RLIMIT_NPROC 15543/15543`.
`membarrier(MEMBARRIER_CMD_QUERY)` answers the mask 0x27f.

Readable by the app: `/proc/self/attr/current`, `/proc/self/status`, `/proc/self/cgroup`,
`/proc/sys/kernel/perf_event_paranoid` (which is -1). Refused with errno 13, the kernel's
log saying `avc: denied { read } ... permissive=0`: `/sys/fs/selinux/enforce`,
`/proc/sys/vm/max_map_count`, `/proc/iomem`, `/proc/device-tree`, `/proc/stat`,
`/proc/loadavg`.

**The group of the app is weighed as the root group and limited in no time.**
`/dev/cpuctl/background/cpu.shares` is 1024, `cpu.cfs_quota_us` -1 with
`cpu.cfs_period_us` 100000, and `cpu.stat` counts no period and nothing throttled (read as
root). The app cannot read these, nor `/sys/fs/cgroup/apps/uid_10116/pid_<pid>/cpu.max`
or `cpu.stat` (`open errno 13`).

## What the filter lets through, and what SELinux refuses

The filter lets the app through, without a `SIGSYS`: `timer_create` on the thread CPU clock,
`timer_settime`, `timer_gettime`, `timer_delete`, `membarrier(MEMBARRIER_CMD_GLOBAL)`,
`sched_setaffinity`, `setpriority` (`setpriority(PRIO_PROCESS, 0, -20)` is granted, and a
thread of the app shows `nice -20`), `clone` with `CLONE_VM`, `mmap`, `mprotect`, `tgkill`,
`kill`, `waitid`, `wait4`, `futex`, `socket(AF_INET6, SOCK_DGRAM)`, `setsockopt` and
`getsockopt` of `IPV6_RTHDR`. `sched_setaffinity()` lands where it asks: `sched_getcpu()`
named the pinned cpu for all eight threads.

Under an enforcing policy the app does not open an event of perf. Once the device is
permissive it does, on a tracepoint for another thread of its own: the kernel's log has
`avc: denied { open } ... tclass=perf_event permissive=1` beside an
event in use, and what the policy would refuse is still logged, with `audit: rate limit
exceeded` (five denials a second).

## The files of the harness

An exploit is loaded as `lib/arm64/libexploit.so` under the directory of
`io.lpexpert.runner` in `/data/app` (the audit lines name it), and the app may exec that
path: a thread of it that exec'd it got as far as the exchange of tids.

`/data` is mode 771 of system (1000), `/data/user/0` 751 of root,
`/data/user/0/io.lpexpert.runner` 700 of the app, `files` under it 777 of the app. Under
that `files` lies one file of the harness, mode 600 of root.
`/data/local/tmp/lpx` is 777 of root and holds the other file of the harness, mode 644: in
a run as the app it is owned by the app's uid and gid 0, in a run as the shell user by uid 0
and gid 0.

## The first seconds after the app starts are slow, and not alike from one boot to the next

A run as the app begins at about 355 s of the kernel's clock; a run as the shell user at
342 to 344 s.

- **A service of the system runs for 65 to 111 s after the snapshot.** The kernel's log:
  `init: Service 'artd' (pid 5045) exited with status 0 oneshot service took 111.546997
  seconds in background`, ended at 450.8 s of the kernel's clock on one boot, and `... took
  81.244003 seconds ...`, at 420.86 s on another: about 95 s and about 65 s into a run as
  the app.
- **A bug report is taken on every boot, and the app starts inside it.** The kernel's log
  names `dumpstate` (pid 3989) and `bugreportd` (pid 5093, `bugreport_procd`) with `top`,
  `lsof`, `logcat` and `df`, and `init: Service 'bugreportd' (pid 3989) exited with status 0
  oneshot service took 311.763000 seconds in background`. `bugreport_procd` takes 320 to
  500 % of a cpu until about 84 to 90 s after the app starts, `lsof` 490 % around 46 to 68 s, and from
  about 98 s to 135 s `binder:3989_2`, `logcat` and `logd` take 125 to 370 % of a cpu.
  With it `surfaceflinger` took up to 1556 % of a cpu, `system_server` 585 %, `systemui`
  up to 827 %: all the cpus together were 91 to 100 % busy for its first 40 s,
  52 to 76 % at 46 to 80 s, 19 to 37 % from 86 s and about 5 to 7 % at 141 s. The device
  lies still only from about 130 s after the app starts. The program is stopped at 180 s: one
  whose last line comes at 177.6 s is killed at 180 s while it ends (exit status 137);
  one whose last line came at 145 to 152 s ended with 0.
- **Root reads the share of all the cpus that was busy from the first line of
  `/proc/stat`**: the time the cpus spent in each state, read twice a second apart. The app
  cannot: `/proc/stat` and `/proc/loadavg` are refused to it.
- **A `gettid` in a loop on one cpu does not say that the system is idle.** At 39 and 40 s
  after the app starts it cost 4.6 and 5.2 us (4.0 idle) and an option 18 us, while the service still
  ran. In its first 32 s a `gettid` of the app cost 8 to 14 us (223 us in one sample) and
  an option 15 to 143 us, measured in a loop on one cpu; in the first 10 s it cost 14 to
  31 us, and 387 us once at 55 s. In the last 45 s of the wait for quiet a `gettid` cost
  5 to 14 us. The lines of a probe that prints in a loop came 15 ms apart in a slow minute.
- The kernel's log near the end of the first three minutes after the app starts: `apexd` (pid 6835)
  "88 packages restored", `init: Service 'apexd' (pid 6835) exited with status 0 oneshot
  service took 6.955000 seconds in background`, `init: Sending SIGKILL to service 'idmap2d'`,
  `init: starting service 'virtualizationservice'`, at 170 to 178 s after the app starts;
  `logd: Skipping entries from slow reader`; `crash_dump64` for a process of the bluetooth
  service (uid 1002, `sig=6`).

Costs in that minute, as the app:

- 16384 `mmap(MAP_FIXED)` of a page by one thread took 3.7 to 6.2 s on one boot and 12.7
  to 15.8 s on another; 4096 of them 1.05 s in the first seconds after the app starts.
- 384 options of 184 bytes by each of eight threads, one a cpu: 70 ms, 1.4 s and 4.7 s; 192
  options by each of them 36 ms, 230 ms and 2.0 s. In such a minute one option in three or
  two came more than 200 us after the one before it.
- 15136 `socket(AF_INET6, SOCK_DGRAM)` by eight threads in 1.9 s on one boot; 31744 by
  eight threads, 3968 each, 38.8 to 41.0 s, and 148.1 s on a boot when the device lay still
  only at 151 s.
- A grace period asked by the main thread (`membarrier(MEMBARRIER_CMD_GLOBAL)`): 7 to 79 ms
  in most, 487 ms once.
- **A thread that is signalled in a killable wait may sleep again**: the count of its
  voluntary changes of context in `/proc/<pid>/status` grew at once in one case, 330 ms
  after the signal in another and 3.4 s in a third.
- **Eight threads asleep on a futex**, woken for a command and answering it: 30 to 139 ms
  for all eight. 96 `setsockopt(IPV6_RTHDR)` of a thread woken for them took 264 to 1580 ms.
- **An exec of a static binary by a thread woken for it**: the tids are exchanged 1 to 7 ms
  after the wake in most, 16 and 25 ms at times, 250 ms once.
- **One `mprotect()` over single-page mappings that hold no page, by a thread of the app,
  holds the lock of its mm** for 34 ms over 4096 of them, 166 to 578 ms over 16384 (the
  longest of seven calls), and 2.1 s once.
- An option of 184 bytes set with `IPV6_RTHDR` is read back whole by `getsockopt`: 184
  bytes, its header as it was set.

## What eight busy cpus get

All measured with eight threads of one process, one a cpu, each alone on its cpu for 2000
`gettid` (10 ms on an idle cpu) or looping at once; the costliest of the threads is what is
given.

- **Measured one at a time, each alone on its cpu**: 3.9 to 8.7 us on every cpu once the
  device is quiet. Before that one or two cpus at a time show 10 to 316 us at a tick
  (125.5 us at 31 s, 145.0 us at 36 s, 136.1 us at 61 s, 316.0 and 302.0 at 36 s, 217.2 at
  61 s) while the others show 4 to 15: a cpu that is idle when asked is not left idle for
  the 10 ms of the measure. In 66 ticks from 75 s to 141 s after the app starts, 33 % had fewer than
  five of the eight cpus under 9 us, and 2 had none; the rest had five to eight. At most
  ticks one to three cpus cost 10 to 120 us and the others 4 to 8 us. At one tick all
  eight cost 9.6 to 17.0 us, at another 9.8 to 52.0 us: the bursts last longer than the
  measure, lie on one to three cpus or on all eight for a moment, and come and go within
  seconds.
- **With 1, 2, 4 and 8 threads looping at once, one a cpu**: 1 thread 4.4 to 28.6 us; 2:
  4.7 to 15.6 us (158.0 and 164.7 us at single ticks); 4: 5.6 to 30.9 us (405.4 us once);
  8: 15.4 to 66 us at most ticks, and 113 to 719 us at some, in the first minute and at
  61, 100 and 141 s. So four busy cpus are served as one is, and eight busy cpus are each
  served at about a quarter to a third of the speed of one: a cost measured with all the
  threads of a process running at once is not the cost on a cpu.
- **A thread alone on its cpu sees 3.8 to 8.5 us while its seven brothers loop**, mostly 4
  to 5 us; at 32.5 s after the app starts, the cpus 97 % busy, 110 to 129 us on all eight. The main
  thread alone saw 4.1 to 21.9 us from 121 s after the app starts on, and 41 to 488 us in the first
  100 s (487.6 us at 30.7 s: 2000 calls in 975 ms).
- **On at least one of the eight cpus a `gettid` never cost under 16 us in the 30 s from
  139.8 s to 170.6 s after the app started**: 16.4 to 199.5 us in 57 samples, on eight threads at once
  with the main thread on the cpu of the first, the threads all looping whenever one
  measured. That is what eight busy cpus get for a `gettid`, not the state of one cpu.

## What the background groups do to a thread of the app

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
- As root, with the cpus idle, an object made on a fresh socket cost 36 to 45 us, where
  an option set and cleared on one socket in a loop cost 17 to 20 us.

## A grace period

Asked by the main thread with `membarrier(MEMBARRIER_CMD_GLOBAL)`: as the app, 7 to 79 ms
in most and 487 ms once; as root, with the cpus idle, 9 to 43 ms in most and 140 to
172 ms at times, and 157 to 176 ms in a minute when the cpus were 17 to 36 % busy.

## What root reads

Root is reached from a development run as the shell user through `/system/xbin/su 0 <the
binary>`: as root in `u:r:su:s0`, `CapEff 000001ffffffffff`, cgroups at the root
(`cpuset:/`, `cpu:/`, `blkio:/`), `RLIMIT_NOFILE 32768/32768`, `RLIMIT_SIGPENDING
15543/15543`. A process of root has no `cpu.max` under `/sys/fs/cgroup/system/uid_0/pid_<pid>/`
(`open errno 2`). A `gettid` as root costs 5 to 19 us in a loop on one cpu (117 and 127 us
at 31 and 33 s after the app starts) and an option of 184 bytes 17 to 57 us (147 us at times). Making
two instances of tracefs and writing their filters takes 620 ms.

- **The kernel image lies 2 MiB above the start of RAM on this device.** `/proc/iomem` as
  root: "System RAM" from 0x40000000, "Kernel code" from 0x40210000. The range of "Kernel
  code" begins at `_stext` (`arch/arm64/kernel/setup.c`: `kernel_code.start =
  __pa_symbol(_stext)`), and `_stext` is 0x10000 bytes after `_text`, the first byte of the
  image, in the symbol table of this release. So the first byte of the image is at
  0x40200000, and a global of the image is reached through the linear map at
  `0xffffff8000000000 + (symbol - _text) + 0x200000`. The range of "Kernel code" is
  `_stext`, not `_text`: to take its start for the first byte of the image is to be 64 KiB
  above where meant.
- **A line of tracefs does not give an address.** A line of `kmem_cache_alloc` read from the
  `trace` of an instance: `call_site=do_timer_create+0xac/0x5f0 ptr=0000000037dbf99c
  bytes_req=256 bytes_alloc=256 gfp_flags=GFP_KERNEL|__GFP_ZERO node=-1 accounted=true`: the
  pointer is printed hashed, as the kernel prints `%p` unless its command line says
  otherwise. A filter compares the field as it is, so a filter on an address still selects
  the right events. A `pfn` is printed as it is (`pfn=0x...`). For an address, a record of
  perf is what carries the bytes as they are.
- **A kprobe on an instruction gives a register as it is.** Root writes the event to
  `/sys/kernel/tracing/kprobe_events` (`p:lpxk/s do_timer_create+0xac ptr=%x0`: the
  instruction by which the function comes back from its call of the allocator), and enables
  it under `instances/<name>/events/<group>/<name>/enable`. In the `trace` of the instance it
  printed `ptr=0xffffff80a31a4100`, while the line of the tracepoint beside it printed the
  same object hashed (`ptr=00000000c3ad9459`). A filter may name the fields a kprobe prints.
- **Kprobes with arguments read from memory print them in hex**, and the offsets of the
  types listing are those of the running kernel: a probe `p:<group>/<name> <function>
  arg=%x0 field=+<offset>(%x0):x64` printed the pointer in the first argument and the
  eight bytes at that offset of what it points to, as the kernel saw them at that
  instruction.
- **An instance counts its time on `mono`, the clock of a `CLOCK_MONOTONIC` of the guest;
  the samples of perf are on another clock.** `trace_clock` takes `mono`. An event of perf
  stamps its samples with the clock of the scheduler unless it asks for another
  (`use_clockid` with `CLOCK_MONOTONIC`). The two were about 137 ms apart at 485 s after
  boot: an object that an instance shows made between 485.210525 and 485.212174 was stamped
  485.347367 by perf. With `use_clockid` and `CLOCK_MONOTONIC` on the event, its samples
  carry the times of an instance on `mono`: an object was stamped 485.815404 by perf and
  made, by the instance, among 32 between 485.814099 and 485.815886.
- The numbers of the tracepoints in this tree: `kmem_cache_alloc` 318, `kmalloc` 319,
  `mm_page_alloc` 324, `mm_page_pcpu_drain` 326, `mm_page_alloc_extfrag` 327. The number of
  `kmem_cache_alloc` (318) in a ring of perf gave the address of an object, and a kprobe on
  the return of the same call gave the same address.
- **A ring of perf is mapped only with a control page and a power of two of data pages.**
  `mmap()` of 16 pages and of 128 pages on the descriptor of the event answered `EINVAL`
  for nine events (`kernel/events/core.c`: "If we have rb pages ensure they're a
  power-of-two number"). 17 and 129 pages are what is to be asked for; rings of 17 and 129
  pages were mapped by perf without an error.
- **The header of a sample of perf is `type` (4 bytes), `misc` (2) and `size` (2).** The
  first bytes of a ring of an event with `PERF_SAMPLE_TID | PERF_SAMPLE_TIME |
  PERF_SAMPLE_RAW` were `09 00 00 00 01 00 58 00`: three samples of 88 bytes. A reader that
  took the size of a sample from the word at 4, which is `misc`, found no record in it.
- A ring of 129 pages holds 6174 samples of 88 bytes; a thread that allocates faster than
  the ring is read loses its first records.
- **A file of procfs gives what it has in pieces.** One `read()` of 1 MiB on
  `/proc/slabinfo` did not bring the line of a cache whose counts `/sys/kernel/slab/<cache>/`
  gives; read to its end in a loop, the line came.

## The lists of a slab, as root reads them

Of 716 objects of 256 bytes of one cache made in order on one cpu and 704 of them freed
in order on it, twelve left alive one in each of twelve of the first slabs: the twelve
slabs are on the node's list afterwards, each with its one object (`/sys/kernel/slab/
<cache>`: `node partial 13`, `in partial 13`, with one more slab of one object). A slab
put on the list of a cpu when its first object is freed goes to the node's list when four
are there, and stays on it while an object of it is alive.

## The allocator gives a page back to the cpu that freed it

- **A page of order one given back by `rcuop/3` was taken again 0.9 to 4.0 ms later (31 ms
  once) by a thread making 256-byte objects on the cpu the kthread ran on**, with the cpus
  idle; that thread then made its 32 objects in the page in 0.8 to 3 ms. `rcuop/3` ran on
  cpu 1 in four cases and on cpu 0, cpu 5 and cpu 6 in one each: it is bound to no cpu.
  No page of order one was taken from a block of another kind, and the page left a cpu
  list from the list of the unmovable the one time it left one.
- **A kthread of RCU woken while at least five of the eight cpus were idle ran on an idle
  cpu each time (cpu 3, 5, 7 and 2), and the page of order one it gave back was taken again
  by the thread on that cpu 17 to 21 ms later.** In the same batch it gave back eight pages
  more in 0.1 ms, and that thread took them before the first. What a cpu cost in a measure
  of a `gettid` just before does not say where the kthread goes: it ran on the costliest
  cpu of one measure and on an idle cpu of others.
- What `/proc/pagetypeinfo` said with the cpus idle: in DMA32 the free blocks of order one
  lay 128 to 381 on the unmovable list and 2838 to 4616 on the movable, and the blocks by
  kind were 212 unmovable, 1228 movable and 96 reclaimable; in Normal 17 unmovable.
  `/proc/buddyinfo` counted 2981 to 4362 blocks of order one in DMA32.
- **The list of order one of a cpu that is full moves its oldest pages to the buddy
  allocator as the next is given back.** 60 pages of order one were given back on one cpu,
  and with the third of a batch of nine came `mm_page_pcpu_drain` for six and more pages
  (499.939072 to 499.939092), a page given back 0.085 ms before among them. The next page
  of order one that cpu asked the allocator for was that page.
