# How hardened usercopy stops a copy out of a `task_struct`

What the kernel of android17-6.18-2026-09_r13 does when a copy to user space leaves what the cache
allows, and what of a `task_struct` may be copied to an app.

- Hardened usercopy ends the kernel when a copy to user space leaves what the cache allows,
  and this kernel stops on it (`BUG at mm/usercopy.c:102`): of a `task_struct` nothing but
  its saved auxiliary vector can be copied to the app. Whole objects of the kmalloc caches
  and memory that is not in a slab can be.
