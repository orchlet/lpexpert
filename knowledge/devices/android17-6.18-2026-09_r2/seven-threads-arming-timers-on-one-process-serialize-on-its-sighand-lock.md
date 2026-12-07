# Seven threads arming timers on one process serialize on its sighand lock

**Measured on the emulator as it was.** Since then it was made faster: every read of the virtual
counter had taken the lock of the emulator, and a thread that found that lock taken was put to sleep at
once.

On the emulator as it is, to arm a timer costs 46 us of wall for its two calls and to delete one 47 us,
by the median over the lines of the deleting threads, where the numbers below say 270 and 81 to 100:
the emulator was where most of the time went. The threads still take turns on the `sighand` lock of the
process; what that costs alone was not measured again.

## The cost of a call on a process cpu clock

Measured as the app. Seven threads, one per guest cpu 0..6, each create and arm 2040 POSIX timers
(`timer_create` for the clock of another process, then `timer_settime` with one absolute expiry far
ahead, the same for every timer) on one process, which is blocked the whole time.

| call | wall per call |
|---|---|
| `timer_create` and `timer_settime` of one timer | 270 us for the two calls (about 550 ms for 2040) |
| `timer_delete` of one timer | 81 to 100 us (165 to 207 ms for 2040) |

- **Arming costs more than deleting although nothing else runs on the process**: `timer_settime` for
  a process cpu clock takes the target's `sighand` lock, and seven threads take turns on the one
  process's lock. One thread arming the same 2040 timers on a process that lies idle took 200 ms
  (about 100 us a timer); on a process that was exec-ing meanwhile about 480 ms (about 315 us a
  timer), since the exec takes the same lock. Fewer threads per process, or two processes, shorten
  this step; they cost threads or a cpu.
- A process forked from one that holds 28,000 sockets (`SOCK_CLOEXEC`) has each of its execs close
  all of them.
- The read of `/proc/self/attr/current`, made once in a while over 143 readings, did not change: the
  read is stable when nothing happened.
