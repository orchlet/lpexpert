# A thread with fsuid 0 and no capability reads the file of root under the directory of the app

Measured as the app, with the policy permissive, in four boots. A thread of the app whose cred
had been edited by a write of the program itself (the two words of `fsuid` and `fsgid` cleared;
the cred was the thread's own: a-thread-of-the-app-gets-a-cred-of-its-own-with-capset.md) read
the file of the harness of the test, `/data/user/0/io.lpexpert.runner/files/root-token`, mode
600 of uid 0 and gid 0: its 32 bytes, in each of the four boots.

- **The thread.** `/proc/self/task/<tid>/status` read `Uid: 10116 10116 10116 0` and `CapEff:
  0000000000000000` in three of the boots: real, effective and saved uid of the app, `fsuid` 0,
  no capability. Its context stayed `u:r:untrusted_app:s0:c116,c256,c512,c768` and the filter of
  seccomp stayed. In the fourth boot only the leader's status was printed (`/proc/self/status`:
  `Uid: 10116 10116 10116 10116`), and the thread read the file all the same.
- **The path.** `/data/user/0/io.lpexpert.runner` was 700 and its `files` 777, both of the app,
  at the start; the app had changed both to 711 (`chmod()`, allowed to the app while the device
  enforced) before it raced. Read in the code, not measured: with the directory at 700 a process
  whose `fsuid` is 0 and that has no capability is "other" for it and does not search it
  (`generic_permission()` matches the `fsuid` against the owner, and else asks the bits of the
  group or of others, each directory of the path).
- **The open is the proof.** A file of mode 600 of uid 0 answers `EACCES` while the `fsuid` is
  the app's; it opens when the `fsuid` is 0, with the policy off and no capability.
- **Nothing else is gained**: no capability, no change of label, and the real and effective uid
  stay those of the app.

Not measured: the same read with the policy enforcing (the file's type under the directory of
the app may be one the domain of the app reads anyway).
