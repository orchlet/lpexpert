# The app may change a nice value, a mode, and send a signal to a thread

Read as the app, each by a forked child that ended with 0 when the call answered 0:

- `setpriority(PRIO_PROCESS, ...)` is allowed.
- `chmod()` of the app's own directories is allowed while the device enforces, and it changes
  the mode: `/data/user/0/io.lpexpert.runner` went from 700 to 711 and its `files` from 777
  to 711.
- `tgkill()` is allowed (the probe sent no signal: number 0).

What the app met at its start:

| path | mode | uid | gid |
|---|---|---|---|
| `/data/user/0/io.lpexpert.runner` | 700 | 10124 | 10124 |
| `/data/user/0/io.lpexpert.runner/files` | 777 | the app's | the app's |
| a file of root under that directory | 600 | 0 | 0 |

The app is in the cgroups `cpuset:/background` and `cpu:/background`, with the limits
`RLIMIT_NOFILE` 32768 of 524288 and `RLIMIT_SIGPENDING` 15803. Its context is
`u:r:untrusted_app_34:s0:c124,c256,c512,c768`.
