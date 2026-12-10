# The range of "Kernel code" begins at _stext, 0x10000 bytes after _text

What fixes the first byte of the kernel image in the symbol table of this release: the range
of "Kernel code" of `/proc/iomem` begins at `_stext`, which lies 0x10000 bytes after
`_text`, the first byte of the image. The place of the image in the memory of the emulator, 2
MiB above the start of RAM in its snapshot, is a fact of the machine ("Where the kernel image
lies in the snapshot, the slide at every boot, and what the snapshot holds").

- **The kernel image lies 2 MiB above the start of RAM on this emulator.** `/proc/iomem` as
  root: "System RAM" from 0x40000000, "Kernel code" from 0x40210000. The range of "Kernel
  code" begins at `_stext` (`arch/arm64/kernel/setup.c`: `kernel_code.start =
  __pa_symbol(_stext)`), and `_stext` is 0x10000 bytes after `_text`, the first byte of the
  image, in the symbol table of this release. So the first byte of the image is at
  0x40200000, and a global of the image is reached through the linear map at
  `0xffffff8000000000 + (symbol - _text) + 0x200000`. The range of "Kernel code" is
  `_stext`, not `_text`: to take its start for the first byte of the image is to be 64 KiB
  above where meant.
