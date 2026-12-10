# What tracing costs as root on the emulator

What tracing costs as root, on the emulator: opening an event of perf on each number of a
tracepoint, making instances of tracefs and writing their filters, and the system's own tool
of sampling on a tracepoint. That root may open an event of perf, and that the image ships
`simpleperf`, is the image's ("The shell user and root on this image: their domains, what they
read and write, and how the one becomes the other"); which numbers `perf_event_open` takes is
the kernel's ("The tracepoints of the allocator: kmem_cache_alloc is 314 and kmalloc is 315,
the fields of their records, and a record of kmem_cache_alloc as the ring gives it"). Measured
as root, on the kernel of android17-6.18-2026-09_r2 in the image
`aosp_cf_arm64_only_phone-userdebug-17087704`, and on the kernels of
android16-6.12-2025-09_r38 and android16-6.12-2025-09_r39 in the image
`aosp_cf_arm64_only_phone-userdebug-15581820`.

- On the kernel of android17-6.18-2026-09_r2, as root, over the 1243 numbers of tracepoints
  that `perf_event_open` takes: **Each number costs about 80 ms**, 1243 numbers in 101.7 s. A
  search that does not know the number is to start near it, and is to expect a grace period
  per number.
- On the kernel of android16-6.12-2025-09_r38, as root: making two instances of tracefs and
  writing their filters takes 620 ms.
- On the kernel of android16-6.12-2025-09_r39, the system's own tool records on the same
  tracepoint: `simpleperf record -e kmem:kmem_cache_alloc -- /system/bin/toybox --version`
  took 1426 samples, all in `__traceiter_kmem_cache_alloc`, and took 19 s.
