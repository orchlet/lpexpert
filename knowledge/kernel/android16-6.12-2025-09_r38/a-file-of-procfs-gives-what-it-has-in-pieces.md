# A file of procfs gives what it has in pieces

How a file of procfs answers one `read()` on this kernel: one `read()` of 1 MiB on
`/proc/slabinfo` did not bring the line of a cache that the file has; read to its end in a
loop, the line came.

- **A file of procfs gives what it has in pieces.** One `read()` of 1 MiB on
  `/proc/slabinfo` did not bring the line of a cache whose counts `/sys/kernel/slab/<cache>/`
  gives; read to its end in a loop, the line came.
