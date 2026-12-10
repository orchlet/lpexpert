# A cred of its own needs a change of the securebits

What the kernel of android17-6.18-2026-09_r2 does in `prctl(PR_SET_SECUREBITS)` (`cap_task_prctl`,
security/commoncap.c): it gives the calling thread a cred of its own only when the value changes,
refuses a value that does not change to a caller without CAP_SETPCAP, and lets such a caller turn
the two bits of `check_exec` that `SECURE_ALL_UNPRIVILEGED` lists in this kernel. That the call with
the bits the thread already has is in the filter of seccomp of the app is the image's ("The filter
of seccomp of the app: what lets the process go on and what ends it").

`prctl(PR_SET_SECUREBITS)` gives the calling thread a cred of its own only when the value changes.
What the source says (`cap_task_prctl`, security/commoncap.c) and what the kernel answered as the
app, while the policy enforces:

- Without CAP_SETPCAP a value that does not change is refused: EPERM, "For legacy reason, denies
  non-change", before `prepare_creds()`, and no cred is allocated. A root caller may set the same
  value.
- A caller without the capability may turn the two bits of `check_exec` that
  `SECURE_ALL_UNPRIVILEGED` lists in this kernel (bits 8 and 10), and a bit that turns commits
  a cred of the thread's own. Bit 8 turned (`SECBIT_EXEC_RESTRICT_FILE`): the call answered 0
  with the securebits at 0x100, and the thread then has a cred of its own.
