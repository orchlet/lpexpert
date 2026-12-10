# What the image is and what it sets at boot: the build, the sysctls, the command line in part, and the modules

The image in which the kernels of the branch `android16-6.12-2025-09` run: its build, the values
it has written into the sysctls by the time a program runs, the command line of its kernel in
part, the modules it ships and loads, and the rate the kernel's audit logs at, as its log prints
it. Read as root, and in the kernel's log for the audit, on the kernels of the releases r35, r39
and r40 of the branch; the rate limit is said as well of the kernel of
android16-6.12-2025-09_r32. What the app reads of these and what it is refused is in "What an
app may read and open on this image while the policy enforces, and what is refused to it with
errno 13"; the values the image gives to the groups of an app, and its limits, are in "What an
app is on this image: its uid, its label, its capability sets, its cgroups and its limits".

## The build

The image is the Android 16 image `BP4A.251205.006` of Cuttlefish (`cutf_cvm`, a userdebug
build, SELinux enforcing, verified boot state orange with vbmeta unlocked).

## The values at the boot

`kptr_restrict` is 2; `dmesg_restrict` 0, `perf_event_paranoid` -1, `unprivileged_bpf_disabled`
0, `modules_disabled` 0, `panic_on_oops` 1, `io_uring_disabled` 0, `unprivileged_userfaultfd` 0
(under `/proc/sys/vm/`), `mmap_min_addr` 32768 (there too).

`/sys/kernel/security/lsm`: errno 2.

The audit allows five a second: the kernel's log says
`audit: audit_lost=22 audit_rate_limit=5 audit_backlog_limit=64`, `rate limit exceeded`. Which
sets the rate, the image or the kernel's own default, was not told apart. On the kernel of
android16-6.12-2025-09_r32 the log is rate limited as well: `audit: rate limit exceeded` appears
when more than a few refusals come in one second, and the refusals beyond are missing.

## The command line, in part

`/proc/cmdline` as root, in part: `audit=1 panic=-1`, `kasan.stacktrace=off`,
`androidboot.selinux=enforcing`, `androidboot.hw_timeout_multiplier=10`; neither
`no_hash_pointers` nor `sched_proxy_exec=` is on it.

## The modules

56 are loaded, Cuttlefish's own (`virtio_*`, `v4l2loopback`, `virt_wifi`, `vhci_hcd` among
them), 50 files under `/vendor/lib/modules`. They make the kernel tainted with the flag of a
module built outside the tree (4096).
