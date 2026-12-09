# An entry of a sysctl table of the image prints the bitmap its data pointer names, at every read

A file under `/proc/sys` that prints 8192 bytes from whatever address a pointer of the image
names: a way to read memory through the linear map with `open()` and `read()` only. Measured
as root in three boots, then as the app in four.

## The table

`ipv4_net_table` (net/ipv4/sysctl_net_ipv4.c) is at link-time address 0xffffffc08258b360: an
array of `struct ctl_table`, 121 of them in the source, 56 bytes each (the types listing): the
pointer to the name at +0, the pointer `data` at +8, `maxlen` (32 bits) and the mode (16 bits
of the next word) at +16, the handler at +24. The array lies in the image and is the one the
kernel uses: read through the alias as root, its pointers were the slid ones.

## The entry

Number 20, counted from 0, is the entry of `ip_local_reserved_ports`: `maxlen` 65536, mode
0644, handler `proc_do_large_bitmap` (link-time 0xffffffc0800e3354). Its `data` names the
bitmap of 65536 bits of the network namespace made first, ffffffd05fabed20 in one boot. A
count of the source had put the entry at 21: the table is read back for the entry whose handler
and length are these.

## What the file does

The handler takes `data` again at each call (`bitmap = *(unsigned long **) table->data`,
kernel/sysctl.c) and prints the set bits of the bitmap as ranges, `a-b,` each, in one read.
Root wrote the address of `&init_task.tasks.prev` through the alias into the pointer: the next
`read()` of `/proc/sys/net/ipv4/ip_local_reserved_ports` brought 8192 bytes from there, as
ranges of bits, and each later read brought the bytes as they were at that moment (a process
made between two reads was in the second and not in the first). The read allocates the size
asked, with `kvzalloc()`, and a read that begins at an offset that is not 0 brings nothing:
one read of 64 KiB, and no more (read in fs/proc/proc_sysctl.c and kernel/sysctl.c).

As the app, with the policy permissive, the same file was read the same way in four boots;
whether the app may read it while the policy enforces was not asked.

## What is left behind

The entry keeps naming what was written into it: the file answers those bytes until the boot
ends, and a write by root to the file would write there (read in the handler, not made).
