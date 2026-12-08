# Zeroing the enforcing byte of `selinux_state` lets the app read what the policy refused it

With the enforcing byte of `selinux_state` (the first byte of it, in `.bss` of the kernel
image) cleared, and the byte after it (`initialized`) left as it is:

- `open()` of a file of type `trace_data_file` under `/data/local/tmp`, readable by its owner in
  the policy, from `untrusted_app` succeeds at once. The kernel's log says `avc: denied { open }
  ... permissive=1 ... success=yes` for it.
- `open("/sys/fs/selinux/enforce", O_RDONLY)` from `untrusted_app` now succeeds and reads `0`.
  The kernel's log still has the policy's `avc: denied { read } ... name="enforce"` and
  `{ open } ... path="/sys/fs/selinux/enforce"`, each with `permissive=1`
  (the-app-is-refused-the-enforce-file-of-selinuxfs-while-the-policy-is-enforced.md).
- A process of the app that is alone in its thread (forked, no thread made) changes its
  context by writing `u:r:shell:s0` to `/proc/self/attr/current`, and reads that context
  back from the file. The kernel's log has `avc: denied { setcurrent }` and
  `{ dyntransition } ... tcontext=u:r:shell:s0`, both `permissive=1`, and the next system
  call of that process with `subj=u:r:shell:s0`. The process then reads, as `u:r:shell:s0`, a
  file of its own uid of a type the domain of an app may not read.
- `perf_event_open` of an event on a tracepoint, refused with `EACCES` while the device
  enforced, is made (perf-is-open-to-a-process-without-a-capability.md), and the app may exec
  a memfd of its own (an-app-may-not-exec-a-memfd-of-its-own.md).
- The app's process keeps working (fork, execve, timers) for at least 90 s afterwards, and a
  program of the app prints every periodic line to the end of its run and ends with its exit
  status.
- Services that ask for a peer's or an inode's context keep working: with `initialized` set the
  policy stays loaded, and binder goes on. Cleared together with `enforcing`, the policy is
  unloaded and the system goes down 10 to 40 s later
  (an-unloaded-selinux-policy-takes-the-framework-and-the-run-down.md).
