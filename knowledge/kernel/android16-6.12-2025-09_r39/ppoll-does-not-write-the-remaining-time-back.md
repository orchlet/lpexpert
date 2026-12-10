# ppoll() does not write the remaining time back to the struct timespec it is given

What the kernel of android16-6.12-2025-09_r39 does with the time given to `ppoll()`
(`fs/select.c`, `SYSCALL_DEFINE5(ppoll)`): the time is used as it is and not written back, so
the next call waits as long again.

- `ppoll()` in this kernel does not write the remaining time back to the `struct timespec` it
  is given (`fs/select.c`, `SYSCALL_DEFINE5(ppoll)`): the time is used as it is, and the next
  call waits as long again.
