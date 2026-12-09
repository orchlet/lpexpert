# A single process of the app takes the context of the shell domain once the policy is permissive

Measured as the app, in five boots, each after the enforcing switch of SELinux was cleared by a
write of the program itself (`/sys/fs/selinux/enforce` then read "0" from a process of the app;
while the device enforces, the file is refused to the app: what-an-app-meets-on-this-device.md).

- **The change of context.** A process of the app forked for it, alone in its thread (its
  parent waited for it), opened `/proc/self/attr/current` to read and write, wrote
  `u:r:shell:s0` (13 bytes, with the final zero), sought to the start and read
  `u:r:shell:s0` back. Its uid stayed 10116.
- **What it reads from there.** A file owned by the uid of the app and gid 0, mode 644, under
  `/data/local/tmp/lpx` (777, of root), of a type that the domain `untrusted_app` may not read:
  its 32 bytes, in each of the five boots. The file is of the harness of the test.
- **The kernel's log** prints denials with `permissive=1` from then on, for processes of the
  framework as for the app (`avc: denied { open } ... scontext=u:r:permissioncontroller_app:s0:...
  permissive=1`, `avc: denied { read } ... scontext=u:r:crash_dump:s0 ... permissive=1`), and
  `audit: rate limit exceeded`: what the policy would refuse goes on being logged.
- **The device goes on.** The program ran 2 to 41 s after the change in each boot and the
  kernel's log of the end of each shows the services of the framework at work (`apexd`
  restoring its packages, `logd`, `logcat`), as in a boot without the change.
- **`perf_event_open` on a tracepoint is allowed to the app from then on**
  (what-an-app-meets-on-this-device.md), and an exec of a memfd of its own as well
  (what-the-test-bed-costs-and-how-long-a-thread-is-held.md).

The context is printed as it was read back; the token is printed as the file holds it, not in
hexadecimal.

Not measured: the same write while the device enforces (the knowledge of the exploit says it is
refused there), and a change of context by a thread of a process that has several threads.
