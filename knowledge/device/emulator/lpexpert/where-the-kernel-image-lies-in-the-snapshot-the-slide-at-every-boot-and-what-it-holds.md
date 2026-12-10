# Where the kernel image lies in the snapshot, the slide at every boot, and what the snapshot holds

What every run starts from, the snapshot of the emulator: where the kernel image lies in its
physical memory, and the alias of an address of the image that follows from it; the slide of
KASLR, one number for a snapshot and the same at every boot of it; and what the free memory
and the caches of the snapshot hold before anything is made. Read as root in a boot, with
kprobes that read memory where the text says so: on the kernels of the releases r35, r38, r39
and r40 of the branch `android16-6.12-2025-09` in the image
`aosp_cf_arm64_only_phone-userdebug-15581820`, and on those of r13 and r2 of
`android17-6.18-2026-09` in the image `aosp_cf_arm64_only_phone-userdebug-17087704`. That the
range of "Kernel code" begins at `_stext`, the link-time address of `_text`, `PAGE_OFFSET` and
the linear map's not being randomized are the kernel's: see "The code of the kernel begins
0x10000 after _text, and a global of the image is reached through the linear map" and "The
linear map is not randomized: `PAGE_OFFSET` and the alias of an address of the image".

## Every run starts from the same snapshot

**One snapshot.** Every run starts from the same snapshot of the device. The kernel is at the
same slide of KASLR in every run, and the state of the kernel at the start, which cache is how
full and what lies where, is nearly the same. The slide belongs to the emulator: an emulator
built again has another one.

## The image lies 2 MiB above the start of RAM

- On the kernel of android16-6.12-2025-09_r38: `/proc/iomem` as root: "System RAM" from
  0x40000000, "Kernel code" from 0x40210000. So the first byte of the image is at 0x40200000,
  and a global of the image is reached through the linear map at `PAGE_OFFSET + (symbol -
  _text) + 0x200000`. The range of "Kernel code" is `_stext`, not `_text`: to take its start
  for the first byte of the image is to be 64 KiB above where meant.
- On the kernel of android16-6.12-2025-09_r39: `/proc/iomem` as root: `Kernel code` is
  `40210000-421dffff`, `System RAM` is `40000000-13fffffff` (4 GiB and a little more, one
  machine of 8 cpus). The image lies at physical `0x40200000`, and for a symbol of the image:

      alias(symbol) = PAGE_OFFSET + 0x200000 + (symbol - _text)

  A write through the alias lands in the image, as the kernel's log shows when a byte it
  reads is changed. A text of this release says that the number is not the 32 MiB of the
  android17 image; the readings on the kernels of that image, below, give 2 MiB: the two
  disagree.
- On the kernel of android16-6.12-2025-09_r40: **The image** lies at physical `0x40200000`,
  2 MiB above the start of RAM: the slide of the image is the same in physical and in virtual
  memory.
- On the kernel of android17-6.18-2026-09_r13: **The image** lies at physical `0x40200000`,
  2 MiB above the start of RAM: the slide of the image is the same in physical and in virtual
  memory. The alias of an address of the image is `PAGE_OFFSET + 0x200000 + address - _text`.
- On the kernel of android17-6.18-2026-09_r2, read as root, in development, from
  `/proc/iomem`: the first "System RAM" begins at 0x40000000 and "Kernel code" at 0x40200000.
  So, for a symbol of the image, `alias(symbol) = PAGE_OFFSET + 0x200000 + (symbol - _text)`.
- On the kernel of android17-6.18-2026-09_r2: **What an app does not know by itself: where the
  bootloader put the image.** It is a constant of the app, read from the device as root, and
  the same at every boot of this image on which it was read; whether a fresh boot puts the
  image elsewhere was not looked at. A device whose bootloader puts the image elsewhere needs
  another number.

## The slide is one number for a snapshot, the same at every boot of it

`RANDOMIZE_BASE`: the image is slid at boot.

- On the kernel of android16-6.12-2025-09_r35: the image lies at the same distance above the
  start of RAM at every boot, and a global of it is written and read at a fixed address
  through the linear map. Measured as root with kprobes that read memory, in eight boots; as
  the app, in four. The register `lr` at the entry of a system call, read by a kprobe, was
  `ffffffd05d436aac` in each of the eight boots: the image lies 0xfdd400000 (63 GiB) above
  its link-time address. The slide is a multiple of 2 MiB (the kernel's: "A global of the
  image is reached through the linear map, whatever the slide"), so the low 21 bits of the
  address of a global are the same at every boot: `&init_task.tasks` was `ffffffd05f80d538`.

  How the slide is had, as root: a kprobe on the entry of a system call of the main thread
  prints `lr=%x30`: the address in it was ffffffd05d436aac in every boot: 0x58 bytes after
  `invoke_syscall` at its slid address, so the slide is the difference with its low 21 bits
  cleared. As the app the slide is had from nowhere: no file of `/proc` gives it (see "A
  pointer of `/proc` printed with `%pK` is hashed while `kptr_restrict` is 0").
- On the kernel of android16-6.12-2025-09_r39: seven boots of this snapshot ended in a kernel
  panic, and each printed `Kernel Offset: 0x1e7da00000 from 0xffffffc080000000` and
  `PHYS_OFFSET: 0x40000000`. (An earlier reading gave `0x1118c00000`; none of the seven
  printed it.) The alias above is made of the start of RAM and of the image's place in it,
  not of the slide: a device whose slide differed from boot to boot would have the same
  alias.
- On the kernel of android16-6.12-2025-09_r40: the slide of this emulator is one number for as
  long as the emulator exists.
- On the kernel of android17-6.18-2026-09_r13: the slide of the kernel is one number for the
  emulator: every panic log prints the same `Kernel Offset`, and the slide read from the
  device through a timer's callback is that same one. The number is not written here: it is
  the emulator's, and an exploit is to read it, not to know it.

## What the snapshot holds

- On the kernel of android16-6.12-2025-09_r35, before anything was written, the first two
  words of `selinux_state` at the alias read `0100000101010101 0000000101000000` in four
  boots: enforcing 1, initialized 1, the policy capabilities 0, 1, 2 and 5 on, the two
  netlink flags of Android on. The sixth and the seventh word were both the slid address of
  `selinux_state` + 0x28. That reading tells that the alias is right without knowing the
  slide.

  The same bytes lie there. Each of these was written through the alias by a store of the
  kernel and read back by a kprobe at the address the kernel uses:

  - `selinux_state`: its first word ffffff8002882100 at the alias and at ffffffd05fa8a6d0.
  - The entry number 20 of `ipv4_net_table`: the pointer `data` of the entry,
    ffffff800260d540, at the alias ffffff800278b7c8.
  - `init_task`: the word at +1600 read through the alias, and the same list read through a
    file that follows a pointer into it.

  As the app the same alias served in four boots, without the slide: the switch of the
  policy, the entry and the list of tasks were reached through it.
- On the kernel of android16-6.12-2025-09_r40: the alias, read once through the emulator with
  the address of `init_task`, held `swapper/0`.
- On the kernel of android17-6.18-2026-09_r2: `alias(selinux_state) - 7` is 0xffffff8002bd9671
  in the snapshot. Eight zero bytes written there turned the policy permissive every time it
  was written: `/sys/fs/selinux/enforce` read "0" after the write, and the audit lines of the
  kernel log say `permissive=1` from then on. Zeros written at the byte 32 MiB higher,
  0xffffff80049d9671, changed nothing.
- On the kernel of android16-6.12-2025-09_r38, what `/proc/pagetypeinfo` said with the cpus
  idle: in DMA32 the free blocks of order one lay 128 to 381 on the unmovable list and 2838
  to 4616 on the movable, and the blocks by kind were 212 unmovable, 1228 movable and 96
  reclaimable; in Normal 17 unmovable. `/proc/buddyinfo` counted 2981 to 4362 blocks of
  order one in DMA32.
- On the kernel of android16-6.12-2025-09_r39, `/proc/slabinfo` as root, before anything was
  made: `posix_timers_cache` 160 active of 160 (5 slabs, all full, nothing free),
  `kmalloc-256` 2691 of 2752 (61 free in 86 slabs), `kmalloc-cg-256` 256 of 256,
  `skbuff_head_cache` 832 of 864, `filp` 13767 of 13888. `/proc/buddyinfo`: zone DMA32 has
  36 free blocks of order 1, zone Normal 130.
