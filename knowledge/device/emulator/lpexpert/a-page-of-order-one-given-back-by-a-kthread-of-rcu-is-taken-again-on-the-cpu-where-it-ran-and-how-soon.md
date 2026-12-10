# A page of order one given back by a kthread of RCU: where it is taken again, and how soon

What becomes of a page of order one that a kthread of RCU gives back, on the emulator: on
which cpu the kthread ran, how soon a thread on that cpu took the page again, how soon the
list of the cpu was drained to the buddy allocator, and how many pages come back at the end of
a grace period with the caller's. That a page freed goes to the list of the cpu that frees it,
and is taken by the next allocation of that order on that cpu, is the kernel's ("A page that is
freed goes to the list of the cpu that frees it, and is taken by the next allocation of that
order on that cpu", "A page of order one given back by a kthread of RCU on a cpu is taken
again on that cpu"). Measured as root in a boot, with a trace of the pages, on the kernels of
android16-6.12-2025-09_r38 and android16-6.12-2025-09_r39 in the image
`aosp_cf_arm64_only_phone-userdebug-15581820`.

## On the kernel of android16-6.12-2025-09_r38

- **A page of order one given back by `rcuop/3` was taken again 0.9 to 4.0 ms later (31 ms
  once) by a thread making 256-byte objects on the cpu the kthread ran on**, with the cpus
  idle; that thread then made its 32 objects in the page in 0.8 to 3 ms. `rcuop/3` ran on
  cpu 1 in four cases and on cpu 0, cpu 5 and cpu 6 in one each: it is bound to no cpu.
  No page of order one was taken from a block of another kind, and the page left a cpu
  list from the list of the unmovable the one time it left one.
- **A kthread of RCU woken while at least five of the eight cpus were idle ran on an idle
  cpu each time (cpu 3, 5, 7 and 2), and the page of order one it gave back was taken again
  by the thread on that cpu 17 to 21 ms later.** In the same batch it gave back eight pages
  more in 0.1 ms, and that thread took them before the first. What a cpu cost in a measure
  of a `gettid` just before does not say where the kthread goes: it ran on the costliest
  cpu of one measure and on an idle cpu of others.

## On the kernel of android16-6.12-2025-09_r39

Measured: the page was freed before any allocation made after the grace period returned (the
object whose free gives it back was the last callback queued), on cpu 6, where the callback
kthread ran; in the same window `rcuop/2` freed 159 order-1 pages and `rcuop/6` 20 (the
system's callbacks, released by the same grace period), and the page was still taken by a
thread on cpu 6, as the fourth new slab it asked for. The pages freed on another cpu's list
did not come before it.

In three other boots, in five cycles: the callback kthread of cpu 0 (`rcuop/0`) ran on cpu 4
in four of them and on cpu 3 in one, and, in the two whose trace of the pages was kept, freed
the order-1 page 35 and 117 ms after the dying task had been parked; the thread of that cpu
took it 3 and 6.7 ms later, as the second new slab it asked for. So the cpu is not the same
from one boot to the next: a thread has to sit on every cpu for one of them to be the first
to ask that cpu for a page of that order.

The list is not kept for long. In one cycle `rcuop/0` freed an order-1 page on cpu 2, and
200 ms later `rcuop/2`, freeing pages on that cpu, drained the cpu's list to the buddy
allocator (`mm_page_pcpu_drain`: the list was over its mark); 550 ms after that a thread of
`binder` on cpu 4 had the two pages with two allocations of order 0 (`GFP_NOWAIT`). Nothing
had asked cpu 2 for a page in those 200 ms. Where a thread of the test sat ready on that
cpu, the page was had 0.6 and 1.2 ms after it came back.

An order-1 page that came back in the last second of `vendor.dumpstate-default` was taken
by another allocator of the system (once in three boots); in the cycles made while the service
ran otherwise the page was still had by the thread that waited for it.

## On the kernel of android16-6.12-2025-09_r39: how many pages come back

Shown in the trace of the order-1 pages freed and taken in the window of a grace period. The
counts of that trace:

| measure | order-1 pages freed | taken | what ran |
|---|---|---|---|
| first, before any warning | 43 | 62 | `init`, `rcuop/4` 31, `rcuop/6` 10 |
| after the first warning | 546 | 51 | `rcuop/0` 514 |
| | 560 | 113 | `rcuop/0` 497, `lsof` 27 |
| | 962 | 311 | `rcuop/0` 959, `lsof` 251 |
| | 22 | 263 | `lsof` 168, `screencap` 44 |
| | 537 | 110 | `rcuop/0` 488, `ip` 48 |
| | 928 | 46 | `rcuop/0` 928 |

In another such window 635 order-1 pages were freed and 316 taken. So a page that comes
back at the end of a grace period is one of hundreds that come back in that same moment.
