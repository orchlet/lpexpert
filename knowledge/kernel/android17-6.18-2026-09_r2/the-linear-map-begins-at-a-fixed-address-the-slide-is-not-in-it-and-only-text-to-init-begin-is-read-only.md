# The linear map begins at a fixed address, 0xffffff8000000000; the slide of KASLR is not in it; and only [_text, __init_begin) is read-only in the linear map

What the kernel of android17-6.18-2026-09_r2 fixes for the linear map of its image: `PAGE_OFFSET`
is 0xffffff8000000000 (39 bits of address) and `_text` is at its link-time address in
`lpx/System.map`; on arm64 the slide of KASLR moves the image in its own range of virtual addresses
only (`early_map_kernel()`), and the linear map begins at a fixed address; through the alias
`.data` and `.bss` are writable, `mark_linear_text_alias_ro()` making only `[_text, __init_begin)`
read-only. Where the image sits in the physical memory of the emulator, the alias computed from
it, and the bytes read once at the alias are facts of the machine ("Where the kernel image lies in
the snapshot, the slide at every boot, and what the snapshot holds").

with PAGE_OFFSET = 0xffffff8000000000 (39 bits of address) and `_text` at its link-time address
in lpx/System.map.

- **The slide of KASLR is not in it.** On arm64 the slide moves the image in its own range of
  virtual addresses only (`early_map_kernel()` maps the image at `KIMAGE_VADDR + kaslr_offset`,
  from the physical address where the bootloader put it), and the linear map begins at a fixed
  address. Seen as well in development, the words read once with a kprobe as root: at the
  alias of `selinux_state` the bytes were 01 01 01 01 01 00 00 00 (`enforcing`,
  `initialized`, the first policy capabilities); at the link-time address of the symbol lay
  other bytes. A write goes through the alias.

- Through the alias `.data` and `.bss` are writable: `mark_linear_text_alias_ro()` makes only
  `[_text, __init_begin)` read-only in the linear map.
