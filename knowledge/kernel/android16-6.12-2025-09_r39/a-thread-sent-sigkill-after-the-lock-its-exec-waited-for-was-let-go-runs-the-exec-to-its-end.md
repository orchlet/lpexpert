# A thread sent SIGKILL after the lock its exec waited for was let go runs the exec to its end, and the new program is killed on its return to user mode

What the kernel of android16-6.12-2025-09_r39 does with a thread sent `SIGKILL` once the lock
its exec waited for was let go: the exec runs to its end, the new program is killed on its
return to user mode, before it runs, and the wait answers `signal 9`.

- A thread sent `SIGKILL` after the lock its exec waited for was let go runs
  the exec to its end: the new program is killed on its return to user mode,
  before it runs, and the wait answers `signal 9`, not the new program's exit.
