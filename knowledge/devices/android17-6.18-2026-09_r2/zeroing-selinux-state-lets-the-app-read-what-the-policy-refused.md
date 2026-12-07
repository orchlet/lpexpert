# Zeroing the enforcing byte of `selinux_state` lets the app read what the policy refused it

With the enforcing byte of `selinux_state` (the first byte of it, in `.bss` of the kernel
image) cleared, and the byte after it (`initialized`) left as it is:

- `open()` of a file of type `trace_data_file` under `/data/local/tmp`, readable by its owner in
  the policy, from `untrusted_app` succeeds at once. The kernel's log says `avc: denied { open }
  ... permissive=1 ... success=yes` for it.
- The app's process keeps working (fork, execve, timers) for at least 90 s afterwards, and a
  program of the app prints every periodic line to the end of its run and ends with its exit
  status.
- Services that ask for a peer's or an inode's context keep working: with `initialized` set the
  policy stays loaded, and binder goes on. Cleared together with `enforcing`, the policy is
  unloaded and the system goes down 10 to 40 s later
  (an-unloaded-selinux-policy-takes-the-framework-and-the-run-down.md).
