# An address-space flush before a syscall costs time and wins nothing

**Measured on the emulator as it was.** It was made faster on 2026-12-05: every read of the virtual
counter had taken the lock of the emulator, and a thread that found that lock taken was put to sleep at
once.

By `bench/costs.py` the call itself, an `mprotect` of 1 GiB and 64 KiB with no page in it, costs 5 us on
the emulator as it is and 6 us on the one as it was, and a page fault 60 us where it cost 166. What the
flush costs the other cpus, and whether it wins anything, was not measured again. That it won nothing
was shown as it was, where the emulator already held a busy thread a quarter of the time on its own and
almost three quarters beside six others.

What the exploit did: `mprotect()` of a 1 GiB + 64 KiB mapping (PROT_NONE and PROT_READ
in turn) right before a `timer_delete()`. The kernel then runs `flush_tlb_mm()` on arm64
(`tlbi aside1is`), and the emulator takes every virtual cpu out of its translation loop for
it. One such call costs 0.5-1 ms here.

## Time

- Run 17, no flush: a pass of 3570 deletes took 80-170 ms, 22-48 us per delete.
- Run 18, one flush per four deletes: passes of 163-330 ms.
- Run 22, 892 flushes per pass: passes of 550-900 ms, which leaves 100-450 ms for the
  deletes once the flushes are paid: 28-126 us per delete.

So a delete right after a flush, whose kernel loads should all have to walk the page
tables, is not measurably slower than one without a flush.

## Race

Same race in every run (a delete of a process CPU timer against a non-leader exec in the
timer's process), helper exec-ing during the pass:

- with flush: runs 18, 20 and 22 no win in 6.0M deletes, run 21 one win in 0.6M.
- without flush: run 17 no win in 1.71M deletes; runs 9-11 (`timer_settime` instead of
  the delete) five wins in 3.1M calls.

The flush raised nothing and cost half a second per pass. The window is the same few tens
of nanoseconds with and without it.

## What did decide the number of wins

The rate was about 4e-7 per delete in runs 21 and 22, where the helper ran 20 execs per
second through the whole pass. Runs 13-20 wrote all credits at the start of the pass, which
gave one exec per pass (the helper runs one exec cycle per `read()`), and no win at all.
The helper's exec rate times the length of the holds of the racer's virtual cpu is what
a win is made of; a longer pass only helps while execs happen in it.
