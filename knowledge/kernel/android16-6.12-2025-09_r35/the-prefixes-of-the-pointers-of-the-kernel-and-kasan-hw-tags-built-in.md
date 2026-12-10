# The prefixes of the pointers of the kernel, and `CONFIG_KASAN_HW_TAGS` built in

What the kernel of android16-6.12-2025-09_r35 fixes about its pointers as a kprobe reads them:
the prefix of the linear map and that of a stack, and the option `CONFIG_KASAN_HW_TAGS`, built
in. The prefix of the image is moved by the slide, and the absence of a byte of a tag is what
the machine showed: both are facts of the machine ("Where the kernel image lies in the
snapshot, the slide at every boot, and what the snapshot holds", "KASAN checks nothing on the
emulator: its CPU has no `mte`").

## Pointers as the kernel has them

Every pointer of the kernel read by a kprobe began with `ffffff80` (the linear map), with
`ffffffc0` (a stack) or with `ffffffd0` (the image): no byte of a tag in the first eight, so
`CONFIG_KASAN_HW_TAGS`, which is built in, marks nothing on this kernel.
