# The filter of seccomp of the app: what lets the process go on and what ends it

What the filter of seccomp that a process of an app carries on this image does: the calls outside it
that end the process, what the end looks like, and the calls that are in it and let the process go
on to the kernel's or the policy's answer. It was measured as the app, on the kernel of
android17-6.18-2026-09_r13 and on that of android17-6.18-2026-09_r2.

## What ends the process

- **The filter kills.** `io_uring_setup`, `add_key`, `keyctl`, `msgget` and `klogctl` end the
  process with SIGSYS, and the exit status is 159. The kernel has io_uring and the keys built in
  (`io_uring_disabled` is 0): the filter alone closes them, and it ignores capabilities, so root
  keeps it.

- `setfsuid(-1)`, which only asks for the fsuid of the calling thread, is outside the filter of
  seccomp of the app: a process of the app that made the call ended by signal 31 (SIGSYS), as the
  app.

- A process of the app that calls msgget(IPC_PRIVATE, IPC_CREAT | 0600) ends with signal 31 (bionic
  names it "Unknown signal 31": SIGSYS) before it prints anything of its own. So msgget is outside
  the filter of seccomp of an untrusted app on this image, and msgsnd and msgctl were not reached.
  What it rules out: objects of `msg_msg` made by an app.

A call that may be outside the filter goes in a child first, and the parent reads the status of the
child.

## What is in the filter

- `prctl(PR_SET_SECUREBITS)` with the bits the thread already has is in the filter of seccomp of the
  app: the call is made and answered `EPERM`, and the process goes on; the answer is the kernel's
  (see "A cred of its own needs a change of the securebits"); a child that calls it ends with status
  0.

- Execveat itself is inside the filter of seccomp (the call returned). The policy then refuses it
  while it enforces ("What the policy lets an app read and call while it enforces, and what it
  refuses").

- `perf_event_open` is in the filter of seccomp of the app: the call is made, the policy refuses it
  while it enforces, and the process goes on ("What the policy lets an app read and call while it
  enforces, and what it refuses").

- Four `setsockopt` calls ("What the policy lets an app read and call while it enforces, and what it
  refuses").

## How bionic reports an answer

The wrapper `syscall()` of bionic answers -1 and leaves the kernel's reason in `errno` (see
"bionic's syscall() answers minus one and leaves the reason in errno").
