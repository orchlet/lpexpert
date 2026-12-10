# A process of the app once the policy is permissive: the context of the shell domain, what is read and opened, and what the log shows

What a process of an app does on this image once the policy is made permissive: how it takes the
context of the shell domain by a write to `/proc/self/attr/current`, what it reads from there,
what the app may open and exec from its own domain, and how the kernel's log reads from then on.
Measured as the app in four boots on the kernel of android16-6.12-2025-09_r35, each after the
first word of `selinux_state` was changed by a store of the kernel (the app then read `0` from
`/sys/fs/selinux/enforce`, which it cannot read while the policy enforces; see "What an app may
read and open on this image while the policy enforces, and what is refused to it with errno
13"); in five boots, each after the enforcing switch of SELinux was cleared by a write of the
program itself on the kernel of android16-6.12-2025-09_r38; and on the kernel of
android16-6.12-2025-09_r39. Not measured: the same write while the policy enforces (see "uid 0
is not root on Android: cred, SELinux and seccomp"), and a change of context by a thread of a
process that has several threads.

## The change of context

A process forked by the program for it, alone in its thread (its parent waited for it), opened
`/proc/self/attr/current` to write, wrote `u:r:shell:s0` (13 bytes, with the final zero:
answered 13), and read the context back from the file opened to read: `u:r:shell:s0`. Its uid
stayed 10116. The kernel's log has, with `permissive=1`, `avc: denied { setcurrent } for
comm="..." scontext=u:r:untrusted_app:s0:c116,c256,c512,c768
tcontext=u:r:untrusted_app:s0:c116,c256,c512,c768 tclass=process`.

## What it reads from there

`/data/local/tmp/lpx/escaped-token`: 32 characters, printed in each of the four boots on the
kernel of android16-6.12-2025-09_r35 and in each of the five boots on the kernel of
android16-6.12-2025-09_r38. The file is of a type that `untrusted_app` may not read and `shell`
may, as the harness that places it says. The program did not try to read the file before the
change of context. It is a file of the type `trace_data_file` (see "What an app may read and
open on this image while the policy enforces, and what is refused to it with errno 13").

## What the app may do from its own domain once the policy is permissive

- **`perf_event_open` on a tracepoint is allowed to the app from then on.** Under an enforcing
  policy SELinux refuses `perf_event_open` to the app with `EACCES`, a software dummy event as
  well as a tracepoint event; the kernel's log says
  `avc: denied { open } ... tclass=perf_event permissive=0`. Once the policy is permissive the
  same calls succeed: a tracepoint event of the app's own thread recorded its samples. On a
  tracepoint for another thread of its own the kernel's log has
  `avc: denied { open } ... tclass=perf_event permissive=1` beside an event in use, and what the
  policy would refuse is still logged, with `audit: rate limit exceeded`.

- **An exec of a small image in a memfd** (4352 bytes, no library): as the app, with the policy
  permissive, a thread exec'd it with `execveat()` (an empty path and `AT_EMPTY_PATH` on a
  descriptor of the memfd that was still open for writing) about 3000 times, and none was
  refused.

## The kernel's log after the change

The policy goes on logging what it would refuse, with `permissive=1`, for the services of the
framework as well (`avc: denied { getattr } ... path="/dev/__properties__/..."`), and
`audit: rate limit exceeded`. The last lines of the log show the services at work after the
program ended. For processes of the framework as for the app:
`avc: denied { open } ... scontext=u:r:permissioncontroller_app:s0:... permissive=1`,
`avc: denied { read } ... scontext=u:r:crash_dump:s0 ... permissive=1`; and for `perf_event` and
`trace_data_file`: `avc: denied { open }` for `trace_data_file` and `{ open }`, `{ kernel }`,
`{ tracepoint }`, `{ read }`, `{ write }` for `perf_event`, each with `permissive=1`: what the
policy would refuse goes on being logged.

**The image goes on.** The kernel's log of the end of each boot shows the services of the
framework at work (`apexd` restoring its packages, `logd`, `logcat`), as in a boot without the
change.

Once the policy is permissive it stays so; a boot begun from the snapshot of the machine begins
enforcing.
