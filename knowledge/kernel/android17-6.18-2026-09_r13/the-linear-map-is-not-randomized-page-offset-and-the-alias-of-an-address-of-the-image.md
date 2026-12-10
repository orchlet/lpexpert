# The linear map is not randomized: `PAGE_OFFSET` and the alias of an address of the image

What the kernel of android17-6.18-2026-09_r13 fixes about its linear map: it is not randomized, and
an address of the image has its alias there at a fixed distance from `PAGE_OFFSET`. The place of the
image above the start of RAM, which the formula carries, is a fact of the machine ("Where the kernel
image lies in the snapshot, the slide at every boot, and what the snapshot holds").

- **The linear map is not randomized.** The kernel is built for 39 bits of address, and with
  the RAM at the bottom of the physical range `PAGE_OFFSET` stays `0xffffff8000000000`, so
  the alias in the linear map of an address of the image is `PAGE_OFFSET + 0x200000 + address
  - _text`.
