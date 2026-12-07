# An unloaded SELinux policy takes the framework and the run down

With the first two bytes of `selinux_state` zeroed (`enforcing` and `initialized`) no policy is
loaded: the app reads what the policy refused it, and the system goes down a little later.

The kernel log after such a write: "SELinux: security_sid_to_context_core: called before initial
load_policy on unknown SID 68" (and 1029, 1054, 1358, 1619) many times a second; "rust_binder: Failed
to get security ctx for id 1029: EINVAL", "Failure in copy_transaction_data: EINVAL", "transaction to 454
failed: EINVAL"; dumpstate, artd and surfaceflinger "received SIGABRT"; "init: Could not restart process
'zygote': Could not get security context", then audioserver, cameraserver, media, netd, the audio HALs,
the health HAL, storaged.

So without a loaded policy no binder transaction can carry its security contexts.

The app's output stopped 10 to 40 s after the write (28 s after it in one case, between 10 and 40 s in
another), and no exit status was reported either time: the program had not ended.

What it gives: a run that unloads the policy this way ends there; nothing the program prints after the
write is reported. To keep the run alive the write has to leave `initialized` alone: permissive, not
unloaded.
