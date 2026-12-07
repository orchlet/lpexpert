# An app reads its own SELinux context, not /proc/zoneinfo

Two calls of an untrusted app (uid 10124, untrusted_app_34), as the app.

## /proc/self/attr/current: readable, no audit record

`open("/proc/self/attr/current")` and `pread()` on it succeed and give
`u:r:untrusted_app_34:s0:c124,c256,c512,c768`. The read was repeated 156 times in one run, and the
kernel log of the whole run held no audit record from it. An `open` that the policy refuses instead
costs two audit records (about 970 bytes) per open.

What it is good for: with no policy loaded, `security_sid_to_context_core()`
(security/selinux/ss/services.c:1372) returns EINVAL for any sid beyond the initial ones, and
`selinux_lsm_getattr()` (hooks.c:6588) passes that on. So a read of the app's own context that fails
is a quiet sign that the policy is no longer loaded. Read in the source; not exercised on the device.

## /proc/zoneinfo: not readable

`open("/proc/zoneinfo")` fails, so the per-cpu page counts cannot be read by the app. The per-cpu lists
are left to inference (see a-freed-page-is-only-reachable-on-the-cpu-it-was-freed-on.md).
