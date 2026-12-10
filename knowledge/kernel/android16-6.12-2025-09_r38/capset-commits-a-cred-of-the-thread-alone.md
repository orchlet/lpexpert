# capset() commits a cred of the thread alone, with the sets it already has

What the kernel does when a thread calls `capset()` with the sets it already has (a cred of 184
bytes is committed, the thread's own and not its group's), what the two files of status of procfs
print for a thread whose cred differs from its leader's, and why `prctl(PR_SET_SECUREBITS)` makes no
cred: `cap_task_prctl()` asks `capable(CAP_SETPCAP)` before it comes to `prepare_creds()`. That the
calls are within the filter of seccomp of the app, and that both files of status are readable by the
app, are the image's ("The filter of seccomp of an app on this image: what ends the process and what
is let through", "What an app may read and open on this image while the policy enforces, and what is
refused to it with errno 13").

A thread of an app has no capability. Two calls were made by such a thread, each in the
window of an event of perf on the tracepoint `kmem_cache_alloc` (318) opened for that thread
alone ("The kernel's own tracepoints, through perf"), so that the records hold what the call
of that thread allocated.

- **`capset()` with the sets the thread already has answers 0 and commits a cred of the
  thread.** The sets were had with `capget()` first, which reads them and allocates nothing.
  The event holds one record of an object of 184 bytes for the call, and the address in the
  record is the cred of the thread.
- **The cred is the thread's own, not its group's.** What was later written into it was seen
  in the thread and not in the leader of its group.
- **The lines of `/proc/self/status` are the leader's.** For a thread whose cred differs
  from the leader's, `/proc/self/status` read the leader's (`Uid: 10116 10116 10116 10116`,
  `CapEff: 0000000000000000` for an app), and `/proc/self/task/<tid>/status` the thread's
  own (`Uid: 10116 10116 10116 0` once the fsuid of that thread was 0). The fourth number of
  `Uid:` is the fsuid; `CapEff` there is the set of capabilities in effect for that thread.
- **`prctl(PR_SET_SECUREBITS, 0x100)` answers -1 and makes no cred.** The event holds no
  record of an object of 184 bytes for it. Read in the code, `security/commoncap.c`:
  `cap_task_prctl()` asks `capable(CAP_SETPCAP)` at line 1239 and comes to `prepare_creds()`
  at line 1244 only after that.
