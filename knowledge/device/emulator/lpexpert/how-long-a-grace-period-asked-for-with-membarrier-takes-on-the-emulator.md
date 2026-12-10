# How long a grace period asked for with membarrier(MEMBARRIER_CMD_GLOBAL) takes on the emulator

What a grace period costs when it is asked for with `membarrier(MEMBARRIER_CMD_GLOBAL)`, on
the emulator, as the app and as root, by what runs meanwhile; and, on one kernel, that such a
call released the lazy callbacks of the cpu it was asked on only. That a grace period asked for
flushes the bypass queue of the calling cpu only, and that the end of a grace period releases
the callbacks of every task, is the kernel's ("A deferred free waits for a flush, and a grace
period asked for flushes the bypass queue of the calling cpu only", "The end of a grace period
releases the callbacks of every task, on every cpu"); that the filter of the app lets the call
through is the image's ("What an app may call on this image while the policy enforces, and
what is refused to it"). Measured on the kernels of android16-6.12-2025-09_r38 and
android16-6.12-2025-09_r39 in the image `aosp_cf_arm64_only_phone-userdebug-15581820`, and on
the kernel of android17-6.18-2026-09_r13 in the image
`aosp_cf_arm64_only_phone-userdebug-17087704`.

## On the kernel of android16-6.12-2025-09_r38

Asked by the main thread with `membarrier(MEMBARRIER_CMD_GLOBAL)`: as the app, 7 to 79 ms in
most and 487 ms once; as root, with the cpus idle, 9 to 43 ms in most and 140 to 172 ms at
times, and 157 to 176 ms in a minute when the cpus were 17 to 36 % busy.

## On the kernel of android16-6.12-2025-09_r39, as root

Measured as root: called from another cpu than the one where the lazy callbacks were queued,
it released none of them (a deleted timer was still in its slab 350 ms after the call); called
from the cpu they were queued on, it released them every time. Durations: 18 to 46 ms on one
boot, 21 to 57 ms on another, 102 ms once; the first call of a process took 262 ms once.

Durations in three more boots, each asked for by a thread pinned to cpu 0: 17 to 74 ms in
eight cycles and 26 to 45 ms in three, the other cpus idle or spinning in user mode. With
eight threads at nice -20 spinning on the eight cpus meanwhile: 203 ms. **The kthreads of RCU
wait behind spinners at that priority.** With eight threads at nice 0 making one socket option
every 150 us on the eight cpus: 43 and 82 ms in a quiet moment, 205 and 222 ms while the
services of the first warning's report were beginning.

## On the kernel of android16-6.12-2025-09_r39, as the app

Asked for by the app (`membarrier(MEMBARRIER_CMD_GLOBAL)`): 8 to 61 ms before work and 10 to
128 ms after a kill, over about fifty cycles; in four of them 261 to 340 ms after, once 467 ms
and once 859 ms. It is as short for the app as for root, in a busy minute too. Once more
518 ms, in a minute in which a process of the system had crashed (`crash_dump64` in the
kernel's log); 18 to 41 ms in the other cycles of that boot.

## On the kernel of android17-6.18-2026-09_r13

`membarrier(MEMBARRIER_CMD_GLOBAL)` returns at once: 1.7 ms after a 5 ms sleep, where a normal
grace period is tens of milliseconds. That the call says nothing of the batches of `kfree_rcu`
is the kernel's ("kfree_rcu() does not free one grace period later", under
android17-6.18-2026-09_r2).
