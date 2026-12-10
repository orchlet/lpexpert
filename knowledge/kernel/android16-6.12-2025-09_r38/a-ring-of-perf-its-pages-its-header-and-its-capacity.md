# A ring of perf: a control page and a power of two of data pages, a header of type, misc and size

What a ring of perf asks and holds on this kernel: it is mapped only with a control page and
a power of two of data pages, the header of a sample is `type` (4 bytes), `misc` (2) and
`size` (2), and a ring of 129 pages holds 6174 samples of 88 bytes.

- **A ring of perf is mapped only with a control page and a power of two of data pages.**
  `mmap()` of 16 pages and of 128 pages on the descriptor of the event answered `EINVAL`
  for nine events (`kernel/events/core.c`: "If we have rb pages ensure they're a
  power-of-two number"). 17 and 129 pages are what is to be asked for; rings of 17 and 129
  pages were mapped by perf without an error.
- **The header of a sample of perf is `type` (4 bytes), `misc` (2) and `size` (2).** The
  first bytes of a ring of an event with `PERF_SAMPLE_TID | PERF_SAMPLE_TIME |
  PERF_SAMPLE_RAW` were `09 00 00 00 01 00 58 00`: three samples of 88 bytes. A reader that
  took the size of a sample from the word at 4, which is `misc`, found no record in it.
- A ring of 129 pages holds 6174 samples of 88 bytes; a thread that allocates faster than
  the ring is read loses its first records.
