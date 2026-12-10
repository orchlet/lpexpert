# The code of the kernel begins 0x10000 after _text, and a global of the image is reached through the linear map

What the kernel of android16-6.12-2025-09_r39 fixes for the place of its image: the range of
"Kernel code" begins 0x10000 after `_text`, `_text` has the link-time address 0xffffffc080000000,
the linear map begins at 0xffffff8000000000, and a write through the linear map lands in the
image. In the alias the text gives, 0x200000 is the place of the image in the memory of the
emulator; that place and the ranges of `/proc/iomem` are facts of the machine ("Where the kernel
image lies in the snapshot, the slide at every boot, and what the snapshot holds").

`/proc/iomem` as root: `Kernel code` is `40210000-421dffff`, `System RAM` is
`40000000-13fffffff` (4 GiB and a little more, one machine of 8 cpus). The code begins
0x10000 after `_text`, so the image lies at physical `0x40200000`, as the document of r40 says:

    alias(symbol) = 0xffffff8000000000 + 0x200000 + (symbol - 0xffffffc080000000)

A write through the alias lands in the image, as the kernel's log shows when a byte it reads
is changed.
