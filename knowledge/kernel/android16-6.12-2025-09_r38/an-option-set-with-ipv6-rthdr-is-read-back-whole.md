# An option of 184 bytes set with IPV6_RTHDR is read back whole by getsockopt()

On this kernel `getsockopt()` gives back an option of 184 bytes that was set with `IPV6_RTHDR`
whole: 184 bytes, its header as it was set.

- An option of 184 bytes set with `IPV6_RTHDR` is read back whole by `getsockopt`: 184
  bytes, its header as it was set.
