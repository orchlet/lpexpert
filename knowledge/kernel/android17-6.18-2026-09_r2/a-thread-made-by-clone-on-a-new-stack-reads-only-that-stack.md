# A thread made by clone on a new stack reads only that stack

A thread made with the raw `clone` call (220) and a new stack starts with the stack pointer at
the top of that stack, and nothing of the caller's frame is valid there.

- A stub that reads the function and its arguments from the frame of the caller, written in
  assembler that addresses `sp` relative to the caller, ends with signal 11 as soon as the
  caller has returned.
- A stub that stores the function and three arguments at the top of the new stack before the
  call, and loads them from there in the new thread (`ldp` at `sp - 32` and `sp - 16` after
  the call returns 0), works.
- The thread also keeps a shadow call stack pointer of its own (`x18` set below the
  arguments), or a function compiled with the shadow call stack returns into garbage.

The flags used: `CLONE_VM | CLONE_FS | CLONE_FILES | CLONE_SIGHAND | CLONE_THREAD |
CLONE_SYSVSEM` (0x50f00), no `CLONE_SETTLS`, a 64 KiB stack of its own.
