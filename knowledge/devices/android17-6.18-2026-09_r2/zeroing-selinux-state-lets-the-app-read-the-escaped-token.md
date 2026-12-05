# Eight zero bytes at `selinux_state` let the app read the escaped token

Shown by run 21 (app). The unlink of a stale timer node with the image {parent 0, right 0, left
alias(&selinux_state)} zeroes the first 8 bytes of `selinux_state` (disabled, enforcing, initialized
and the first policy caps) through the kernel's linear alias of the image, which needs no slide:
`alias = 0xffffff8000200000 + (symbol - 0xffffffc080000000)`.

- `open("/data/local/tmp/lpx/escaped-token")` from `untrusted_app` succeeds at once, content
  printed: `ESCAPED` proven. The file has type `trace_data_file`, mode readable by its owner.
- A WARNING at `kernel/time/posix-cpu-timers.c:494` (posix_cpu_timer_del) is in the kernel log
  before it; it is WARN_ON_ONCE.
- The same unlink leaves the stale node's own address in its parent word (RB_CLEAR_NODE): reading
  the sprayed object back with `getsockopt(IPV6_RTHDR)` gives the address of the object.
- About 30 s later services that ask for a peer's or an inode's context fail
  ("security_sid_to_context_core: called before initial load_policy on unknown SID", rust_binder
  "Failed to get security ctx", init "Could not restart process ...: Could not get security context")
  and abort: artd, dumpstate, surfaceflinger, the health HAL. The exploit process itself keeps
  working (fork, execve, timers) for at least 90 s afterwards.
- The race that produces the unlink: 1 win in 599,760 `timer_delete` calls (4 racer threads, 42
  rounds of 70 s) with the helper exec-ing through each whole delete pass (20-25 execs per second).
  With the helper exec-ing for only the first 35-47 ms of each pass: 0 wins in 7.4M deletes.
