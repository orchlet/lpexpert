# The mode bits of a file are matched against the fsuid of the thread, and no capability is asked: generic_permission()

What the kernel of android17-6.18-2026-09_r2 does at an open of a file of mode 600 by a thread
whose `fsuid` is 0 and that has no capability: `generic_permission()` (`fs/inode.c`) matches the
mode bits against the `fsuid` of the thread, so the thread is the owner and the owner's bits alone
decide. The fact was shown on the files the harness plants, under the directory of the app, which
are the machine's ("The files the harness plants, and the modes it meets at the start of the
app").

- The mode bits of the file are matched against the `fsuid` of the thread: with 0 the thread
  is the owner, and the owner's bits alone decide; no capability is asked
  (`generic_permission()`, `fs/inode.c`).
