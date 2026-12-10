# A filter on `pid` in tracefs holds no record back

Under the emulator, with kprobes on functions on the way of every process (among them
`timerqueue_add`, `timerqueue_del` and `rb_erase`), as root:

- A filter `pid == 0` is accepted and holds nothing back: a ring buffer of 2 MiB wraps within
  a fraction of a second and the trace is a list of lost records.
- A filter on an argument works: `tsk == 0`, `exp > 0x20000000000`, `comm ~ "name*"`. Several
  conditions are joined with `||`.
- A kprobe on `timerqueue_add` and `timerqueue_del` records the hrtimers of every process:
  the filter on `exp` keeps only those of CPU timers (a sleep of an hour).
- A record has one line: `<comm>-<pid>`, spaces, `[cpu]`, flags, time, `:`, the name of the
  event, `: (<symbol>+0x0/0x..)`, then the arguments as `name=0x...`. To find the thread of a
  record, look for the `-<tid>` at the end of its name: the words before the event are, from
  the event backwards, the time, the flags, `[cpu]`, the name with the number.
- Reading `trace` with a buffer smaller than the trace gives the end of the trace, not its
  start. Reading `trace_pipe` takes the records out of the buffer.
