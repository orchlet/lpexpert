# What a write of a context to `/proc/self/attr/current` asks of the kernel

What the kernel of android17-6.18-2026-09_r13 does on a write of a context to
`/proc/self/attr/current`: which permissions `selinux_lsm_setattr()` asks for, that the context is
still checked against the policy, and that the uid of the process is not touched. That the write
succeeded and the file read `u:r:shell:s0` afterwards is what the permissive policy allowed, and is
the image's ("A process of the app once the policy is permissive, and once the policy is unloaded").

- A process forked from one that has threads is single-threaded; `selinux_lsm_setattr()`
  then asks for `setcurrent` and `dyntransition` and, a process of several threads would be
  asked in addition for a bounded transition. It opens `/proc/self/attr/current` for writing
  and gives `u:r:shell:s0` (12 bytes) to one `write()`: the call returns 12, and
  `/proc/self/attr/current` reads `u:r:shell:s0` afterwards.
- The context is still checked against the policy (`security_context_to_sid()`): the same
  string cut to 11 bytes, `u:r:shell:s`, answered `EINVAL` and changed nothing.
