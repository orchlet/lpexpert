# 29 is ioctl on arm64, and the app is refused it on a pipe

A raw syscall with the number 29 is `ioctl` on arm64 (`pause` has no such number nearby: it is
1061; the numbers 0 to 28 are the io calls, the xattr calls and the fd calls up to
inotify). bionic gives no `SYS_pause`; a wait for a signal is `ppoll` with no descriptor and
no timeout.

The kernel log of run 33 shows what such a call does for the app: `syscall(29, 0, 0)` is
`ioctl(0, FIONREAD, NULL)` on stdin, a pipe of the runner, and SELinux refuses it in
enforcing: `avc: denied { ioctl } for comm="libexploit.so" path="pipe:[...]" ... ioctlcmd=0x0
... tclass=fifo_file permissive=0`, `exit=-13`. The call returns at once, so a loop meant to
sleep spins, and each turn adds two audit records (`audit: rate limit exceeded` follows).

What it cost there: the leader of every helper image made that loop on the cpu where the next
image execs: 21.0 to 22.6 ms of cpu per exec cycle where runs 29 to 32 had 18.0 to 18.8, and
8.6 execs per pass where they had 9.2 to 9.6.

The calls on pipes that the exploit makes otherwise pass for the app: `poll` (ppoll) and
`fcntl` on the control and status pipes of a helper, in every round of every run.
