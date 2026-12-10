# At perf_event_paranoid -1 the kernel lets a process without CAP_PERFMON have kernel samples and raw tracepoints

What the kernel of android17-6.18-2026-09_r2 does at `perf_event_paranoid` -1: it lets a process
without CAP_PERFMON have kernel samples and raw tracepoints (`perf_allow_kernel` refuses above 1,
`perf_allow_tracepoint` above -1). The value of the entry and that the app may read the file are the
image's ("What the image ships and sets at boot", "What the policy lets an app read and call while
it enforces, and what it refuses").

At -1 the kernel lets a process without CAP_PERFMON have kernel samples and raw tracepoints
(`perf_allow_kernel` refuses above 1, `perf_allow_tracepoint` above -1: kernel/events/core.c,
kernel/trace/trace_event_perf.c).
