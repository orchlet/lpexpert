# One store of zero clears only the enforcing byte of `selinux_state`

What the kernel of android17-6.18-2026-09_r13 has in `selinux_state` and what it does with a store
of zero on it: the offset of the enforcing byte and what lies beside it, what still holds with only
`enforcing` at 0 (the policy is loaded, decisions are audited, a context is still checked), and the
other case, a store that also clears `initialized`. The address in the linear map of the lab, the
files under `/data/local/tmp/lpx/`, what the app and root then may do and what breaks in the image
are what the machine and the image fix ("Where the kernel image lies in the snapshot, the slide at
every boot, and what the snapshot holds", "The files the harness plants, and the modes it meets at
the start of the app", "A process of the app once the policy is permissive, and once the policy is
unloaded", "The shell user and root on this image").

`selinux_state` is at `_text + 0x29e9678`: byte 0 is `enforcing`, byte 1 `initialized`. The
7 bytes before it are the upper 3 bytes of the 4-byte spinlock
`avc_latest_notif_update.notif_lock` (`_text + 0x29e9670`, zero while it is not held) and 4
bytes of padding. So a qword that ends with byte 0 changes `enforcing` and nothing that
matters: `initialized` stays 1 and the policy stays loaded.

- **With only `enforcing` at 0**, `/sys/fs/selinux/enforce` reads `0`, and a write of `1` into
  the file puts it back; the log then has `enforcing=1 old_enforcing=0`.
- **The policy is still loaded.** Decisions are audited and allowed, not skipped: a write of
  a context to `/proc/self/attr/current` is still checked for validity, and a string that is
  not a context of the policy (`EINVAL`, for one cut short by a byte) changes nothing.

- A store that also cleared `initialized` is the other case: everything is allowed and things
  break.

## SELinux

- With the first qword of `selinux_state` zeroed (`enforcing` and `initialized`), the kernel
  allows everything from then on, for the whole kernel: the app, with its own uid and its own
  context, read a file under `/data/local/tmp/lpx/`, and `/proc/self/attr/current` then
  answers `Invalid argument` for a context of the policy. A task whose cred is `init_cred`
  reads a file of root as uid 0 (its euid and fsuid are 0).
- With `selinux_state` zeroed, a task that is root may write its own `/proc/self/attr/current`:
  any name is taken, and the file then reads `kernel`. The zero is not free for the image:
  `init` could not restart `vendor.ril-daemon` (`Could not get security context`) and binder
  answered `failed to get security context` to other processes.
