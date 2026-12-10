# A pointer of `/proc` printed with `%pK` is hashed while `kptr_restrict` is 0

What the kernel of android16-6.12-2025-09_r35 prints for a pointer of `/proc` with `%pK` at each
value of `kptr_restrict`, as root set the value and read a line of `/proc/net/unix`. The value at
the boot is the image's ("What the image is and what it sets at boot: the build, the sysctls, the
command line in part, and the modules"), and the writes by root are the means of the measurement.

## A pointer printed with `%pK`

Root wrote 0 to `/proc/sys/kernel/kptr_restrict` and read the line of a Unix stream socket of
its own in `/proc/net/unix`: the address of the socket came as `00000000912f993b`, a hash.
With 1 there, read by root (which has `CAP_SYSLOG`), the same line printed `ffffff80c88d1680`.
So the file gives an address only to a reader that has `CAP_SYSLOG` and a hash to every other,
whatever the setting; and at 2 nothing of it is printed (read in lib/vsprintf.c, not measured).
