# The libraries of the system on this image: which an app may read, and how the C library is built

The libraries of the system as the app's process found them: the C library of the APEX, which
the app may read, and how it is built; the linker and its configuration; and the C library of
the bootstrap, which the app may not read. Found as the app, and read by the shell user where
the text says so, on the kernel of android16-6.12-2025-09_r32. What init has mapped is in "init
on this image: what it is, what it has mapped and what it does with orphans"; what the policy
refuses to an app is in "What an app may read and open on this image while the policy
enforces, and what is refused to it with errno 13".

## The C library of the APEX

`/apex/com.android.runtime/lib64/bionic/libc.so`: 1308992 bytes, device 1050528 (`7:416`),
inode 24. The app may open it for reading, and map it with the right to run (`mmap` with
`PROT_EXEC`). It has 11 program headers and 1485 dynamic symbols. Its loadable pieces: at 0,
read-only, 0x5634c bytes; at 0x58000, to be run, 0x9cc10 bytes; at 0xf8000 and 0xfc000,
read-and-write (0x3ee8 and 0x5a8 bytes). A place in the file is the same as the address it has
when the library is loaded.

`waitpid` and `waitid` in it are 8 bytes each, followed by eight zero bytes: `waitpid` is
`mov x3, xzr ; b`, a branch to an entry of the PLT, which is `adrp x16 ; ldr x17,
[x16, #0xa8] ; add x16, x16, #0xa8 ; br x17`. `wait4` is a system call of 24 bytes.

## The linker and its configuration

`/apex/com.android.runtime/bin/linker64`: 2522360 bytes, mode 755, uid 0;
`/linkerconfig/ld.config.txt`: 265588 bytes, mode 644, uid 0 (both read by the shell user).

## The C library of the bootstrap

`/system/lib64/bootstrap/` and what is under it: the app may not read them (`errno 13`, and
the refusal `{ search }` in the log). Its `libc.so` is as many bytes as the one of the APEX,
and another file.

`/system/lib64/bootstrap/` holds real files, each `u:object_r:system_bootstrap_lib_file:s0`:
`libc.so` (1308992 bytes), `libclang_rt.hwasan-aarch64-android.so` (1244016), `libdl.so`
(50832), `libdl_android.so` (34744), `libm.so` (265352), and a directory `hwasan`. There is
no `lib64/` under it.

The mount table has two mounts of the runtime APEX: `/bootstrap-apex/com.android.runtime`
(`7:48`) and `/apex/com.android.runtime` (`7:416`). The two C libraries are two files of the
same size: `/system/lib64/bootstrap/libc.so` (device 65033, inode 20978063) and
`/apex/com.android.runtime/lib64/bionic/libc.so` (device 1050528 = `7:416`, inode 24).
