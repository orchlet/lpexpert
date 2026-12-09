# A global of the image is reached through the linear map on android16-6.12-2025-09_r35, whatever the slide

The image lies at the same distance above the start of RAM at every boot, and a global of it
is written and read at a fixed address through the linear map. Measured as root with kprobes
that read memory, in eight boots; as the app, in four.

## The slide

The register `lr` at the entry of a system call, read by a kprobe, was `ffffffd05d436aac` in
each of the eight boots: the image lies 0xfdd400000 (63 GiB) above its link-time address
`0xffffffc080000000`. The slide is a multiple of 2 MiB, so the low 21 bits of the address of
a global are the same at every boot: `&init_task.tasks` was `ffffffd05f80d538` where the
symbol table has `ffffffc08240d538`.

## The alias

    alias(symbol) = 0xffffff8000000000 + 0x200000 + (symbol - 0xffffffc080000000)

Before anything was written, the first two words of `selinux_state` at the alias read
`0100000101010101 0000000101000000` in four boots: enforcing 1, initialized 1, the policy
capabilities 0, 1, 2 and 5 on, the two netlink flags of Android on. The sixth and the seventh
word were both the slid address of `selinux_state` + 0x28. That reading tells that the alias
is right without knowing the slide.

The same bytes lie there. Each of these was written through the alias by a store of the
kernel and read back by a kprobe at the address the kernel uses:

- `selinux_state` (link-time 0xffffffc08268a6d0): its first word ffffff8002882100 at the alias
  and at ffffffd05fa8a6d0.
- The entry number 20 of `ipv4_net_table` (link-time 0xffffffc08258b360): the pointer `data`
  of the entry, ffffff800260d540, at the alias ffffff800278b7c8.
- `init_task` (link-time 0xffffffc08240cf00): the word at +1600 read through the alias, and
  the same list read through a file that follows a pointer into it.

As the app the same alias served in four boots, without the slide: the switch of the policy,
the entry and the list of tasks were reached through it.

## An array of zeros of the image

`__dump_skip.zeroes`, at link-time 0xffffffc082681c40, is 4096 bytes that were all zero at
the boot in each of the eight boots (read through the alias before anything was made) and
held what was written into them and nothing else (the words not zero were counted after:
only those written).

## How the slide is had, as root

A kprobe on the entry of a system call of the main thread prints `lr=%x30`: the address in
it was ffffffd05d436aac in every boot: 0x58 bytes after `invoke_syscall` at its slid address
(link-time 0xffffffc080036a54), so the slide is the difference with its low 21 bits cleared.
As the app the slide is had from nowhere: no file of `/proc` gives it (see "A pointer of
`/proc` printed with `%pK`").
