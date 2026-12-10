# A ring of perf: the control of its first page lies at 1 KiB, a record begins with a header of eight bytes, and a record may run from the last page back to the first

What the kernel of android16-6.12-2025-09_r39 fixes for a ring of perf: the layout of its first
page (`struct perf_event_mmap_page`, with the control at 1 KiB), the layout of a record sampled
with `PERF_SAMPLE_TID | PERF_SAMPLE_RAW`, and that a record is started wherever the head is,
modulo the pages of the ring, with nothing padding the end.

A record of perf begins with a header of eight bytes (type, misc, the size of the record),
then, with `PERF_SAMPLE_TID | PERF_SAMPLE_RAW`, the pid, the tid, the size of the raw record,
and the record.

## The first page of a ring of perf has its control at 1 KiB in this kernel

Read in the tree (`include/uapi/linux/perf_event.h`, `struct perf_event_mmap_page`) and shown
on the emulator: after `size` (at 72, which is 96) come `time_cycles`, `time_mask` and a
block `__reserved[116 * 8]`; at **1024** lies `data_head`, then `data_tail` (1032),
`data_offset` (1040) and `data_size` (1048). `version` and `compat_version` are 0 on the
page. A reader that takes the offsets of an older kernel reads `time_cycles` for the head and
a zero of the reserved block for the size, and sees no record.

- A record may run from the last page of a ring back to its first: `__perf_output_begin` in
  `kernel/events/ring_buffer.c` starts a record wherever the head is, modulo the pages of the
  ring, and nothing pads the end. A reader that takes a record's bytes in one line faults at
  the first address past the ring when such a record comes.
