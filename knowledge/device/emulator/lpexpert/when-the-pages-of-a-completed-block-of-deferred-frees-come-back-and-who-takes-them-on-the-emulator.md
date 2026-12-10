# When the pages of a block of deferred frees come back, and who takes them, on the emulator

What the emulator showed of the slab pages that a completed block of deferred frees
(`kfree_rcu`) gives back, watched through `SUnreclaim` of `/proc/meminfo`: when they come back
after the block completes, which cpu takes them, and that allocations made right after the
free cost no new slab memory. That the app reads `/proc/meminfo` is the image's ("What the
policy lets an app read and call while it enforces, and what it refuses"); how a block frees,
and how the lists of SLUB hand a freed slab back, is the kernel's ("kfree_rcu() does not free
one grace period later", under android17-6.18-2026-09_r2; "How a krcp block and SLUB's lists
hand a freed posix-timer slab back to the page allocator"). Measured on the kernel of
android17-6.18-2026-09_r13 in the image `aosp_cf_arm64_only_phone-userdebug-17087704`.

## The watch of `SUnreclaim`

`/proc/meminfo` is read by the app, and `SUnreclaim` can be read every few milliseconds. A
slab page freed is a change of 8 KiB there, under the noise of the rest of the system: of
four watches, one saw its page and three did not.

## When the pages come back

- **A full block of deferred frees is not on time.** `SUnreclaim` of `/proc/meminfo` dropped
  26 to 198 ms after the `kfree_rcu` records completed the block in four cycles, and in the
  others was not seen within 250 to 508 ms.
- A completed `kfree_rcu` block of 1000 POSIX timers freed its slab pages 36 ms after the
  last delete (`SUnreclaim` fell 320 KB in one step); a block of ~500 freed about 100 ms
  after its deletes, because the leftover bulk node of the previous block fills first.
- The model of "How a krcp block and SLUB's lists hand a freed posix-timer slab back to the
  page allocator" was borne out by the contrary case: a slab pushed onto the cpu-partial
  list with no free after it ended empty and frozen on the worker's cpu-partial list, and its
  page never reached the allocator in 525 cycles.

## Who takes the freed pages

- **Who takes the freed pages**: of 14 cycles in which a freed page was taken, allocations
  on cpu 1, the cpu that had queued the records, took the page in 9.
- 500 new timers created right after that free cost **no** new slab memory: allocations are
  served from the pages just freed and from retained partial slabs. What is allocated to take
  a freed slab page must therefore be **net-new**, objects never freed (fresh sockets
  each cycle, options installed once), because freeing and re-allocating objects of the same
  cache refills the partial lists and shields the very page it hunts. Allocations that
  re-used their sockets over ~150 cycles never once took the freed page.
