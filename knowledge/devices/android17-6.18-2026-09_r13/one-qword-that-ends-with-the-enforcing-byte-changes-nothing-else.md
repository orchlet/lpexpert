# One store of zero clears only the enforcing byte of `selinux_state`

`selinux_state` is at `_text + 0x29e9678`: byte 0 is `enforcing`, byte 1 `initialized`. The
7 bytes before it are the upper 3 bytes of the 4-byte spinlock
`avc_latest_notif_update.notif_lock` (`_text + 0x29e9670`, zero while it is not held) and 4
bytes of padding. So a qword that ends with byte 0 changes `enforcing` and nothing that
matters: `initialized` stays 1 and the policy stays loaded. In the linear map of this lab
the address is `PAGE_OFFSET + 0x200000 + 0x29e9678` (see *How this kernel is built and where
it lies in memory*).

- **With only `enforcing` at 0**, `/sys/fs/selinux/enforce` reads `0`, and a write of `1` into
  the file puts it back; the log then has `enforcing=1 old_enforcing=0`.
- **The policy is still loaded.** Decisions are audited and allowed, not skipped: a write of
  a context to `/proc/self/attr/current` is still checked for validity, and a string that is
  not a context of the policy (`EINVAL`, for one cut short by a byte) changes nothing.
- **What the domain of an app may not is then open to it.** A process of the app still in
  `u:r:untrusted_app_34` opened a file under `/data/local/tmp/lpx/` that belongs to the uid
  of the app and is of a type that domain may not read. `perf_event_open` of a tracepoint
  event, refused with EACCES while the device enforces (`avc: denied { open } ...
  tclass=perf_event permissive=0`), is let through (`{ open }`, `{ kernel }` and
  `{ tracepoint }` with `permissive=1`). A program of the app went on to the end of its work
  and exited with the status 0; the framework stayed up.
- A store that also cleared `initialized` is the other case, described in *What the app, the
  shell user and root may do on this device*: everything is allowed and things break.
