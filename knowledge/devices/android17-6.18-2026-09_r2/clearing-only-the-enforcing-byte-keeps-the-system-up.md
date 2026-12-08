# Clearing only the enforcing byte keeps the system up

In the image of this kernel `selinux_state` is preceded by a spinlock
(`avc_latest_notif_update.notif_lock`, a static `DEFINE_SPINLOCK`) and four bytes of padding,
and its first two bytes are `enforcing` and `initialized`.

- With `enforcing` cleared and `initialized` left set, the policy stays loaded, binder keeps
  working, and the app reads what the policy refused it. The kernel log then has `avc: denied {
  open } for comm="..." path="..." ... tclass=file permissive=1` and `syscall=56 success=yes`
  for the open. A program of the app printed every periodic line to the end of its run and
  ended with exit status 0.
- With `enforcing` and `initialized` cleared together the policy is unloaded: the framework and
  the output of the program are lost 10 to 40 s after the write
  (an-unloaded-selinux-policy-takes-the-framework-and-the-run-down.md).
- The log after a write that changes nothing but `enforcing`: nothing of the write itself, then
  what init starts after a warning if there was one (`dmesgd`, which init starts 0.2 s after a
  warning and which runs 2.1 s), and the audit record of the open.
