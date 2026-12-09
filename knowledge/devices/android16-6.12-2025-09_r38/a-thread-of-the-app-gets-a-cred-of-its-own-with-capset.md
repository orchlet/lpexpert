# A thread of the app gets a cred of its own with capset()

A thread of an app has no capability. Two calls were made by such a thread, each in the
window of an event of perf on the tracepoint `kmem_cache_alloc` (318) opened for that thread
alone (the-allocator-s-tracepoints-through-perf.md), so that the records hold what the call
of that thread allocated.

- **`capset()` with the sets the thread already has answers 0 and commits a cred of the
  thread.** The sets were had with `capget()` first, which reads them and allocates nothing.
  The event holds one record of an object of 184 bytes for the call, and the address in the
  record is the cred of the thread. Both calls are within the filter of seccomp of the app: a
  child of the app that made them ended with 0, and threads of the app that made them were
  not killed.
- **The cred is the thread's own, not its group's.** What was later written into it was seen
  in the thread and not in the leader of its group.
- **The lines of `/proc/self/status` are the leader's.** For a thread whose cred differs
  from the leader's, `/proc/self/status` read the leader's (`Uid: 10116 10116 10116 10116`,
  `CapEff: 0000000000000000` for an app), and `/proc/self/task/<tid>/status` the thread's
  own (`Uid: 10116 10116 10116 0` once the fsuid of that thread was 0). Both files are
  readable by the app. The fourth number of `Uid:` is the fsuid; `CapEff` there is the set of
  capabilities in effect for that thread.
- **`prctl(PR_SET_SECUREBITS, 0x100)` answers -1 and makes no cred.** The event holds no
  record of an object of 184 bytes for it. Read in the code, `security/commoncap.c`:
  `cap_task_prctl()` asks `capable(CAP_SETPCAP)` at line 1239 and comes to `prepare_creds()`
  at line 1244 only after that.
