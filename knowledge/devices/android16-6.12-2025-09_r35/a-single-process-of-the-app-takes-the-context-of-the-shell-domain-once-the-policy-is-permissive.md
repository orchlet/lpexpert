# A single process of the app takes the context of the shell domain once the policy is permissive

What a process of the app may read once it has the context of the shell domain, and how the
context is taken. Measured as the app in four boots, each after the first word of
`selinux_state` was changed by a store of the kernel (the app then read `0` from
`/sys/fs/selinux/enforce`, which it cannot read while the device enforces).

## The change of context

A process forked by the program for it, alone in its thread (its parent waited for it), opened
`/proc/self/attr/current` to write, wrote `u:r:shell:s0` (13 bytes, with the final zero:
answered 13), and read the context back from the file opened to read: `u:r:shell:s0`. Its uid
stayed 10116. The kernel's log has, with `permissive=1`, `avc: denied { setcurrent } for
comm="libexploit.so" scontext=u:r:untrusted_app:s0:c116,c256,c512,c768
tcontext=u:r:untrusted_app:s0:c116,c256,c512,c768 tclass=process`.

## What it reads from there

`/data/local/tmp/lpx/escaped-token`: 32 characters, printed in each of the four boots. In a
boot as the app the file is 0644 of uid 10116 and gid 0, under `/data/local/tmp/lpx`, 0777 of
uid 0: of a type that `untrusted_app` may not read and `shell` may, as the harness that places
it says. The program did not try to read the file before the change of context.

## The kernel's log after the change

The policy goes on logging what it would refuse, with `permissive=1`, for the services of the
framework as well (`avc: denied { getattr } ... path="/dev/__properties__/..."`), and `audit:
rate limit exceeded`. The last lines of the log show the services at work after the program
ended.

Not measured: the same write while the device enforces.
