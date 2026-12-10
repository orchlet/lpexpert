# A global of the image is reached through the linear map, whatever the slide

A global of the image is reached through the linear map, at an address made of where the image
sits in memory and of the address the symbol table has; what the kernel of
android16-6.12-2025-09_r35 fixes is that the slide is a multiple of 2 MiB, so the low 21 bits
of the address of a global are those of its link-time address, and that the image has an array
of zeros, with its link-time address and its size. The value of the slide, the addresses moved
by it and the boots counted in the text are facts of the machine ("Where the kernel image lies
in the snapshot, the slide at every boot, and what the snapshot holds").

## The slide

The slide is a multiple of 2 MiB, so the low 21 bits of the address of a global are the same
at every boot: `&init_task.tasks` was `ffffffd05f80d538` where the symbol table has
`ffffffc08240d538`.

## An array of zeros of the image

`__dump_skip.zeroes`, at link-time 0xffffffc082681c40, is 4096 bytes that were all zero at
the boot in each of the eight boots (read through the alias before anything was made) and
held what was written into them and nothing else (the words not zero were counted after:
only those written).
