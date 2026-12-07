# An app may run an image of its own from a memfd, and may not reopen the memfd through /proc/self/fd

`execve` refuses a binary that is open for writing (ETXTBSY), so a second, read-only descriptor of the
memfd was tried: `open("/proc/self/fd/N", O_RDONLY)` answers **EACCES** for the app (the probe stopped
at that call, step 4, errno 13).

No second descriptor is needed. `execveat(fd, "", argv, envp, AT_EMPTY_PATH)` on the descriptor
`memfd_create` returned is not refused with ETXTBSY. What refuses it is SELinux while the device
enforces (EACCES: an-app-may-not-exec-a-memfd-of-its-own.md); once the device is permissive, the image
runs. `memfd_create` with `MFD_EXEC` and without a flag both work, and the image is filled with `write`
or through a shared mapping (one of the two is enough). `fcntl(F_SETFL)` cannot take write access from
a descriptor.

The stderr of a grandchild is not in the report of the run: a failure of a process two levels down is
to be sent back through a pipe.
