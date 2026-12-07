# An address-space flush before a syscall costs time and slows no syscall

**Measured on the emulator as it was.** Since then it was made faster: every read of the virtual
counter had taken the lock of the emulator, and a thread that found that lock taken was put to sleep at
once.

By `bench/costs.py` the call itself, an `mprotect` of 1 GiB and 64 KiB with no page in it, costs 5 us on
the emulator as it is and 6 us on the one as it was, and a page fault 60 us where it cost 166. What the
flush costs the other cpus was not measured again; the rest was measured as it was, where the emulator
already held a busy thread a quarter of the time on its own and almost three quarters beside six
others.

A `mprotect()` of a 1 GiB + 64 KiB mapping (PROT_NONE and PROT_READ in turn) with no page in it makes
the kernel run `flush_tlb_mm()` on arm64 (`tlbi aside1is`), and the emulator takes every virtual cpu out
of its translation loop for it. One such call costs 0.5-1 ms here.

## Time

A loop of short syscalls (`timer_delete()`), with a flush made before some of them:

- No flush: a loop of 3570 calls took 80-170 ms, 22-48 us a call.
- One flush per four deletes: 163-330 ms.
- 892 flushes in the loop: 550-900 ms, which leaves 100-450 ms for the deletes once the flushes are
  paid: 28-126 us per delete.

So a delete right after a flush, whose kernel loads should all have to walk the page tables, is not
measurably slower than one without a flush.
