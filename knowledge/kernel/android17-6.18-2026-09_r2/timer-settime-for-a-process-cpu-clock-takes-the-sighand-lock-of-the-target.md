# timer_settime for a process CPU clock takes the sighand lock of the target process

What the kernel of android17-6.18-2026-09_r2 does at `timer_settime` for a process CPU clock: it
takes the `sighand` lock of the target process, so that threads arming timers on one process take
turns on that lock, and an exec of the process takes the same lock. The times in the text are
facts of the machine ("What seven threads arming timers on one process cost on the emulator").

- **Arming costs more than deleting although nothing else runs on the process**: `timer_settime` for
  a process cpu clock takes the target's `sighand` lock, and seven threads take turns on the one
  process's lock. One thread arming the same 2040 timers on a process that lies idle took 200 ms
  (about 100 us a timer); on a process that was exec-ing meanwhile about 480 ms (about 315 us a
  timer), since the exec takes the same lock. Fewer threads per process, or two processes, shorten
  this step; they cost threads or a cpu.
