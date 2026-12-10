# perf_mmap() charges the pages of a ring to an allowance of perf's own, and asks RLIMIT_MEMLOCK only where perf_event_paranoid is not -1

What the kernel of android16-6.12-2025-09_r39 asks of a ring of perf, read in
`kernel/events/core.c`: `perf_mmap()` charges the pages of a ring to an allowance of perf's own for
each user and asks `RLIMIT_MEMLOCK` only where `perf_event_paranoid` is not -1. The limit of locked
memory of the app and the value of `perf_event_paranoid` are the image's ("What an app is on this
image: its uid, its label, its capability sets, its cgroups and its limits", "What the image is and
what it sets at boot: the build, the sysctls, the command line in part, and the modules").

- **`Max locked memory` is 65536 bytes for an app.** It does not limit the rings of perf on
  this kernel. Read in `kernel/events/core.c`: `perf_mmap()` charges the pages of a ring to an
  allowance of perf's own for each user (`sysctl_perf_event_mlock`, 516 KiB, for every cpu) and
  asks `RLIMIT_MEMLOCK` only where `perf_event_paranoid` is not -1. Here it is -1, and the app
  mapped eight rings of eight pages.
