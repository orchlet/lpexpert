# KASAN checks nothing on the emulator: its CPU has no `mte`

What the emulator makes of a kernel built with `KASAN` and `KASAN_HW_TAGS`: its CPU has no
`mte`, so `kasan_init_hw_tags()` returns at once and no byte is tagged or checked. That the
options are built in is the kernel's, in "What the kernel builds in, what each option makes it
do, and what it does not build" (under android16-6.12-2025-09_r40 and under
android17-6.18-2026-09_r13) and in "The prefixes of the pointers of the kernel, and
`CONFIG_KASAN_HW_TAGS` built in" (under android16-6.12-2025-09_r35). Read on the kernels of
android16-6.12-2025-09_r35, android16-6.12-2025-09_r40 and android17-6.18-2026-09_r13.

## KASAN is built in and does nothing here

`KASAN` with `KASAN_HW_TAGS` checks memory with MTE, and the CPU of the emulator has no `mte`:
`kasan_init_hw_tags()` returns at once and no byte is tagged or checked. An out-of-bounds
access corrupts its neighbour with no report, and the sizes of objects are those of a kernel
without KASAN, which is also what a phone without MTE runs. On a phone with MTE the same
access is a report at once: an exploit that leans on an out-of-bounds access works here and
may be caught there.

The kernel is built with KASAN and the emulator's CPU has no MTE, so nothing is checked: a
use after free runs on where a phone with MTE would stop with a report, and where a phone
without MTE runs on too.

## What a kprobe read of the pointers

On the kernel of android16-6.12-2025-09_r35, every pointer of the kernel read by a kprobe
began with `ffffff80` (the linear map), with `ffffffc0` (a stack) or with `ffffffd0` (the
image): no byte of a tag in the first eight, so `CONFIG_KASAN_HW_TAGS`, which is built in,
marks nothing on this device.
