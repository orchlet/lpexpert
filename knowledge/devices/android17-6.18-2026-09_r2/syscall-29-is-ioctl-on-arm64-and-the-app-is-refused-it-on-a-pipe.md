# 29 is ioctl on arm64, and the app is refused it on a pipe

A raw syscall with the number 29 is `ioctl` on arm64 (`pause` has no such number nearby: it is
1061; the numbers 0 to 28 are the io calls, the xattr calls and the fd calls up to
inotify). bionic gives no `SYS_pause`; a wait for a signal is `ppoll` with no descriptor and
no timeout.

The kernel log shows what such a call does for the app: `syscall(29, 0, 0)` is
`ioctl(0, FIONREAD, NULL)` on stdin, a pipe of the runner, and SELinux refuses it in
enforcing: `avc: denied { ioctl } for comm="..." path="pipe:[...]" ... ioctlcmd=0x0
... tclass=fifo_file permissive=0`, `exit=-13`. The call returns at once, so a loop meant to
sleep spins, and each turn adds two audit records (`audit: rate limit exceeded` follows).

What a spinning thread costs: one that spins that way on the cpu where another thread execs costs
the exec cycle 3 ms more, 21.0 to 22.6 ms of cpu per cycle where a sleeping one leaves 18.0 to 18.8,
and 8.6 execs per pass where it leaves 9.2 to 9.6.

The calls on pipes that pass for the app: `poll` (ppoll) and `fcntl`.
