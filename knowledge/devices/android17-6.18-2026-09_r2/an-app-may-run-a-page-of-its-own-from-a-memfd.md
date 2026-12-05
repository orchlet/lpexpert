# An app may not reopen its own memfd through /proc/self/fd

`execve` refuses a binary that is open for writing (ETXTBSY), so the probe of runs 30 to 32
first made a second, read-only descriptor of the memfd: `open("/proc/self/fd/N", O_RDONLY)`
answers **EACCES** for the app. Run 32, as the app: the probe stopped at that call, step 4,
errno 13.

**The conclusion first drawn here did not hold: an app can execute an image of its own that
exists only in a memfd, once the device is permissive.** No second descriptor is needed:
`execveat(fd, "", argv, envp, AT_EMPTY_PATH)` on the descriptor `memfd_create` returned is
not refused with ETXTBSY (runs 44 to 62 made the call that way). What refuses it is SELinux
while the device enforces (EACCES: an-app-may-not-exec-a-memfd-of-its-own.md); permissive,
the image runs (run 50: execveat errno 0; runs 53 to 62: the helpers exec the memfd). So
through the first win the helper of the race is the 800 KB binary of the exploit, and for the
second win it is the small image.

What was tried before that, in runs 30 to 32: `memfd_create` with `MFD_EXEC` and without a
flag, the image written with `write` and through a shared mapping (one of the two is enough
to fill the file), and `open` through the magic link, which is where that probe ended. That
reopen is not needed. `fcntl(F_SETFL)` cannot take write access from a descriptor.

**The first version of this document was wrong.** It said that run 30 had shown the image
running once. Run 30 printed nothing from the probe; run 31 printed a record without a step
or an errno and no first report; run 32 printed step 4 and errno 13. No exec of the page was
ever reached on the device. The line of run 30 was read as the page having run because the
probe of that run kept no reason.

What the three runs do show about a helper that is not this process itself:

- The stderr of a grandchild is not in the report of the run (runs 30 to 32). A failure of a
  helper is to be sent back through a pipe.
- With the helpers exec-ing the 800 KB binary: 9.2 to 9.6 execs in a 195 ms pass, at 18.0 to
  18.8 ms of guest cpu per cycle (runs 29 to 32).
