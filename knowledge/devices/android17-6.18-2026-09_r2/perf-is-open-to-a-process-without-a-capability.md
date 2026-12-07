# perf is open to a process without a capability: SELinux alone keeps it from an app

`/proc/sys/kernel/perf_event_paranoid` reads **-1** on this device, and the app may read the file, as
the app. At -1 the kernel lets a process without CAP_PERFMON have kernel samples and raw tracepoints
(`perf_allow_kernel` refuses above 1, `perf_allow_tracepoint` above -1: kernel/events/core.c,
kernel/trace/trace_event_perf.c).

What stands between the app and it is SELinux, in two checks of the class `perf_event`:
`open`, asked of every event, and `kernel`, asked of an event that does not have
`exclude_kernel` (the second half of `perf_allow_kernel`). `perf_event_open` of a software
event with `exclude_kernel` answered `EACCES` to the app while SELinux enforced, and the
process went on: the filter of seccomp of the app lets the call through. The shell
user passes `open` (a dummy event opened) and is refused `kernel` for a tracepoint
event without the flag: `avc: denied { kernel } ... tclass=perf_event
permissive=0`. A tracepoint event with `exclude_kernel` is not shown on the device;
read in the source instead: with the flag on no tracepoint of the kernel reaches the ring
(`perf_tp_event_match` answers 0 for a record taken in kernel mode: kernel/events/core.c). So
a tracepoint event cannot avoid the check of `kernel`: for the shell user that is the end
while the policy enforces, and root is the user for a development run (the shell user is
root for the asking on this image).
Once the device is permissive both checks pass for the app: a process of the app attached an event to
tracepoint number 314, and the kernel log shows the check passed although the flag was off: `avc:
denied { open } ... tclass=perf_event permissive=1`.

Also as the app:

- `prctl(PR_SET_SECUREBITS)` with the bits the thread already has is in the filter: a child
  that calls it ends with status 0. **It does not give the thread a cred of its own.** To the
  app the call is refused (`EPERM`: a caller without CAP_SETPCAP may not set a value that
  does not change, cap_task_prctl), and the child ends with status 0 because it did not look
  at the return. A bit that turns commits a cred of the thread's own: see
  a-cred-of-its-own-needs-a-change-of-securebits.md.
- The directory of the app (`/data/user/0/io.lpexpert.runner/files`) has mode 777 and is
  owned by the app (uid 10xxx), and `stat` of a file of root in it works.
- A file of root in that directory is labeled `u:object_r:app_data_file:s0:c124,c256,c512,c768`,
  the context of the app itself, and `getxattr(security.selinux)` on it works for the app.
- `FS_IOC_GET_ENCRYPTION_POLICY` on the directory of the app answers errno 13 while the device
  enforces.
- `/proc/sys/kernel/hung_task_check_interval_secs` and `/proc/sys/kernel/hung_task_timeout_secs`
  answer `Permission denied` to the app while the device enforces; the first reads 0 for the
  app once the device is permissive.
- `/proc/sys/kernel/unprivileged_bpf_disabled` is not readable by the app.
- An `open` that the policy refuses leaves four audit records in the kernel log each time, and
  the kernel prints `audit: rate limit exceeded` about once a second while such opens repeat.

## As the shell user (development only)

- tracefs is read by the shell user: `/sys/kernel/tracing/events/kmem/kmem_cache_alloc/id`
  is **314**, `events/kmem/kmalloc/id` is **315** on this boot.
- The record of `kmem_cache_alloc`, from its format file: `call_site` at 8, `ptr` at 16,
  `__data_loc char[] name` at 24 (the lower 16 bits are the offset of the name in the record, the upper
  16 its length with the final zero), `bytes_req` at 32, `bytes_alloc` at 40, `gfp_flags` at
  48, `node` at 56, `accounted` at 60. The record of `kmalloc` has `bytes_req` at 24,
  `bytes_alloc` at 32, `gfp_flags` at 40, `node` at 48 (60 bytes).
- `/system/xbin/su` is mode 4750, root:shell. An app is in neither class that may execute
  it: with the device permissive or not, `su` is no way to root for the app.
- A file of root under `/data/local/tmp` of mode 644 and type `trace_data_file` (32 bytes) is readable
  by owner only in the policy.
- The shell user may not `stat` the directory of an app or a file of root in it: Permission denied.

## As the shell user and as root (development only)

- The shell user executes a program as root with `/system/xbin/su 0 <program> <arg>`: the shell user is
  root for the asking on this image.
- As root, `perf_event_open` takes **1243 numbers of tracepoints, from 5 to 1394**. 41 of
  them reported something made in one thread by a `prctl`, a `fork` and a `setsockopt`.
- **Each number costs about 80 ms**: 1243 numbers in 101.7 s. A search that does not know
  the number is to start near it, and is to expect a grace period per number.
- A file of root in the directory of the app (`/data/user/0/io.lpexpert.runner/files`) is mode **600**,
  root:root, 32 bytes; the directory of the app is mode 777, owned by the app. Whether a thread
  may search that directory decides whether it reaches the file at all.

## As root (development only): the record of kmem_cache_alloc as the ring gives it

The first record of number 314 for one `prctl(PR_SET_SECUREBITS)`, 76 bytes:
`3a 01 00 01 97 13 00 00 | 4c a4 c7 95 ea ff ff ff | c0 53 f8 6b 80 ff ff ff | 3d 00 05 00 |
00 00 00 00 | b8 00 00 00 00 00 00 00 | c0 00 00 00 00 00 00 00 | c0 0c 00 00 00 00 00 ff |
ff ff ff ff | 01 | 63 72 65 64 00 00 ...`

- After the eight bytes of the trace entry: `call_site`, `ptr`, then at 24 the `__data_loc`
  of the name: 0x0005003d. **The lower 16 bits are the offset, 61**, right after the flag;
  **the upper 16 are the length with the final zero, 5**.
- **The cache of a cred is named `cred`** (the record ends in `63 72 65 64 00`). `cred_jar`
  is the name of the variable, not of the cache.
- `bytes_req` 184, `bytes_alloc` 192, `node` -1. The address is the cred the thread keeps:
  that call is the first allocation of the cache in the thread.
- The record of `kmalloc` (315) is 60 bytes: `call_site` at 8, `ptr` at 16, `bytes_req` at
  24, `bytes_alloc` at 32, `gfp_flags` at 40, `node` at 48, four zero bytes.
- A sample in the ring is: header of 8 bytes, pid (4), tid (4), the size of the record (4),
  the record.
- On one boot: 1343 numbers taken, from 5 to 1394; `raw_syscalls/sys_enter` (24) and
  `sys_exit` (25) exist; the tracepoints of the allocator are 314 to 320.
