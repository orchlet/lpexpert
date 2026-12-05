# The linear alias of the image lies 32 MiB above PAGE_OFFSET on this image

Every write of the exploit that was aimed at the kernel image through its linear alias
landed, from the first captured win on:

    alias(symbol) = 0xffffff8000200000 + (symbol - 0xffffffc080000000)
                  = PAGE_OFFSET + 0x2000000 + (symbol - _text)

with PAGE_OFFSET = 0xffffff8000000000 (39 bits of address) and `_text` at its link-time
address in lpx/System.map. Shown, as the app, by the 19 runs in which a stale node was
captured (21, 28, 31, 32, 39 to 42, 44 to 46, 50, 53 to 55, 58, 59, 61 and 62): in each the
unlink wrote eight zero bytes at alias(selinux_state) - 7 (the first eight bytes of
selinux_state in runs 21 and 28) and the device turned permissive.

- **Not the value of the r13 image.** The document of android17-6.18-2026-09_r13 puts the
  image 2 MiB above the start of RAM (`PAGE_OFFSET + 0x200000`). That value was not tried
  here; 32 MiB was, and worked. The physical address of the image was not read on this
  device by any run (none as root read /proc/iomem): what is known is that this alias is the
  right one in every run.
- **The slide is not in it.** The panic of run 38 printed `Kernel Offset: 0x2a15a00000 from
  0xffffffc080000000`; no address of the exploit depends on that number, and no run's report
  contains an address in the range of the alias (searched).
- **Through it `.data` and `.bss` are writable.** `selinux_state` is in `.bss` (`B` in
  lpx/System.map); `mark_linear_text_alias_ro()` makes only `[_text, __init_begin)`
  read-only in the linear map.
- **What was written through it**: eight zero bytes at selinux_state - 7 (the enforcing byte,
  see clearing-only-the-enforcing-byte-keeps-the-system-up.md). The second write of the
  exploit went to the address of a cred of the app, which is not in the image and came from
  the tracepoints of the allocator (a-cred-of-its-own-needs-a-change-of-securebits.md).
