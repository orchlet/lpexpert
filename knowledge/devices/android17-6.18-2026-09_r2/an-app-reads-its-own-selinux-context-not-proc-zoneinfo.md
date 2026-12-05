# An app reads its own SELinux context, not /proc/zoneinfo

Two things tried by the exploit as an untrusted app (uid 10124, untrusted_app_34) in run
24, printed at its start.

## /proc/self/attr/current: readable, no audit record

`open("/proc/self/attr/current")` and `pread()` on it succeed and give
`u:r:untrusted_app_34:s0:c124,c256,c512,c768`. The read was repeated every round (156
rounds): the kernel log of the whole run held no audit record from it. Opening the
escaped token instead costs two audit records (about 970 bytes) per denied open.

What it is good for: once selinux_state is zeroed (the stage-0 unlink) no policy is
loaded, and security_sid_to_context_core() (security/selinux/ss/services.c:1372) returns
EINVAL for any sid beyond the initial ones; selinux_lsm_getattr() (hooks.c:6588) passes
that on. So "own context cannot be read any more" is a quiet detector for the zero.
Not exercised with the zero yet: run 24 had no win.

## /proc/zoneinfo: not readable

`open("/proc/zoneinfo")` failed, so the per-cpu page counts could not be printed. The
per-cpu lists were left to inference (see a-freed-page-is-only-reachable-on-the-cpu-it-was-freed-on).

## Other numbers from run 24

- 156 rounds in 168 s, 1,681,470 deletes, no win: the kernel log of the run is the
  whole log of the run and holds no warning, so that is certain. One win in 3.8M
  deletes with runs 23 and 24 together.
- Creating and arming took about 480 ms per round while the helper exec-ed through it
  (315 us per timer); with the helper idle (run 23) it took 200 ms for 2040 timers.
  timer_settime() and the exec take the helper's sighand lock.
