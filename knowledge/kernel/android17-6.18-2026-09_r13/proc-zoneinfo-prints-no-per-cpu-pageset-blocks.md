# `/proc/zoneinfo` prints no per-cpu pageset blocks

What the kernel of android17-6.18-2026-09_r13 prints in `/proc/zoneinfo`: no per-cpu pageset blocks,
so the page lists of the allocators cannot be counted from it. That the file is open to the shell
user is the image's ("The shell user and root on this image").

`/proc/zoneinfo` is open to the shell user but prints no per-cpu pageset blocks on this kernel,
so the page lists of the allocators cannot be counted from it.
