# A task whose `cred` is `init_cred` prints `euid` 0, and `getuid` reads the start of `init_cred`

What the kernel of android17-6.18-2026-09_r13 prints of a task whose `cred` is `init_cred` while its
`real_cred` stays: its `euid`, and what `getuid()` reads.

- A task whose `cred` is `init_cred` while its `real_cred` stays prints `euid` 0, and
  `getuid()` the word that lies at the start of `init_cred`.
