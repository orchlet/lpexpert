# The app starts with four signals blocked

The mask of the process the runner starts has signals 3, 10, 13 and 32 blocked (read by a
program of the app from `sigprocmask()` at its start). A thread made after that inherits the
mask, so a wake sent as one of those signals is left pending and the thread sleeps on.

With every signal unblocked first (`sigprocmask(SIG_SETMASK, empty)` before any thread is
made), a wake sent as signal 10 reaches its thread. A thread that is to be parked by a signal
blocks that signal itself afterwards, around the parking call only.
