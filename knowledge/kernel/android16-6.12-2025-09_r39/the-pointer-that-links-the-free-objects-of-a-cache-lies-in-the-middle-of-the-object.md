# The pointer that links the free objects of a cache lies in the middle of the object

What the kernel of android16-6.12-2025-09_r39 fixes for a free object of a cache made with
neither a constructor nor `SLAB_TYPESAFE_BY_RCU`/`SLAB_POISON`, read in `mm/slub.c` and shown
on an object of `posix_timers_cache`: the pointer that links the free objects lies at
`object_size / 2` rounded down and is stored encoded, so the second half of a free object is not
zero.

- The pointer that links the free objects of a cache lies in the middle of the object here.
  Read in `mm/slub.c` (`calculate_sizes()`: with neither a constructor nor
  `SLAB_TYPESAFE_BY_RCU`/`SLAB_POISON`, the offset is `object_size / 2` rounded down), and
  shown when the timer queue of a dead task was walked through an object of
  `posix_timers_cache` (256 bytes) that was still free: the address of the fault was the
  qword at offset 128 of the object, and it was not an address of the kernel (the pointer is
  stored encoded, and it read differently in two boots). So the second half of a free object
  of such a cache is not zero, and its qwords are not what a zeroed object would have.
