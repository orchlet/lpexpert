# What runs around an app on this image, as the kernel's log shows it

What the image has at work around a process of an app, as the kernel's log names it: a bug
report taken on every boot, the services that run after the boot, the failures of the binder,
and what the first warning of a boot starts (`dmesgd`, then a bug report). These are what the
image starts; how long each takes and how busy the cpus are meanwhile is the machine's. Read in
the kernel's log of each boot, on the kernels of the releases r35, r38 and r39 of the branch
`android16-6.12-2025-09` measured in this image; the refusal of `dumpstate` is said as well of
the kernel of android16-6.12-2025-09_r32. What the log shows once the policy is permissive is
in "A process of the app once the policy is permissive: the context of the shell domain, what
is read and opened, and what the log shows".

## A bug report is taken on every boot

**A bug report is taken on every boot.** The kernel's log names `dumpstate` (pid 3989) and
`bugreportd` (pid 5093, `bugreport_procd`) with `top`, `lsof`, `logcat` and `df`, and `init:
Service 'bugreportd' (pid 3989) exited with status 0 oneshot service took ... seconds in
background`. With it `bugreport_procd`, `lsof`, `binder`, `logcat`, `logd`, `surfaceflinger`,
`system_server` and `systemui` are at work.

The kernel's log has `avc: denied { search } for comm="df" ... scontext=u:r:dumpstate:s0` (a bug
report is being taken). On the kernel of android16-6.12-2025-09_r32, other processes were seen
refused in the same log: `dumpstate` (`{ search }` on `apk_data_file`).

## The failures of the binder

The kernel's log has
`rust_binder: Transaction failed: BR_FAILED_REPLY { source: EACCES } my_pid:3951`, eight times.

## The services after the boot

The kernel's log has `init: Service 'artd' (pid 5045) exited with status 0 oneshot service took
... seconds in background`; `apexd` (pid 6835) "88 packages restored", `init: Service 'apexd'
(pid 6835) exited with status 0 oneshot service took ... seconds in background`,
`init: Sending SIGKILL to service 'idmap2d'`, `init: starting service 'virtualizationservice'`;
`logd: Skipping entries from slow reader`; `crash_dump64` for a process of the bluetooth service
(uid 1002, `sig=6`).

## What the first warning of a boot starts

The first `WARNING` of a boot comes with `dmesgd`: the kernel's own log has
`init: starting service 'dmesgd'` (`/system/etc/init/dmesgd.rc`, on `bootreceiver.enable=1`).
What it began for follows (`vendor.dumpstate-default`); in one boot it did not begin: the
kernel's log has the service `dmesgd` and, from its end to twelve seconds later, nothing of it.
From then on the trace shows `lsof`, `screencap`, `logcat`, `bugreport_procd`, `ip`,
`ip6tables-resto`, `modinfo`, `date`, `sleep`, `sh` at work: a bugreport runs after the warning.
