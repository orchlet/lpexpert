# A raw clone child that shares the address space with its maker may not use libc while the maker does

What the userland of the image is built with, the shadow call stack, costs a thread made by a raw
`clone` that shares the address space of its maker. It was measured as the app, on the kernel of
android17-6.18-2026-09_r13.

- **A raw clone child that shares the address space with its maker may not use libc while the maker
  does.** The child returns through the maker's shadow call stack (`x18`) and uses the maker's
  thread storage. What worked: the maker, after the clone, waits on a pipe with a raw `ppoll` until
  the child has made its thread (`pthread_create`) and left by the raw `SYS_exit`; the new thread
  has a stack, thread storage and shadow call stack of its own.
