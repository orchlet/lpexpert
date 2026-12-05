# Clearing only the enforcing byte keeps the system up

Eight zero bytes written from `selinux_state - 7` cover the top three bytes of the spinlock
before it (`avc_latest_notif_update.notif_lock`, static DEFINE_SPINLOCK), four bytes of
padding, and `enforcing`. `initialized` stays set: the policy stays loaded, binder keeps
working, and the app reads the escaped token.

Shown by run 31, as the app: a win in round 119 (t=153 s); "ESCAPED: ..." printed; the
kernel log has `avc: denied { open } for comm="libexploit.so"
path="/data/local/tmp/lpx/escaped-token" ... tcontext=u:object_r:trace_data_file:s0
tclass=file permissive=1` and `syscall=56 success=yes` for it. The exploit ran its last 17
rounds in stage 1, printed every periodic line to t=154 s, "race over at 176.1s", and
ended with exit status 0. Nothing in the log after the write but two warnings, `dmesgd`
(which init starts 0.2 s after a warning, 2.1 s), and the token's record.

What it gives: runs 21 and 28, which zeroed `enforcing` and `initialized` together, lost
the framework and the report 10 to 40 s after the win. With `enforcing` alone the run is
complete.

The kernel log at the win (run 31): `WARNING: CPU: 1 PID: 5089 at
kernel/time/posix-cpu-timers.c:494 posix_cpu_timer_del+0xe0/0x160`, the kernel's own warning
of the bug, with x21 the stale node. 1.46 s later, in the racer's setsockopt:
`refcount_t: underflow; use-after-free` in ipv6_set_opt_hdr (txopt_put): the exit path
writes `ctmr->head = NULL` right after the 32-byte node, and with the node at offset 224 of
its object that is the use count of the next object. Harmless (the count saturates); a node
at offset 96 keeps it inside its own object.

Run 32, as the app, is the second complete run with `enforcing` alone cleared: the win in
round 86 (t=115.8 s), the node again at offset 224, "ESCAPED: ..." printed, 49 rounds of
stage 1 to "race over", exit status 0. Its kernel log holds nothing of the win but the
periodic restart of `vendor.ril-daemon`: the warning of posix_cpu_timer_del is `ONCE`, and
the underflow of the use count was not logged in this run.
