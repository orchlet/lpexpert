# selinux_state is preceded by a spinlock and four bytes of padding, and its first two bytes are enforcing and initialized

What the kernel of android17-6.18-2026-09_r2 fixes for `selinux_state`: it is preceded by a spinlock
(`avc_latest_notif_update.notif_lock`, a static `DEFINE_SPINLOCK`) and four bytes of padding, and
its first two bytes are `enforcing` and `initialized`. What a write of those bytes does to the
policy and to the system is the image's ("A process of the app once the policy is permissive, and
once the policy is unloaded").

In the image of this kernel `selinux_state` is preceded by a spinlock
(`avc_latest_notif_update.notif_lock`, a static `DEFINE_SPINLOCK`) and four bytes of padding,
and its first two bytes are `enforcing` and `initialized`.
