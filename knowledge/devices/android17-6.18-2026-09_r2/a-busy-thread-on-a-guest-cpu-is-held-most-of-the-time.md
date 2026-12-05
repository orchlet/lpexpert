# A busy thread on a guest cpu is without its cpu most of the time, in short holds

Shown by run 20 (app, exploit reading the virtual counter `cntvct_el0` in a plain loop for 10 s,
pinning one thread to each of cpus 4..7, nothing else of the exploit on those cpus). Per thread:

| hold | per second | mean | share of the 10 s |
|---|---|---|---|
| 20-100 us | 5.4k-6.9k | 39 us | 21-27 % |
| 0.1-1 ms | 0.85k-1.14k | 250 us | 20-28 % |
| 1-10 ms | 45-70 | 2.3 ms | 11-24 % |
| 10 ms and more | 1.5-6 | 19-29 ms | 4-12 %, longest 108-132 ms |

A turn of the loop itself is 2.5-3.8 us, so holds under 2 us cannot be counted this way; holds of
5-20 us were 7.2k-8.5k per second and 7-9 % of the time. The guest timer tick is 250 per second.
The same holds hit syscalls: 2.7 % of 489k `timer_delete` calls per thread took over 150 us, 0.17 %
over 1 ms.

Consequences:
- A guest thread that must be delayed at a chosen point by the emulator cannot rely on guest means
  (interrupts off and a spinlock keep everything guest-made out); only these holds do it, and they
  start at random points: the chance per syscall is the length of the critical stretch divided by the
  few microseconds of the call.
- Whether other vCPU threads run during a hold of one thread was not measured. Races that need
  another cpu to progress while this one is held (run 20: 1.96M tries with the critical stretch of
  about half a microsecond) showed no win, which suggests the holds often stop several vCPUs at once
  or are short relative to what the other cpu has to do.
- A `mprotect` over more than 65536 pages (whole-address-space flush) costs about 90 us here, since
  the emulator waits for every other virtual cpu to run the flush.
- One exec cycle of the exploit binary (`execve` of `/proc/self/exe` from a thread): 35-47 ms.
