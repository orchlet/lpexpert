# An app cannot read what the kernel counts as warnings

`/sys/kernel/warn_count` and `/proc/sys/kernel/tainted` answer **EACCES** (errno 13) to the
app (run 40, as the app, first lines of the run). So a warning of the kernel, which is all
that a won delete of the race leaves at once (the `WARN_ON_ONCE` of `posix_cpu_timer_del`),
cannot be seen by the app while the policy enforces.

`/proc/sys/kernel/perf_event_paranoid` is readable by the app (run 33) and
`/proc/sys/kernel/unprivileged_bpf_disabled` is not (run 33): under `/proc/sys/kernel` the
files are not all one way or the other for an app.
