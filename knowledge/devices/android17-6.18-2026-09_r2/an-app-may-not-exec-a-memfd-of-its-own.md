# An app may not exec a memfd of its own while the device enforces

A process of the app calls execveat(fd, "", argv, envp, AT_EMPTY_PATH) on a memfd it made with
memfd_create("h", MFD_EXEC) and filled with a small aarch64 executable: while SELinux enforces, the call
ends with errno 13 (EACCES). memfd_create and the write had worked. So with the device enforcing an
executable image smaller than the program's own binary (a static executable of about 800 KB) cannot be
had that way; execveat itself is inside the filter of seccomp (the call returned).

## Once the device is permissive the same call goes through

- `execveat` on the memfd answers errno 0 and the image runs: 4045 to 5364 us of cpu an exec cycle,
  where the program's own binary takes about 20000.
- The kernel log names the permission that was refused:
  `avc: denied { execute_no_trans } for comm="..." path=2F6D656D66643A68202864656C6574656429
  ... scontext=u:r:untrusted_app_34:s0:c124,c256,c512,c768
  tcontext=u:object_r:untrusted_app_34:s0:c124,c256,c512,c768 tclass=memfd_file permissive=1`,
  then `syscall=281 success=yes`. The file of a memfd carries the label of the process that made it,
  and the policy has no rule for the app to execute a file of its own context.
- What a small image costs: with an image of three pages and raw system calls an exec cycle costs 4.2
  to 5.5 ms of guest cpu where the 800 KB binary costs 17 to 34 ms, and a thread that execs makes 61
  cycles a second against 11.
