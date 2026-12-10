# What the image ships and sets at boot

The Android image of the branch android17-6.18-2026-09, in which every release of the branch is run:
what it ships and the values it sets at boot. It is the Android 17 image `CP4A.261205.010` of
Cuttlefish (`cutf_cvm`, a userdebug build, SELinux enforcing, verified boot state orange with vbmeta
unlocked). The values were read as root, and as the app where the text says so, on the kernel of
android17-6.18-2026-09_r13 and on that of android17-6.18-2026-09_r2.

## The values it sets

Read as root: `kptr_restrict` is 2; `dmesg_restrict` 0, `perf_event_paranoid` -1,
`unprivileged_bpf_disabled` 0, `modules_disabled` 0, `panic_on_oops` 1, `io_uring_disabled` 0,
`unprivileged_userfaultfd` 0 (under `/proc/sys/vm/`). What `/proc/kallsyms` then prints is of the
kernel (see "With `kptr_restrict` at 2, `/proc/kallsyms` prints zeros even to root"); that the app
cannot open it at all is the policy's ("What the policy lets an app read and call while it enforces,
and what it refuses").

`perf_event_paranoid` is -1 whichever identity asks (one global sysctl), and the app may read the
file, as the app.

**A warning does not stop the kernel.** `panic_on_warn` is not set; `panic_on_oops` is 1.

A `synchronize_rcu` is expedited on this image.

## The modules it ships

Cuttlefish's own are loaded, 49 files under `/vendor/lib/modules`, the system heap of dma-buf
(`system_heap`) among them.

## The devices it has

Of `/dev`, 17 paths of 273 open to the app and 159 open for root ("What the policy lets an app read
and call while it enforces, and what it refuses", "The shell user and root on this image").
