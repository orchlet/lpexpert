# A call of setfsuid ends an app

`setfsuid(-1)`, which only asks for the fsuid of the calling thread, is outside the filter of seccomp of
the app: a process of the app that made the call ended by signal 31 (SIGSYS), as the app.

The fsuid can be read from `/proc/self/status` (the fourth number of the line `Uid`) by calls that are
in the filter. That read was not exercised on the device.

A call that may be outside the filter goes in a child first, and the parent reads the status of the
child.
