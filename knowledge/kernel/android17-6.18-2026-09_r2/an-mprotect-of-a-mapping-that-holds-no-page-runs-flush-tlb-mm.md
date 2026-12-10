# An mprotect of a mapping that holds no page runs flush_tlb_mm() on arm64, a tlbi aside1is

What the kernel of android17-6.18-2026-09_r2 does at an `mprotect()` of a 1 GiB + 64 KiB mapping
with no page in it: it runs `flush_tlb_mm()` on arm64 (`tlbi aside1is`).

A `mprotect()` of a 1 GiB + 64 KiB mapping (PROT_NONE and PROT_READ in turn) with no page in it
makes the kernel run `flush_tlb_mm()` on arm64 (`tlbi aside1is`), and the emulator takes every
virtual cpu out of its translation loop for it.
