# A process of the app once the policy is permissive, and once the policy is unloaded

What a process of the app may read and call on this image once the policy is permissive, what the
kernel's log shows then, and what an unloaded policy does to the image. Permissive is had with a
write into the kernel that clears the enforcing byte of `selinux_state` and leaves the byte after
it, `initialized`, alone; the policy is unloaded by a write that clears both (where the bytes lie is
of the kernel: see "One store of zero clears only the enforcing byte of `selinux_state`"). It was
measured as the app, on the kernel of android17-6.18-2026-09_r13 and on that of
android17-6.18-2026-09_r2.

## The signs of a permissive policy

- A write of the app that clears only the enforcing byte turned the policy permissive every time it
  was written: `/sys/fs/selinux/enforce` read "0" after the write, and the audit lines of the kernel
  log say `permissive=1` from then on.

- `open("/sys/fs/selinux/enforce", O_RDONLY)` from `untrusted_app` now succeeds and reads `0`. The
  kernel's log still has the policy's `avc: denied { read } ... name="enforce"` and `{ open } ...
  path="/sys/fs/selinux/enforce"`, each with `permissive=1`.

- Who may write the file back is in "The shell user and root on this image": the domain of an app
  may not.

## What is then open to the app

- **What the domain of an app may not is then open to it.** A process of the app still in
  `u:r:untrusted_app_34` opened a file the harness plants under `/data/local/tmp/lpx/`, of type
  `trace_data_file`, that belongs to the uid of the app and is of a type that domain may not read.
  The kernel's log says `avc: denied { open } ... permissive=1 ... success=yes` for it.

- `perf_event_open` of a tracepoint event, refused with EACCES while the policy enforces (`avc:
  denied { open } ... tclass=perf_event permissive=0`), is let through (`{ open }`, `{ kernel }` and
  `{ tracepoint }` with `permissive=1`). On the kernel of android17-6.18-2026-09_r2 a process of the
  app attached an event to a tracepoint, although the flag was off.

- `execveat` on the memfd answers errno 0 and the image runs. The kernel log names the permission
  that was refused: `avc: denied { execute_no_trans } for comm="..."
  path=2F6D656D66643A68202864656C6574656429 ... scontext=u:r:untrusted_app_34:s0:c124,c256,c512,c768
  tcontext=u:object_r:untrusted_app_34:s0:c124,c256,c512,c768 tclass=memfd_file permissive=1`, then
  `syscall=281 success=yes`. The file of a memfd carries the label of the process that made it, and
  the policy has no rule for the app to execute a file of its own context.

- `/proc/sys/kernel/hung_task_check_interval_secs` reads 0 for the app once the policy is
  permissive.

- A program of the app went on to the end of its work and exited with the status 0; the framework
  stayed up.

## A change of context

These were measured from the uid of an app, with the enforcing byte cleared and the policy loaded.

- A process of the app that is alone in its thread (forked, no thread made) changes its context by
  writing `u:r:shell:s0` to `/proc/self/attr/current`, and reads that context back from the file.
  The kernel's log has `avc: denied { setcurrent }` and `{ dyntransition } ...
  tcontext=u:r:shell:s0`, both `permissive=1`, and the next system call of that process with
  `subj=u:r:shell:s0`. The process then reads, as `u:r:shell:s0`, a file of its own uid of a type
  the domain of an app may not read.

- It opens `/proc/self/attr/current` for writing and gives `u:r:shell:s0` (12 bytes) to one
  `write()`: the call returns 12, and `/proc/self/attr/current` reads `u:r:shell:s0` afterwards.
  Which permissions the kernel asks for is in "What a write of a context to
  `/proc/self/attr/current` asks of the kernel".

- Nothing else of the process changed: its uid stays that of the app (no call touched it).

- In that context the process read a file the harness plants under `/data/local/tmp/`, of the type
  that the domain of an app may not read and `shell` may; the file belongs to the app's uid, so the
  check of the owner passed too.

- With the enforcing byte still set the same `perf_event_open` is refused and the kernel audits at
  `permissive=0`; the write of the context was made only with it cleared, so whether the policy
  allows it to the domain of an app was not read from a denial in the log (the audit is rate limited
  there).

## What the log shows then

The kernel log then has `avc: denied { open } for comm="..." path="..." ... tclass=file
permissive=1` and `syscall=56 success=yes` for the open.

- The log after a write that changes nothing but `enforcing`: nothing of the write itself, then what
  init starts after a warning if there was one (`dmesgd`), and the audit record of the open.

## What keeps working

Services that ask for a peer's or an inode's context keep working: with `initialized` set the policy
stays loaded, and binder goes on.

## What an unloaded policy does

With the first two bytes of `selinux_state` zeroed (`enforcing` and `initialized`) no policy is
loaded: the app reads what the policy refused it, and the system goes down a little later.

On the kernel of android17-6.18-2026-09_r13, the app, with its own uid and its own context, read a
file the harness plants under `/data/local/tmp/lpx/`, and `/proc/self/attr/current` then answers
`Invalid argument` for a context of the policy.

The kernel log after such a write: "SELinux: security_sid_to_context_core: called before initial
load_policy on unknown SID 68" (and 1029, 1054, 1358, 1619) many times a second; "rust_binder:
Failed to get security ctx for id 1029: EINVAL", "Failure in copy_transaction_data: EINVAL",
"transaction to 454 failed: EINVAL"; dumpstate, artd and surfaceflinger "received SIGABRT"; "init:
Could not restart process 'zygote': Could not get security context", then audioserver, cameraserver,
media, netd, the audio HALs, the health HAL, storaged.

So without a loaded policy no binder transaction can carry its security contexts.

On the kernel of android17-6.18-2026-09_r13, with `selinux_state` zeroed, a task that is root may
write its own `/proc/self/attr/current`: any name is taken, and the file then reads `kernel`. The
zero is not free for the image: `init` could not restart `vendor.ril-daemon` (`Could not get
security context`) and binder answered `failed to get security context` to other processes.
