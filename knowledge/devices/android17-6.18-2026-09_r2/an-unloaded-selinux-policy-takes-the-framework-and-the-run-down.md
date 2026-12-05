# An unloaded SELinux policy takes the framework and the run down

Eight zero bytes at the start of `selinux_state` (bytes 0 and 1 are `enforcing` and
`initialized`) let the app read the escaped token, and take the system down a little later.

Shown by run 21 and run 28, as the app. The kernel log after the write:
"SELinux: security_sid_to_context_core: called before initial load_policy on unknown SID 68"
(and 1029, 1054, 1358, 1619) many times a second; "rust_binder: Failed to get security ctx
for id 1029: EINVAL", "Failure in copy_transaction_data: EINVAL", "transaction to 454 failed:
EINVAL"; dumpstate, artd and surfaceflinger "received SIGABRT"; "init: Could not restart
process 'zygote': Could not get security context", then audioserver, cameraserver, media,
netd, the audio HALs, the health HAL, storaged.

So without a loaded policy no binder transaction can carry its security contexts.

What it did to the runs: the output stopped 28 s after the hit in run 21 (t=98 s) and
between 10 and 40 s after it in run 28 (last lines at t=34 s), and lpexpert reported "exit
status: none: the exploit did not end" both times. The stage 1 rounds themselves are not the
cause: forced into stage 1 from the first round, the native harness runs 123 rounds in 5 s
and ends.

What it gives: a run that proves the escape this way ends there; nothing after it is
reported. To keep the run alive the write has to leave `initialized` alone: permissive, not
unloaded.
