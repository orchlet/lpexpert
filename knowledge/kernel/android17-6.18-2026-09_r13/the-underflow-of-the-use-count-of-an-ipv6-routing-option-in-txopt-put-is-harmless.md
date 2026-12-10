# The underflow of the use count of an IPv6 routing option in `txopt_put` is harmless

What the kernel of android17-6.18-2026-09_r13 prints at the exit of a process that holds an IPv6
routing option: the underflow of the use count in `txopt_put`, which is harmless.

- A use count of an IPv6 routing option at zero, put at the exit of the process that holds
  it, leaves `refcount_t: underflow; use-after-free` in `txopt_put` in the log; it is
  harmless.
