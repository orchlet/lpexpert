# The number of the tracepoint `kmem/kmem_cache_alloc`

What the build of the kernel of android17-6.18-2026-09_r13 fixes: the id of the tracepoint
`kmem/kmem_cache_alloc` under `/sys/kernel/tracing`, handed out in registration order at boot and
the same at every boot.

- The tracepoint id of `kmem/kmem_cache_alloc` is **314**, read as the shell user from
  `/sys/kernel/tracing/events/kmem/kmem_cache_alloc/id`. The ids are handed out in
  registration order at boot and are the same at every boot of this kernel, so an app, which
  cannot read tracefs, may carry the number.
