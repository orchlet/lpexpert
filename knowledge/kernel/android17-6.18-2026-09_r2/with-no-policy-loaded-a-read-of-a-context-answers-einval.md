# With no policy loaded, a read of the context of a process answers EINVAL

What the kernel of android17-6.18-2026-09_r2 does at a read of `/proc/self/attr/current` with no
policy loaded: `security_sid_to_context_core()` returns EINVAL for any sid beyond the initial ones
and `selinux_lsm_getattr()` passes that on (read in the source). That the app reads its own context
without an audit record while the policy is loaded is the image's ("What the policy lets an app read
and call while it enforces, and what it refuses").

What it is good for: with no policy loaded, `security_sid_to_context_core()`
(security/selinux/ss/services.c:1372) returns EINVAL for any sid beyond the initial ones, and
`selinux_lsm_getattr()` (hooks.c:6588) passes that on. So a read of the app's own context that fails
is a quiet sign that the policy is no longer loaded. Read in the source; not exercised on the
emulator.
