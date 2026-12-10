# What the kernel answers by itself to a call of a process of the app: EPERM and EINVAL, which are not the EACCES of the policy

What the kernel of android16-6.12-2025-09_r40 answers by its own checks and by what is not built to
a process of the app: vsock EPERM, `userfaultfd` EPERM, `unshare` EINVAL for a user namespace and
EPERM for the others, the seals of a memfd EPERM, and `madvise(MADV_COLLAPSE)` EINVAL. The EACCES of
the text are refusals of the policy and the Internet permission is what the image grants the app:
both are the image's ("What an app may call on this image while the policy enforces, and what is
refused to it").

- **Sockets.** INET and INET6 work: the app holds the Internet permission, without which the
  kernel answers EPERM. Unix sockets work, and netlink of the route family. Packet sockets,
  netlink of the user family and AF_ALG answer EACCES; vsock EPERM.
- **Refused, each measured:** `bpf` (EACCES), `perf_event_open` (EACCES), `userfaultfd`
  (EPERM), `unshare` (EINVAL for a user namespace, of which GKI has none, and EPERM for the
  network namespace and a mount namespace), `fsetxattr` (EACCES), the seals of a memfd
  (EPERM), `madvise(MADV_COLLAPSE)` (EINVAL).
