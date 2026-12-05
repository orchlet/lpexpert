# perf is open to a process without a capability: SELinux alone keeps it from an app

`/proc/sys/kernel/perf_event_paranoid` reads **-1** on this device, and the app may read the
file (run 33, as the app, first lines of the run). At -1 the kernel lets a process without
CAP_PERFMON have kernel samples and raw tracepoints (`perf_allow_kernel` refuses above 1,
`perf_allow_tracepoint` above -1: kernel/events/core.c, kernel/trace/trace_event_perf.c).

What stands between the app and it is SELinux, in two checks of the class `perf_event`:
`open`, asked of every event, and `kernel`, asked of an event that does not have
`exclude_kernel` (the second half of `perf_allow_kernel`). `perf_event_open` of a software
event with `exclude_kernel` answered `EACCES` to the app while SELinux enforced, and the
process went on (run 33): the filter of seccomp of the app lets the call through. The shell
user passes `open` (a dummy event opened, run 34) and is refused `kernel` for a tracepoint
event without the flag: `avc: denied { kernel } for comm="exploit" ... tclass=perf_event
permissive=0` (run 34). A tracepoint event with `exclude_kernel` is not shown by a run yet;
read in the source instead: with the flag on no tracepoint of the kernel reaches the ring
(`perf_tp_event_match` answers 0 for a record taken in kernel mode: kernel/events/core.c). So
a tracepoint event cannot avoid the check of `kernel`: for the shell user that is the end
while the policy enforces, and root is the user for a development run (the shell user is
root for the asking on this image).
Once the device is permissive both checks pass for the app (run 39, below).

Also from run 33, as the app:

- `prctl(PR_SET_SECUREBITS)` with the bits the thread already has is in the filter: a child
  that calls it ends with status 0. **It does not give the thread a cred of its own.** To the
  app the call is refused (`EPERM`: a caller without CAP_SETPCAP may not set a value that
  does not change, cap_task_prctl), and the child ends with status 0 because it did not look
  at the return. A bit that turns commits a cred of the thread's own: see
  a-cred-of-its-own-needs-a-change-of-securebits.md (runs 55 to 62).
- The directory of the app (`/data/user/0/io.lpexpert.runner/files`) has mode 777 and is
  owned by the app (uid 10xxx), and `stat` of the root token through it works.
- `/proc/sys/kernel/unprivileged_bpf_disabled` is not readable by the app.
- The app spent 134 rounds and 1,927,800 deletes without a win: a win is had in fewer than
  four runs in ten (four in the eleven runs 23 to 33).

## Run 34, as the shell user (development only)

- tracefs is read by the shell user: `/sys/kernel/tracing/events/kmem/kmem_cache_alloc/id`
  is **314**, `events/kmem/kmalloc/id` is **315** on this boot.
- The record of `kmem_cache_alloc`, from its format file: `call_site` at 8, `ptr` at 16,
  `__data_loc char[] name` at 24 (the offset of the name in the record in its upper 16
  bits, its length in the lower; run 36 shows it is the other way round), `bytes_req` at
  32, `bytes_alloc` at 40, `gfp_flags` at
  48, `node` at 56, `accounted` at 60. The record of `kmalloc` has `bytes_req` at 24,
  `bytes_alloc` at 32, `gfp_flags` at 40, `node` at 48 (60 bytes: run 36).
- `/system/xbin/su` is mode 4750, root:shell. An app is in neither class that may execute
  it: with the device permissive or not, `su` is no way to root for the app.
- `/data/local/tmp/lpx/escaped-token`: mode 644, root:root, 32 bytes (readable by owner
  only in the policy, which is what makes it the proof of leaving the domain).
- The shell user may not `stat` the app's directory or the root token: Permission denied.

## Run 35, as the shell user and as root (development only)

- The exploit, run as the shell user, executed itself with `/system/xbin/su 0 <self> <arg>`
  and ran on as root: the shell user is root for the asking on this image.
- As root, `perf_event_open` takes **1243 numbers of tracepoints, from 5 to 1394**. 41 of
  them reported something made in one thread by a `prctl`, a `fork` and a `setsockopt`.
- **Each number costs about 80 ms**: 1243 numbers in 101.7 s. A search that does not know
  the number is to start near it, and is to expect a grace period per number.
- The root token (`/data/user/0/io.lpexpert.runner/files/root-token`) is mode **600**,
  root:root, 32 bytes; the directory of the app is mode 777, owned by the app. A thread
  whose fsuid is 0 reads the token through the directory fd of the app: nothing else is
  needed. Shown by runs 55, 59 and 62 (as the app), by a thread whose fsuid and fsgid a
  second win had zeroed.
- That run found no cred, by two faults of the exploit (a range of numbers skipped by its
  walk, and the `__data_loc` of a record read the wrong way round): it shows that samples
  reach the ring, not yet that the record is read right.

## Run 36, as root (development only): the record of kmem_cache_alloc as the ring gives it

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
- In this boot: 1343 numbers taken, from 5 to 1394; `raw_syscalls/sys_enter` (24) and
  `sys_exit` (25) exist; the tracepoints of the allocator are 314 to 320.

## Run 39, as the app: after a win the tracepoints name the cred

- The device was permissive from a win at t=162.5 s. The token reader, a process of the
  app, attached an event to tracepoint number 314 and had the address of its cred **2.8 s**
  after it was asked: "token reader: the tracepoints name its cred (number 314) after
  2.8s". The kernel log shows the check passed although the flag was off: `avc: denied {
  open } for comm="" ... tclass=perf_event permissive=1`.
- The win came late in the run (162.5 s of about 176 s): no time was left for a second one.
