# The linear map is not randomized: `PAGE_OFFSET` and the alias of an address of the image

What the kernel of android16-6.12-2025-09_r40 fixes about its linear map: it is not randomized,
`PAGE_OFFSET` stays `0xffffff8000000000`, and an address of the image has its alias at
`PAGE_OFFSET + 0x200000 + address - _text`. The place of the image, 2 MiB above the start of
RAM, is a fact of the machine ("Where the kernel image lies in the snapshot, the slide at every
boot, and what the snapshot holds"), and the reading was made through the emulator.

- **The linear map is not randomized.** With the RAM at the bottom of the physical range
  `PAGE_OFFSET` stays `0xffffff8000000000`, so the alias in the linear map of an address of
  the image is `PAGE_OFFSET + 0x200000 + address - _text`. Read once through the emulator
  with the address of `init_task`, it held `swapper/0`.
