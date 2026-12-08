# A thread with fsuid 0 and no capability reads a file of root of mode 600 once the directory of the app is searchable by others

Shown as the app, with the device permissive (the enforcing byte of `selinux_state` cleared by
a write of the kernel): a thread of the app that still had its uid and no capability, and
whose cred had its `fsuid` and `fsgid` cleared by a write, opened and read a file of root
(mode 600, root:root, under the directory of the app). A thread of the same app whose cred
was not touched got `Permission denied` from the same open under the same conditions.

- The mode bits of the file are matched against the `fsuid` of the thread: with 0 the thread
  is the owner, and the owner's bits alone decide; no capability is asked
  (`generic_permission()`, `fs/inode.c`).
- **The way to the file.** `/data/user/0/io.lpexpert.runner` is 700 of the app at the start
  and its `files` 777; the app, their owner, made both 711 with `chmod`, which the policy
  allows while the device enforces
  (the-app-may-change-a-nice-value-a-mode-and-send-a-signal.md). The directories above,
  `/data`, `/data/user` and `/data/user/0`, were passed by that thread as well, so on this
  image each is searchable by others or has root for owner. By the mode bits alone, while the
  directory of the app is 700 a thread with `fsuid` 0 and no capability cannot reach the file
  under it: that was not tried.
- The line `Uid:` of `/proc/self/status` read by that thread still showed the app's uid
  (proc-self-status-prints-the-ids-of-the-group-leader-to-every-thread.md).
- Not tried: a file of root in a directory that belongs to another user and is not searchable
  by others; a file that needs a capability or a key looked up by uid.
