# The linear alias of the image lies 2 MiB above the start of RAM on this image

Read as root, in development, from `/proc/iomem`: the first "System RAM" begins at 0x40000000
and "Kernel code" at 0x40200000. So, for a symbol of the image:

    alias(symbol) = 0xffffff8000000000 + 0x200000 + (symbol - 0xffffffc080000000)
                  = PAGE_OFFSET + 0x200000 + (symbol - _text)

with PAGE_OFFSET = 0xffffff8000000000 (39 bits of address) and `_text` at its link-time address
in lpx/System.map.

- **Shown by the writes of an app.** Eight zero bytes written at `alias(selinux_state) - 7`,
  0xffffff8002bd9671, turned the policy permissive every time it was written:
  `/sys/fs/selinux/enforce` read "0" after the write, and the audit lines of the kernel log say
  `permissive=1` from then on. Zeros written at the byte 32 MiB higher, 0xffffff80049d9671,
  changed nothing.
- **The slide of KASLR is not in it.** On arm64 the slide moves the image in its own range of
  virtual addresses only (`early_map_kernel()` maps the image at `KIMAGE_VADDR + kaslr_offset`,
  from the physical address where the bootloader put it), and the linear map begins at a fixed
  address. Seen as well in development, the words read once with a kprobe as root: at the
  alias of `selinux_state` the bytes were 01 01 01 01 01 00 00 00 (`enforcing`,
  `initialized`, the first policy capabilities); at the link-time address of the symbol lay
  other bytes. A write goes through the alias.
- **What an app does not know by itself: where the bootloader put the image.** It is a
  constant of the app, read from the device as root, and the same at every boot of this image
  on which it was read; whether a fresh boot puts the image elsewhere was not looked at. A
  device whose bootloader puts the image elsewhere needs another number.
- Through the alias `.data` and `.bss` are writable: `mark_linear_text_alias_ro()` makes only
  `[_text, __init_begin)` read-only in the linear map. What lies around `selinux_state` is in
  clearing-only-the-enforcing-byte-keeps-the-system-up.md.
