# What a range of VMAs must look like for one `mprotect` to walk them all: no gaps, no merging

What the kernel of android17-6.18-2026-09_r13 does with a range of VMAs that one `mprotect` is to
walk: the walk stops with ENOMEM at a gap, and VMAs merge at mmap time unless their files differ, so
a range that is to be walked VMA by VMA alternates file-backed and anonymous pages. The windows
in the text are facts of the machine ("How long one mprotect over many one-page mappings holds the
lock of the mm on the emulator").

- **No gaps.** `do_mprotect_pkey` aborts the whole walk with ENOMEM as soon as one VMA
  does not start where the last ended (mm/mprotect.c:941). An every-other-page layout
  fails on its first gap, and a failed pass holds nothing: such cycles gave windows of
  0 to 3 ms.
- **No merging.** Contiguous VMAs of the same protection and the same file merge at mmap
  time, and one merged VMA is walked as one. Alternate file-backed (a mmap of a file of
  the program's own) and anonymous pages: adjacent VMAs then have different vm_file,
  never merge, and the range walks every VMA.
