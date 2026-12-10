# `prctl(PR_SET_NAME)` and the name the kernel log prints for a thread

What the kernel of android17-6.18-2026-09_r13 does with the name a thread is given with
`prctl(PR_SET_NAME)`: the kernel log prints it for the thread, and the call asks nothing of the
caller.

- `prctl(PR_SET_NAME)` is allowed to the app, and the name of a thread is what the kernel
  log prints for it.
