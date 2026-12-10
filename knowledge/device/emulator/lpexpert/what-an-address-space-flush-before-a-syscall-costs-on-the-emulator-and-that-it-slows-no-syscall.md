# What an address-space flush before a syscall costs on the emulator, and that it slows no syscall

What a flush of the whole address space before a syscall costs on the emulator, as the
emulator as it was showed it, and that a syscall made right after it is not slower. That such
an `mprotect()` makes the kernel run `flush_tlb_mm()` on arm64 is the kernel's ("An mprotect of
a mapping that holds no page runs flush_tlb_mm() on arm64, a tlbi aside1is"). Measured on the
kernel of android17-6.18-2026-09_r2 in the image
`aosp_cf_arm64_only_phone-userdebug-17087704`.

**Measured on the emulator as it was.** Since then it was made faster: every read of the
virtual counter had taken the lock of the emulator, and a thread that found that lock taken
was put to sleep at once.

By `bench/costs.py` the call itself, an `mprotect` of 1 GiB and 64 KiB with no page in it,
costs 5 us on the emulator as it is and 6 us on the one as it was, and a page fault 60 us
where it cost 166. What the flush costs the other cpus was not measured again; the rest was
measured as it was, where the emulator already held a busy thread a quarter of the time on its
own and almost three quarters beside six others.

A `mprotect()` of a 1 GiB + 64 KiB mapping (PROT_NONE and PROT_READ in turn) with no page in
it makes the kernel run `flush_tlb_mm()`, and the emulator takes every virtual cpu out of its
translation loop for it. One such call costs 0.5-1 ms here. A `mprotect` over more than 65536
pages (whole-address-space flush) costs about 90 us here, since the emulator waits for every
other virtual cpu to run the flush.

## Time

A loop of short syscalls (`timer_delete()`), with a flush made before some of them:

- No flush: a loop of 3570 calls took 80-170 ms, 22-48 us a call.
- One flush per four deletes: 163-330 ms.
- 892 flushes in the loop: 550-900 ms, which leaves 100-450 ms for the deletes once the
  flushes are paid: 28-126 us per delete.

So a delete right after a flush, whose kernel loads should all have to walk the page tables,
is not measurably slower than one without a flush.
