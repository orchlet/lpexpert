# An app cannot read what the kernel counts as warnings

`/sys/kernel/warn_count` and `/proc/sys/kernel/tainted` answer **EACCES** (errno 13) to the app, as the
app, while the policy enforces. So a warning of the kernel, a `WARN_ON_ONCE` for one, cannot be seen by
the app through these files.

`/proc/sys/kernel/perf_event_paranoid` is readable by the app and
`/proc/sys/kernel/unprivileged_bpf_disabled` is not: under `/proc/sys/kernel` the files are not all one
way or the other for an app.
