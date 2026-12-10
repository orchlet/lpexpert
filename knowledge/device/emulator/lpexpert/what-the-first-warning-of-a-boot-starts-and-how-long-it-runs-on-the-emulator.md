# What the first warning of a boot starts, and how long it runs, on the emulator

What follows the first `WARNING` of a boot on the emulator, and when: the services that init
then starts, how long after the warning each begins and how long it runs, and that a warning
does not stop the emulator. Which services start is the image's ("What runs around an app on
this image, as the kernel's log shows it", "What runs around an app, as the kernel's log shows
it"); that the warning prints once a boot, and by the dying task, is the kernel's ("The warning
that the deletion of the timer of a thread killed in an exec prints is printed once a boot, by
the dying task, and its taint tells the first of a boot"). The times are the emulator's, on the
kernel of android16-6.12-2025-09_r39 in the image
`aosp_cf_arm64_only_phone-userdebug-15581820`, and on the kernels of android17-6.18-2026-09_r13
and android17-6.18-2026-09_r2 in the image `aosp_cf_arm64_only_phone-userdebug-17087704`.

## On the kernel of android16-6.12-2025-09_r39

The kernel's own log: a `WARNING` at 382.10 s; `init: starting service 'dmesgd'` at 382.18 s
(`/system/etc/init/dmesgd.rc`, on `bootreceiver.enable=1`), done in 2.7 s. From then on the
trace shows `lsof`, `screencap`, `logcat`, `bugreport_procd`, `ip`, `ip6tables-resto`,
`modinfo`, `date`, `sleep`, `sh` taking order-1 pages by the hundred: a bugreport runs for
tens of seconds after the warning. Work begun in that time meets their frees.

**`dmesgd`.** `init` processed the action 65 to 300 ms after the warning; the service ran 1.0
to 2.7 s. In three more boots `dmesgd` began 116 to 232 ms after the warning and ran 1.6 to
2.0 s. Started 116 to 150 ms after it, it ran 1.4 to 2.1 s; the pages of the device are
churned for tens of seconds after it. In ten more boots: `init` processed the action 70 to
300 ms after the warning, the service's process began 150 to 650 ms after it, and it ran 1.0
to 2.7 s.

**`vendor.dumpstate-default`.** It began 2.1 to 9 s after the warning and ran 2.5 to 10.5 s in
the boots where it began; in one boot it did not begin: the kernel's log has the service
`dmesgd` and, from its end to twelve seconds later, nothing of it. In three more boots it began
2.3, 6.3 and 9 s after the warning and ran 2.5, 7.9 and 10.5 s. In ten more boots, what it
began for follows 2.3 to 9 s after the warning.

## On the kernel of android17-6.18-2026-09_r13

**A warning has a tail.** 0.2 s after the first `WARN_ON_ONCE` of a boot init starts `dmesgd`,
which runs for 1.2 to 1.3 s, and `idmap2d` some 5.6 s later.

## On the kernel of android17-6.18-2026-09_r2

The log after a write that changes nothing but `enforcing`: nothing of the write itself, then
what init starts after a warning if there was one (`dmesgd`, which init starts 0.2 s after a
warning and which runs 2.1 s), and the audit record of the open.

## A warning does not stop the emulator

On the kernel of android17-6.18-2026-09_r13, a `WARN_ON_ONCE` printed its `WARNING: CPU: ...
PID: ... at <file>:<line> <function>+<offset>` line with its call trace; the device ran on, and
so did the program that raised it, for ten more seconds. The line names the kernel and the
machine, `linux,dummy-virt`.
