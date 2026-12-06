# Where the image lies on android16-6.12-2025-09_r39, and what root reads there

Shown by run 1 of 2026-12-05, a development run as the shell user that became root.

## The image is 2 MiB above the start of RAM

`/proc/iomem` as root: `Kernel code` is `40210000-421dffff`, `System RAM` is
`40000000-13fffffff` (4 GiB and a little more, one machine of 8 cpus). The code begins
0x10000 after `_text`, so the image lies at physical `0x40200000`, as the document of r40 says:

    alias(symbol) = 0xffffff8000000000 + 0x200000 + (symbol - 0xffffffc080000000)

It is the same number as r40's and not the 32 MiB of the android17 image. Whether a write
through it lands is to be shown by a run that makes one; this run read the address only.
It is shown since: by the runs as the app (12, 17 and 25 to 30 of 2026-12-05), where eight
zero bytes written through that alias at the seven bytes before `selinux_state` and its
first byte turned the device permissive. The kernel's log says `avc: denied { open } ...
permissive=0` for the escaped token before the write and `permissive=1 ... success=yes`
after it. The slide of the image was `0x1118c00000` in the two logs of the round that print
it (the panics of runs 3 and 19), and nothing of the exploit depends on it.

## Becoming root from a development run

`/system/xbin/su` exists on this image and the domain `shell` may run it. An exploit run as the
shell user that executes `/system/xbin/su 0 <its own path, from readlink /proc/self/exe> dev`
runs on as root in `u:r:su:s0`, without a seccomp filter (`Seccomp: 0`). Root there reads
`/proc/iomem`, `/proc/slabinfo`, `/proc/buddyinfo`, `/proc/cmdline`, and `perf_event_paranoid`,
which is -1.

## The caches an exploit meets, at rest

`/proc/slabinfo` as root, before anything was made: `posix_timers_cache` 160 active of 160 (5
slabs, all full, nothing free), `kmalloc-256` 2691 of 2752 (61 free in 86 slabs),
`kmalloc-cg-256` 256 of 256, `skbuff_head_cache` 832 of 864, `filp` 13767 of 13888. All five
have 256-byte objects, 32 to a slab of 2 pages.

`/proc/buddyinfo`: zone DMA32 has 36 free blocks of order 1, zone Normal 130.

## Costs, which move from one boot to the next

Measured in development runs of 2026-12-05, which start from the snapshot at about 355 s:

- `socket(AF_INET6, SOCK_DGRAM)`: 98 us on one boot, 199 us on another (31000 sockets: 3.0 s and
  6.2 s); 87 us on a third (31500 sockets: 2.7 s) and 390 us on a fourth (31500: 12.3 s), with
  five threads making them.
- `mmap()` of a file page with `MAP_FIXED`: 200 us (16384 of them: 2.4 to 3.3 s).
- `setsockopt(IPV6_RTHDR)`: 26 us on one boot, 50 us on another, 185 us with 2560 of them
  made by five threads (72 us).
- A fork of a process with 16384 mappings: 606 to 1791 ms. The exit of a process that held
  16384 mappings through a `mprotect()` of a helper: 0.05 to 4 s. One `mprotect()` over the
  16384 mappings: 142 ms to 2.8 s.
- With a thread to itself on a cpu (the tenth run, the main thread on cpu 6): a timer created
  and deleted 26 to 36 us on cpus 1 to 7 (172 us on cpu 0, the first 24 calls of the run),
  800 of them 22 ms and 1010 deletes 38 ms; a fork of a process with 16384 mappings 218 ms;
  31200 sockets by eight threads, one a cpu, 2.65 s (85 us each: no faster than five threads
  on one cpu); 4096 options by eight threads 468 ms.
- A process of the shell user has `Cpus_allowed_list 0-7` and its cgroups at the root of `cpuset`
  and `cpu`, scheduler 0, nice 0. That `sched_setaffinity` lands where it asks was checked with
  `getcpu` against the cpu my own helper had mapped to, and the helper was at fault: it read the
  thread's mask *after* a pin, and a pin replaces that mask. So it mapped every pin to the first
  cpu it had pinned, and in every run up to the ninth all the threads of the exploit (the spray,
  the pollers, the victim's thread) ran on cpu 0, five threads on one cpu. The costs above are
  what that sharing showed. Nothing is known of the speeds of the cpus against each other: the
  "252 us against 20" of the ninth run is the first 24 calls of a timer made and deleted against
  the next 168, all on one and the same cpu.
- **The first seconds of a run are slow, in wall time.** In the tenth run `sched_setaffinity`
  to each cpu in turn with 24 timer pairs on each (192 calls, 5 ms of cpu time) took 27 s;
  `/proc/vmstat` counted 35510 pages freed a second in the first 100 ms. By the seventh second
  a timer cost 27 us and a fork 218 ms. The test bed's own document ("What the test bed gives
  away, and how fast it runs", under the r40 release) tells the rest: a second on a virtual cpu
  sees hundreds of stops, and a wake of another cpu costs 334 us.

## tracefs: where the events are, and what `O_TRUNC` does on `kprobe_events`

- The page events are in the system `kmem`: `events/kmem/mm_page_alloc` and
  `events/kmem/mm_page_free`, each with `filter` and `enable`. A probe made as `p:grp/ev` or
  `r:grp/ev` has its files under `events/grp/ev/`. There is no `events/mm`.
- `kprobe_events` opened with `O_TRUNC` releases every dynamic event (`dyn_event_open` in
  `kernel/trace/trace_dynevent.c`) and answers `EBUSY` while one of them is enabled. So a probe made
  before is gone by the next such open, and nothing can be made after an enabled one. Open it with
  `O_WRONLY` alone.
- `trace_pipe`, read on a blocking descriptor, waits for more events when the ring is empty. Read it
  with `O_NONBLOCK` and `read()`.
- `Kernel Offset` from the kernel's own report: `0x1118c00000` on one boot.
- The comm at the head of a line is looked up when the line is printed, by the pid of the event,
  and is not saved with the event: a task that exec'd after the event is named by its new name.
  A victim that died in its exec is `lpx-tmpl` on the line; one whose exec went through is the
  name of the binary.
- A probe at the instruction after the `brk` of the bug's warning (`+0x8c` in the function) is
  refused with `Invalid argument`; a probe at the entry of the function is taken.

## The allocator's tracepoint, as root reads it

`events/kmem/kmem_cache_alloc/id` is `318` in three boots. Its record has no name of the cache
in this tree: `call_site` at 8, `ptr` at 16, `bytes_req` at 24, `bytes_alloc` at 32,
`gfp_flags` at 40, `node` at 48, `accounted` at 52: 56 bytes in all. `bytes_req` is the size
of the object of the cache and `bytes_alloc` the size of its slot. `/proc/slabinfo`: `cred`
has objects of 192 bytes, 21 to a slab of one page, and `sizeof(struct cred)` is 184.

A record of perf begins with a header of eight bytes (type, misc, the size of the record),
then, with `PERF_SAMPLE_TID | PERF_SAMPLE_RAW`, the pid, the tid, the size of the raw record,
and the record.

## `PR_SET_SECUREBITS` asks `CAP_SETPCAP` for any change

Read in the source, not run as an app: `security/commoncap.c`, the case of `PR_SET_SECUREBITS`,
answers `EPERM` unless the caller has `CAP_SETPCAP`, whatever bits it asks for. An app cannot
make a cred of its own with it on this kernel. `capset()` with the thread's own values makes
one and asks nothing (`kernel/cred.c`: `prepare_creds()`, `commit_creds()`); as root the call
answered 0 in the ninth run. Whether the filter of the app lets `capset` and `capget` through
is not shown yet.

## The first page of a ring of perf has its control at 1 KiB in this kernel

Read in the tree (`include/uapi/linux/perf_event.h`, `struct perf_event_mmap_page`) and shown
by the eleventh run: after `size` (at 72, which is 96) come `time_cycles`, `time_mask` and a
block `__reserved[116 * 8]`; at **1024** lies `data_head`, then `data_tail` (1032),
`data_offset` (1040) and `data_size` (1048). `version` and `compat_version` are 0 on the
page. A reader that takes the offsets of an older kernel reads `time_cycles` for the head and
a zero of the reserved block for the size, and sees no record: which is what made three runs
of 2026-12-05 say "no cred was named".

A tracepoint event of perf records for root. Eleventh run: `perf_event_open()` of
`PERF_TYPE_TRACEPOINT` on 318 for the calling thread (`pid` 0, `cpu` -1), `PERF_SAMPLE_TID |
PERF_SAMPLE_RAW`, `sample_period` 1, a ring of 8 pages mapped, `PERF_EVENT_IOC_ENABLE`, a
`capset()`, `PERF_EVENT_IOC_DISABLE`: `read()` of the event counted 2 hits; the same count
with the event enabled at its opening, and with an event for every task on one cpu (`pid` -1).
The system's own tool records on the same tracepoint: `simpleperf record -e
kmem:kmem_cache_alloc -- /system/bin/toybox --version` took 1426 samples, all in
`__traceiter_kmem_cache_alloc` (and took 19 s of the run). The trace of tracefs under a
filter on the reader's pid, around its `capset()`, showed one line of the allocator whose
`bytes_req` was not 184: what the two allocations are is for the next run to print.

Also from the eleventh run: `setpriority(-20)` is granted to root, and with it a round of the
exploit took 1.4 s (fork 237 ms, 800 timers made in 28 ms and 1010 deleted in 30 ms, a lock
of 16384 mappings 136 ms, a flush 15 ms, a reap 570 ms) once the device was quiet. At the
start of the run 50 s passed between two consecutive lines of the probe.

## `kmalloc` is 319, and a ring of perf may be read while it is written

Shown by runs 13 to 15 of 2026-12-05, development runs as root.

- `events/kmem/kmalloc/id` is `319` on three boots, next to `kmem_cache_alloc`'s 318: the
  trace events of one file are numbered in the order in which `include/trace/events/kmem.h`
  defines them (`kmem_cache_alloc`, then `kmalloc`, then `kfree`). Its record has no
  `accounted` field: `call_site` 8, `ptr` 16, `bytes_req` 24, `bytes_alloc` 32, `gfp_flags`
  40, `node` 48: 52 bytes raw, where `kmem_cache_alloc` has 60.
- A tracepoint event says only what the thread it is open on allocates. Opened by a thread on
  itself (`pid` 0) it records that thread's `kmem_cache_alloc`s; opened by the main thread on
  another thread of the same process (`pid` that thread's tid) it records that thread's
  `kmalloc`s. An option made with `setsockopt(IPV6_RTHDR)` of 184 bytes is a `kmalloc` of 248
  bytes in a slot of 256.
- The ring can be read while the kernel writes it: `data_head` read, the records walked up to
  it, `data_tail` advanced. Eight rings of eight pages, read every 2 ms while eight threads
  made their options, lost no record in 20 rounds.
- A record may run from the last page of a ring back to its first: `__perf_output_begin` in
  `kernel/events/ring_buffer.c` starts a record wherever the head is, modulo the pages of the
  ring, and nothing pads the end. Shown by the twentieth run: a reader that took a record's
  bytes in one line faulted at the first address past the ring when such a record came.
- Root reads `events/kmem/*/id`. A number read nowhere else can be checked by asking: an event
  of that number on the calling thread, one option made there and then, and a sample of 248
  bytes in the ring says the number is `kmalloc`'s.
- At the end of each grace period the `rcuop` kthreads of the device free hundreds of pages
  of order 1 besides those of whatever asked for the grace period: `rcuop/6` freed 460 to 526
  in each of the 20 rounds of the fifteenth run, and others 1 to 74. What was freed last is
  taken first on the cpu that freed it, so a page given back with them lies under those.
- `ppoll()` in this kernel does not write the remaining time back to the `struct timespec` it
  is given (`fs/select.c`, `SYSCALL_DEFINE5(ppoll)`): the time is used as it is, and the next
  call waits as long again. Whether an app may read anything under `/sys/kernel/tracing` has
  not been shown yet.

## The lists of a cache of 256-byte objects, as root reads them

Read in `mm/slub.c` of this tree, and shown by run 23 (as root).

- A cpu's partial list of a cache of 256-byte objects holds four slabs: `set_cpu_partial()`
  gives such a cache 52 objects, and `cpu_partial_slabs` is that doubled over the 32 objects
  of a slab. A full slab that loses an object is frozen on the freeing cpu's partial list
  (`put_cpu_partial()`); when a fifth comes, the four before it are handed to the node's
  partial list (`__put_partials()`). A slab that becomes empty on the node's list is discarded
  only while the node keeps five partial slabs (`min_partial`); an empty slab frozen on a
  cpu's own list stays there until that list is handed over.
- `/sys/kernel/slab/<cache>/` is read by root: `partial` (slabs on the node's partial list),
  `cpu_slabs` (on the cpus' own lists), `slabs`, `objects`, `objects_partial`, `min_partial`.
  `posix_timers_cache` in one round: node partial 16, cpu partial 11, slabs 27, objects 426,
  in partial slabs 74, min partial 5.
