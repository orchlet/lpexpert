# The app is refused the enforce file of selinuxfs while the policy is enforced

`open("/sys/fs/selinux/enforce", O_RDONLY)` from `untrusted_app` answers `EACCES` (13) while
the device enforces. It is the policy and not the mode bits or a missing mount: the kernel's
log has, for each try, `avc: denied { read } for comm="..." name="enforce" dev="selinuxfs"
... permissive=0`.

- Read as the app, over half a minute in which a program tried about seventy times: every try
  answered 13.
- The file tells whether the device enforces: the open succeeds only from the moment the
  policy does not enforce. Each failed try is logged by the kernel, and after a few hundred
  the log says `audit: rate limit exceeded`.
- What the file shows once the device does not enforce is in
  zeroing-selinux-state-lets-the-app-read-what-the-policy-refused.md.
