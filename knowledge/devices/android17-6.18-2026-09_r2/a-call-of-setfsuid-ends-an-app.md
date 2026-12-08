# A call of setfsuid ends an app

`setfsuid(-1)`, which only asks for the fsuid of the calling thread, is outside the filter of seccomp of
the app: a process of the app that made the call ended by signal 31 (SIGSYS), as the app.

The fsuid can be read from `/proc/self/status` (the fourth number of the line `Uid`) by calls that are
in the filter, but that is the `fsuid` of the leader of the thread group: a thread that is not
the leader reads the leader's identifiers there
(proc-self-status-prints-the-ids-of-the-group-leader-to-every-thread.md). The check of a
thread's own `fsuid` that needs no such file is an open that only that `fsuid` lets through
(a-thread-with-fsuid-0-and-no-capability-reads-a-file-of-root-mode-600-once-the-app-s-directory-is-searchable.md).

A call that may be outside the filter goes in a child first, and the parent reads the status of the
child.
