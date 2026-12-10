# Where the events of tracefs are, what O_TRUNC does on kprobe_events, how trace_pipe waits, how a line is printed, and where a probe is refused

What the kernel of android16-6.12-2025-09_r39 gives in tracefs and in its kprobes, as root read
and used them: the files of the events of the pages and of a probe, what an open of
`kprobe_events` with `O_TRUNC` does, how `trace_pipe` waits and how the name at the head of a
line is looked up, and at what instruction a probe is refused.

## tracefs: where the events are, and what `O_TRUNC` does on `kprobe_events`

- The page events are in the system `kmem`: `events/kmem/mm_page_alloc` and
  `events/kmem/mm_page_free`, each with `filter` and `enable`. A probe made as `p:grp/ev` or
  `r:grp/ev` has its files under `events/grp/ev/`. There is no `events/mm`.
- `kprobe_events` opened with `O_TRUNC` releases every dynamic event (`dyn_event_open` in
  `kernel/trace/trace_dynevent.c`) and answers `EBUSY` while one of them is enabled. So a probe made
  before is gone by the next such open, and nothing can be made after an enabled one. Open it with
  `O_WRONLY` alone.
- `trace_pipe`, read on a blocking descriptor, waits for more events when the ring is empty. Read it
  with `O_NONBLOCK` and `read()`.
- The comm at the head of a line is looked up when the line is printed, by the pid of the event,
  and is not saved with the event: a task that exec'd after the event is named by its new name,
  and a task that died before its exec went through by the name it had.
- A probe is refused with `Invalid argument` at an instruction that follows a `brk` in a
  function; a probe at the entry of the function is taken.
