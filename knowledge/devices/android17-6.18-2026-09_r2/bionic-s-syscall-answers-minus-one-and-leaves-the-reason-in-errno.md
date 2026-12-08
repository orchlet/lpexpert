# bionic's syscall() answers -1 and leaves the reason in errno

`syscall(number, ...)` of bionic is a wrapper: when the kernel answers an error, the
function answers -1 and stores the kernel's value in `errno`, as the libc functions do.

- Read as the app: a program that compared the answer of `syscall(SYS_clock_nanosleep, ...)`
  with -4 and with -3 found neither in 397378 calls: every one had answered -1. The libc
  form (`clock_nanosleep()`) answers the kernel's value directly (-4, -3) instead.
- So a caller written with `syscall()` tests -1 and `errno` (set to 0 before the call) for
  the error it wants.
