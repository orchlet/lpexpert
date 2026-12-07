# A single forked process takes the context of the shell domain when the policy is permissive

Measured from the uid of an app, with the enforcing byte cleared and the policy loaded.

- A process forked from one that has threads is single-threaded; `selinux_lsm_setattr()`
  then asks for `setcurrent` and `dyntransition` and, a process of several threads would be
  asked in addition for a bounded transition. It opens `/proc/self/attr/current` for writing
  and gives `u:r:shell:s0` (12 bytes) to one `write()`: the call returns 12, and
  `/proc/self/attr/current` reads `u:r:shell:s0` afterwards.
- The context is still checked against the policy (`security_context_to_sid()`): the same
  string cut to 11 bytes, `u:r:shell:s`, answered `EINVAL` and changed nothing.
- Nothing else of the process changed: its uid stays that of the app (no call touched it).
- In that context the process read a file of the type that the domain of an app may not
  read and `shell` may, under `/data/local/tmp/`; the file belongs to the app's uid, so the
  check of the owner passed too.
- With the enforcing byte still set the same `perf_event_open` is refused and the device
  audits at `permissive=0`; the write of the context was made only with it cleared, so
  whether the policy allows it to the domain of an app was not read from a denial in the
  log (the audit is rate limited there).
