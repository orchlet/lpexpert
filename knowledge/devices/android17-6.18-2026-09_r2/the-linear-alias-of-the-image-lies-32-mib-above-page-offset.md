# The linear alias of the image lies 32 MiB above PAGE_OFFSET on this image

Every write aimed at the kernel image through its linear alias landed:

    alias(symbol) = 0xffffff8000200000 + (symbol - 0xffffffc080000000)
                  = PAGE_OFFSET + 0x2000000 + (symbol - _text)

with PAGE_OFFSET = 0xffffff8000000000 (39 bits of address) and `_text` at its link-time address in
lpx/System.map. Shown, as the app, by writes through it that each changed a byte of the image.

- **Not the value of the r13 image.** The document of android17-6.18-2026-09_r13 puts the image 2 MiB
  above the start of RAM (`PAGE_OFFSET + 0x200000`). That value was not tried here; 32 MiB was, and
  worked. The physical address of the image was not read on this device (`/proc/iomem` was not read as
  root): what is known is that this alias is the right one every time.
- **The slide is not in it.** A panic of the device prints its `Kernel Offset`; no address used
  through the alias depends on that number, and the report of a run holds no address in the range of
  the alias (searched).
- **Through it `.data` and `.bss` are writable.** `selinux_state` is in `.bss` (`B` in lpx/System.map);
  `mark_linear_text_alias_ro()` makes only `[_text, __init_begin)` read-only in the linear map.
- What lies around `selinux_state` is in
  clearing-only-the-enforcing-byte-keeps-the-system-up.md.
