# With `kptr_restrict` at 2, `/proc/kallsyms` prints zeros even to root

What the kernel of android17-6.18-2026-09_r13 does with `/proc/kallsyms` while `kptr_restrict` is 2:
it prints zeros even to root. The value is what the image set, and that the app cannot open the file
is what the policy decides: both are the image's ("What the image ships and sets at boot", "What the
policy lets an app read and call while it enforces, and what it refuses").

- **Symbols**: `kptr_restrict` is 2, so `/proc/kallsyms` prints zeros even to root, and the
  app cannot open it at all.
