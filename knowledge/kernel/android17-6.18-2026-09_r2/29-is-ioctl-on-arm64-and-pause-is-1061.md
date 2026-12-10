# 29 is ioctl on arm64, pause is 1061, and the numbers 0 to 28 are the io calls, the xattr calls and the fd calls up to inotify

What the kernel of android17-6.18-2026-09_r2 fixes for the numbers of its calls on arm64: 29 is
`ioctl`, and `pause` has no such number nearby (it is 1061). That bionic gives no `SYS_pause` is
the image's (see "bionic's syscall() answers minus one and leaves the reason in errno").

A raw syscall with the number 29 is `ioctl` on arm64 (`pause` has no such number nearby: it is
1061; the numbers 0 to 28 are the io calls, the xattr calls and the fd calls up to inotify).
