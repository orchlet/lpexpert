# A cred of its own needs a change of the securebits: how the root token was read (run 55)

The exploit has the tracepoints of the allocator name the cred of a thread of the app
once the device is permissive (tracepoint 314, kmem_cache_alloc, the record named "cred"),
and has a second win of the race zero fsuid and fsgid of that cred (eight zero bytes at
cred + 32). The thread then opens the root token of the app's directory through the
directory's own descriptor: uid 0 proven in run 55.

What the runs showed:

- Runs 38 to 54: the thread called prctl(PR_SET_SECUREBITS) with the value it already had,
  to have the kernel give it a cred of its own. The tracepoint named a cred (3.2 s after
  the first win) but no second win was ever seen, whatever the image of the helpers.
- Run 55: the call turns bit 8 instead (SECBIT_EXEC_RESTRICT_FILE), the first of the two
  bits of check_exec that SECURE_ALL_UNPRIVILEGED lists in this kernel:
  "perf: prctl(PR_SET_SECUREBITS) in the child: a cred of its own, errno 0 (securebits
  0x100)". The probe runs before the race, so the answer is in the first lines of the run.
- Run 55: the cred named after 3.3 s; stage 2 (the helpers exec the memfd of three pages)
  for 20 rounds, about 2070 execs over five racers; "the root token: errno 13 (fsuid
  10124)" until ROOT at 174.7 s. The first win had come at 147.5 s.
- Run 55: the open of the token is audited permissive in the kernel log; the warning
  "refcount_t: underflow" in ipv6_set_opt_hdr belongs to the win (the unlink writes 32
  bytes past the node).

What the source says, read after run 54 and matching the runs (not from a run): without
CAP_SETPCAP cap_task_prctl refuses securebits that do not change (EPERM, "For legacy
reason"), before prepare_creds(); so in the runs before 55 the one cred the trigger
allocated was the one the fork makes for its child. A root caller may set the same value:
a search validated as root (runs 34 to 36) does not show this.

What keeps a run from the token now: the first win came in 12 of the 21 runs from 42 to
62, at 10 to 148 s; the second win came in 20 rounds of stage 2 (run 55), in 38 (run 59:
the first win at 32.5 s, ROOT at 76.2 s) and in 13 (run 62: the first win at 18.2 s, ROOT
at 39.8 s), the last two with two credits out at a time for a helper while the racers
delete, and in none of 61 rounds (run 58) and 16 (run 61, whose first win came at 147.6
s). With this binary as the image of the helpers, while the device enforces, a cycle of a
helper is 21 to 34 ms of cpu and 45 to 101 ms of wall (the small image: 4.5 to 5.5 ms and
7 to 11 ms), and a memfd is refused (execute_no_trans) until permissive.
