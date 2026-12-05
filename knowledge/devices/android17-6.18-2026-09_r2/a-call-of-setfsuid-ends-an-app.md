# A call of setfsuid ends an app

setfsuid(-1), which only asks for the fsuid of the calling thread, is outside the filter of
seccomp of the app: a child of the exploit that made it ended by signal 31 (SIGSYS), run 47,
as the app.

What a run showed instead: the fsuid can be read from /proc/self/status (the fourth number
of the line Uid) by any call that is in the filter (not yet seen in a run: it is in the plan
of run 48).

As before with every call that may be outside the filter: the call goes in a child first
(main.c), and the parent reads the status of the child.
