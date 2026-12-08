# Where the image lies on android16-6.12-2025-09_r39, and what root reads there

Measured as root, from a development run as the shell user.

## The image is 2 MiB above the start of RAM

`/proc/iomem` as root: `Kernel code` is `40210000-421dffff`, `System RAM` is
`40000000-13fffffff` (4 GiB and a little more, one machine of 8 cpus). The code begins
0x10000 after `_text`, so the image lies at physical `0x40200000`, as the document of r40 says:

    alias(symbol) = 0xffffff8000000000 + 0x200000 + (symbol - 0xffffffc080000000)

It is the same number as r40's and not the 32 MiB of the android17 image. A write through
the alias lands in the image, as the kernel's log shows when a byte it reads is changed.

## The slide of the image is the same at every boot, and is not in the alias

Seven boots of this snapshot ended in a kernel panic, and each printed `Kernel Offset:
0x1e7da00000 from 0xffffffc080000000` and `PHYS_OFFSET: 0x40000000`. (A reading of
`0x1118c00000` stood here before; none of the seven printed it.) The alias above is made of
the start of RAM and of the image's place in it, not of the slide: a device whose slide
differed from boot to boot would have the same alias. The slide is read only in a report of
the kernel, which an app cannot read, and is no way past KASLR for an exploit.

## Becoming root from a development run

`/system/xbin/su` exists on this image and the domain `shell` may run it. A program run as
the shell user that executes `/system/xbin/su 0 <its own path, from readlink /proc/self/exe> dev`
runs on as root in `u:r:su:s0`, without a seccomp filter (`Seccomp: 0`). Root there reads
`/proc/iomem`, `/proc/slabinfo`, `/proc/buddyinfo`, `/proc/cmdline`, and `perf_event_paranoid`,
which is -1.

## The caches at rest

`/proc/slabinfo` as root, before anything was made: `posix_timers_cache` 160 active of 160 (5
slabs, all full, nothing free), `kmalloc-256` 2691 of 2752 (61 free in 86 slabs),
`kmalloc-cg-256` 256 of 256, `skbuff_head_cache` 832 of 864, `filp` 13767 of 13888. All five
have 256-byte objects, 32 to a slab of 2 pages.

`/proc/buddyinfo`: zone DMA32 has 36 free blocks of order 1, zone Normal 130.

## Costs, which move from one boot to the next

Measured as root. The program starts on the snapshot at about 355 s of the kernel's clock.

- `socket(AF_INET6, SOCK_DGRAM)`: 98 us on one boot, 199 us on another (31000 sockets: 3.0 s and
  6.2 s); 87 us on a third (31500 sockets: 2.7 s) and 390 us on a fourth (31500: 12.3 s), with
  five threads making them.
- `mmap()` of a file page with `MAP_FIXED`: 200 us (16384 of them: 2.4 to 3.3 s).
- `setsockopt(IPV6_RTHDR)`: 26 us on one boot, 50 us on another, 185 us with 2560 of them
  made by five threads (72 us).
- A fork of a process with 16384 mappings: 218 to 1791 ms. The exit of a process that held
  16384 mappings while another thread ran a `mprotect()` over them: 0.05 to 4 s. One
  `mprotect()` over the 16384 mappings: 136 ms to 2.8 s.
- With a thread to itself on a cpu: a timer created and deleted 26 to 36 us on cpus 1 to 7
  (172 us on cpu 0 for its first 24 calls), 800 of them 22 ms and 1010 deletes
  38 ms; 31200 sockets by eight threads, one a cpu, 2.65 s (85 us each: no faster than five
  threads on one cpu); 4096 options by eight threads 468 ms; 800 timers made in 28 ms and
  1010 deleted in 30 ms once the device is quiet.
- A process of the shell user has `Cpus_allowed_list 0-7` and its cgroups at the root of `cpuset`
  and `cpu`, scheduler 0, nice 0. `sched_setaffinity` lands where it asks, checked with
  `getcpu`.
- Nothing is known of the speeds of the cpus against each other: the first 24 calls of a timer
  made and deleted cost 172 to 252 us against 20 to 36 us for the next 168, all on one and
  the same cpu.
- **The first seconds after the app starts are slow, in wall time.** `sched_setaffinity` to each cpu in
  turn with 24 timer pairs on each (192 calls, 5 ms of cpu time) took 27 s;
  `/proc/vmstat` counted 35510 pages freed a second in the first 100 ms. By the seventh second
  a timer cost 27 us and a fork 218 ms. The test bed's own document ("What the test bed gives
  away, and how fast it runs", under the r40 release) tells the rest: a second on a virtual cpu
  sees hundreds of stops, and a wake of another cpu costs 334 us. At the start of the app the
  probe printed two consecutive lines 50 s apart.
- `setpriority(-20)` is granted to root.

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
- The comm at the head of a line is looked up when the line is printed, by the pid of the event,
  and is not saved with the event: a task that exec'd after the event is named by its new name,
  and a task that died before its exec went through by the name it had.
- A probe is refused with `Invalid argument` at an instruction that follows a `brk` in a
  function; a probe at the entry of the function is taken.

## The allocator's tracepoint, as root reads it

`events/kmem/kmem_cache_alloc/id` is `318` in three boots. Its record has no name of the cache
in this tree: `call_site` at 8, `ptr` at 16, `bytes_req` at 24, `bytes_alloc` at 32,
`gfp_flags` at 40, `node` at 48, `accounted` at 52: 56 bytes in all. `bytes_req` is the size
of the object of the cache and `bytes_alloc` the size of its slot. `/proc/slabinfo`: `cred`
has objects of 192 bytes, 21 to a slab of one page, and `sizeof(struct cred)` is 184.

A record of perf begins with a header of eight bytes (type, misc, the size of the record),
then, with `PERF_SAMPLE_TID | PERF_SAMPLE_RAW`, the pid, the tid, the size of the raw record,
and the record.

## The first page of a ring of perf has its control at 1 KiB in this kernel

Read in the tree (`include/uapi/linux/perf_event.h`, `struct perf_event_mmap_page`) and shown
on the device: after `size` (at 72, which is 96) come `time_cycles`, `time_mask` and a
block `__reserved[116 * 8]`; at **1024** lies `data_head`, then `data_tail` (1032),
`data_offset` (1040) and `data_size` (1048). `version` and `compat_version` are 0 on the
page. A reader that takes the offsets of an older kernel reads `time_cycles` for the head and
a zero of the reserved block for the size, and sees no record.

A tracepoint event of perf records for root: `perf_event_open()` of
`PERF_TYPE_TRACEPOINT` on 318 for the calling thread (`pid` 0, `cpu` -1), `PERF_SAMPLE_TID |
PERF_SAMPLE_RAW`, `sample_period` 1, a ring of 8 pages mapped, `PERF_EVENT_IOC_ENABLE`, a
`capset()`, `PERF_EVENT_IOC_DISABLE`: `read()` of the event counted 2 hits; the same count
with the event enabled at its opening, and with an event for every task on one cpu (`pid` -1).
The system's own tool records on the same tracepoint: `simpleperf record -e
kmem:kmem_cache_alloc -- /system/bin/toybox --version` took 1426 samples, all in
`__traceiter_kmem_cache_alloc` (and took 19 s). The trace of tracefs under a
filter on the caller's pid, around its `capset()`, showed one line of the allocator whose
`bytes_req` was not 184.

## `kmalloc` is 319

- `events/kmem/kmalloc/id` is `319` on three boots, next to `kmem_cache_alloc`'s 318: the
  trace events of one file are numbered in the order in which `include/trace/events/kmem.h`
  defines them (`kmem_cache_alloc`, then `kmalloc`, then `kfree`). Its record has no
  `accounted` field: `call_site` 8, `ptr` 16, `bytes_req` 24, `bytes_alloc` 32, `gfp_flags`
  40, `node` 48: 52 bytes raw, where `kmem_cache_alloc` has 60.
- A tracepoint event says only what the thread it is open on allocates: opened by a thread on
  itself (`pid` 0) it records that thread's allocations, opened by another thread on this
  thread's tid it records this thread's.
- A record may run from the last page of a ring back to its first: `__perf_output_begin` in
  `kernel/events/ring_buffer.c` starts a record wherever the head is, modulo the pages of the
  ring, and nothing pads the end. A reader that takes a record's bytes in one line faults at
  the first address past the ring when such a record comes.
- Root reads `events/kmem/*/id`. A number read nowhere else can be checked by asking: an event
  of that number on the calling thread, one allocation made there and then, and its size in
  the ring says whose number it is.
- `ppoll()` in this kernel does not write the remaining time back to the `struct timespec` it
  is given (`fs/select.c`, `SYSCALL_DEFINE5(ppoll)`): the time is used as it is, and the next
  call waits as long again.
- Memory that a socket option is made of comes through `__kmalloc()` (`sock_kmalloc()` in
  `net/core/sock.c`), so it is on 319 and never on 318. Measured as root: an event of 319
  open on a thread that made 160 routing-header options of 192 bytes with
  `setsockopt(IPV6_RTHDR)` saw 480 records, 160 of them with `bytes_req` 256 and
  `bytes_alloc` 256. An event of 319 on each of eight threads, one a cpu, told after the fact
  which thread's option covered an address read from a record of 318, or that none did.
- The pointer that links the free objects of a cache lies in the middle of the object here.
  Read in `mm/slub.c` (`calculate_sizes()`: with neither a constructor nor
  `SLAB_TYPESAFE_BY_RCU`/`SLAB_POISON`, the offset is `object_size / 2` rounded down), and
  shown when the timer queue of a dead task was walked through an object of
  `posix_timers_cache` (256 bytes) that was still free: the address of the fault was the
  qword at offset 128 of the object, and it was not an address of the kernel (the pointer is
  stored encoded, and it read differently in two boots). So the second half of a free object
  of such a cache is not zero, and its qwords are not what a zeroed object would have.
