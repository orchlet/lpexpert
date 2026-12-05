# An app may not exec a memfd of its own while the device enforces

A child of the exploit, in the domain of the app, calls execveat(fd, "", argv, envp,
AT_EMPTY_PATH) on a memfd it made with memfd_create("h", MFD_EXEC) and filled with a small
aarch64 executable: while SELinux enforces, the call ends with errno 13 (EACCES).
memfd_create and the write had worked. So with the device enforcing a helper image smaller
than the exploit's own binary (a static executable of about 800 KB) cannot be had that way;
execveat itself is inside the filter of seccomp (the call returned).

Shown by run 44, as the app: "helper image: this binary (the memfd: 0 reports, execveat
errno 13, the child: exit status differs from 0)", and by the first lines of every run after
(45 to 62).

## Once the device is permissive the same call goes through

- Run 50: "execveat errno 0 permissive (the first report came)". Runs 53 to 62: "helper
  image: the memfd, 5 execs, 4045 to 5364 us of cpu a cycle (this binary: about 20000)".
- The kernel log names the permission that was refused (run 55, the probe made permissive):
  `avc: denied { execute_no_trans } for comm="libexploit.so" path=2F6D656D66643A68202864656C6574656429
  ... scontext=u:r:untrusted_app_34:s0:c124,c256,c512,c768
  tcontext=u:object_r:untrusted_app_34:s0:c124,c256,c512,c768 tclass=memfd_file permissive=1`,
  then `syscall=281 success=yes`. The file of a memfd carries the label of the process that
  made it, and the policy has no rule for the app to execute a file of its own context.
- What it gave the race: with the small image (three pages, raw system calls) a cycle of a
  helper cost 4.2 to 5.5 ms of guest cpu where the 800 KB binary costs 17 to 34 ms, and the
  helpers made 21.7 execs a pass and 61 a second against 5.7 and 11 (run 53). So the first
  win is always to be had with the big binary as the image, and the small one serves the
  second.
