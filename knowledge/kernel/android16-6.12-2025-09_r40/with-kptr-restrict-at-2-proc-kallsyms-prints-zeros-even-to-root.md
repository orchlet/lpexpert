# With `kptr_restrict` at 2, `/proc/kallsyms` prints zeros even to root

What the kernel of android16-6.12-2025-09_r40 does with `/proc/kallsyms` while `kptr_restrict` is 2:
it prints zeros even to root. The value is what the image set, and that the app cannot open the file
is what the policy decides: both are the image's ("What the image is and what it sets at boot: the
build, the sysctls, the command line in part, and the modules", "What an app may read and open on
this image while the policy enforces, and what is refused to it with errno 13").

- **Symbols**: `kptr_restrict` is 2, so `/proc/kallsyms` prints zeros even to root, and the
  app cannot open it at all.
