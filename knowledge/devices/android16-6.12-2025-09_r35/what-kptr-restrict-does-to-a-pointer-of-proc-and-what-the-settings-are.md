# A pointer of `/proc` printed with `%pK` is hashed while `kptr_restrict` is 0 on android16-6.12-2025-09_r35

What the device answers where an address of the kernel or one of its settings is asked for:
measured as root in one boot and as the app in four.

## A pointer printed with `%pK`

`/proc/sys/kernel/kptr_restrict` is 2 on the boot. Root wrote 0 there and read the line of a
Unix stream socket of its own in `/proc/net/unix`: the address of the socket came as
`00000000912f993b`, a hash. With 1 there, read by root (which has `CAP_SYSLOG`), the same line
printed `ffffff80c88d1680`. So the file gives an address only to a reader that has
`CAP_SYSLOG` and a hash to every other, whatever the setting; and at 2 nothing of it is
printed (read in lib/vsprintf.c, not measured).

## The settings, read at the boot

- `/proc/sys/kernel/kptr_restrict`: 2. To the app the file answers errno 13 while the policy
  enforces.
- `/proc/sys/kernel/dmesg_restrict`: 0.
- `/proc/sys/kernel/perf_event_paranoid`: -1. The app reads that file.
- `/sys/fs/selinux/enforce`: to the app errno 13 while the policy enforces (the kernel's log:
  `avc: denied { read } for comm="libexploit.so" name="enforce" dev="selinuxfs" ...
  tclass=file permissive=0`); once the policy is permissive the app reads it.
- `/sys/kernel/security/lsm`: errno 2.
- `/sys/kernel/tracing/events/kmem/kmem_cache_alloc/id` is 318 and
  `/sys/kernel/tracing/events/kmem/kmalloc/id` is 319, read by root.
- `/proc/cmdline` as root, in part: `audit=1 panic=-1`, `kasan.stacktrace=off`,
  `androidboot.selinux=enforcing`, `androidboot.hw_timeout_multiplier=10`; neither
  `no_hash_pointers` nor `sched_proxy_exec=` is on it.

## Pointers as the kernel has them

Every pointer of the kernel read by a kprobe began with `ffffff80` (the linear map), with
`ffffffc0` (a stack) or with `ffffffd0` (the image): no byte of a tag in the first eight, so
`CONFIG_KASAN_HW_TAGS`, which is built in, marks nothing on this device.
