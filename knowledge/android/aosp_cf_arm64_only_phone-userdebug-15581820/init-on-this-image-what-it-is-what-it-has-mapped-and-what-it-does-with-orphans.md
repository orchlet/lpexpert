# init on this image: what it is, what it has mapped and what it does with orphans

What the image's init, pid 1, is, which files it has mapped, and what becomes of a process
whose parents have all left. Read as root (the shell user with `/system/xbin/su 0`;
`u:r:su:s0`) and seen from an app, on the kernel of android16-6.12-2025-09_r32. The libraries
of the system are in "The libraries of the system on this image: which an app may read, and how
the C library is built"; how the shell user becomes root is in "The shell user and root on this
image: their domains, what they read and write, and how the one becomes the other".

## What it is

- `/proc/1/exe` is `/system/bin/init`; `/proc/1/attr/current` is `u:r:init:s0`.
- `/proc/1/ns/mnt` is the namespace of the shell user's processes too (`mnt:[...]` is the same
  for both).

## What it has mapped

Files it has mapped, all on device `fe:09` (65033: the system image, `dm-9`), each with the
size of the file and its inode:

- `/system/lib64/bootstrap/libc.so`: 1308992 bytes, inode 20978063;
- `/system/lib64/liblog.so`: inode 20976474;
- `/system/lib64/logwrap.so`: inode 20976485;
- `/system/lib64/libbase.so`: inode 20974941;
- `/system/lib64/libselinux.so`: inode 20977280;
- `/system/bin/bootstrap/linker64`: inode 11401732;
- and hundreds of files under `/dev/__properties__/` (the property areas).

It does not have the C library of the APEX mapped.

The library `liblog.so` of init lies in memory in four pieces: read-only (5 pages),
read-and-run (10 pages, from 0x8000 in the file), read-only, read-and-write (from 0x18000).

## What it does with orphans

Seen from an app:

- A process whose parents have all left gets pid 1 for parent (`PPid: 1` in
  `/proc/self/status`).
- init reaps the children of others, but not always at once.
- Processes of uid 0 that called `waitpid` through the C library of the APEX ran code that had
  been written over the file of that library; pid 1 never did.
