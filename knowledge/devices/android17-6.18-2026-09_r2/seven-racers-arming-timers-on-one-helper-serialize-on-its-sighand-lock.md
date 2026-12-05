# Seven racers arming timers on one helper: 270 us per timer, the helper idle

Shown by run 25 (app). Seven threads, one per guest cpu 0..6, each create and arm 2040 POSIX
timers (`timer_create` for the clock of another process, then `timer_settime` with one absolute
expiry far ahead, the same for every timer) on one helper process, which is blocked the whole time.

| step of a round | per racer | per call |
|---|---|---|
| create and arm 2040 timers | about 550 ms | 270 us for two syscalls |
| delete 2040 timers, the helper exec-ing meanwhile | 165-207 ms | 81-100 us |
| wait for the frees (6 ms sleep, membarrier) | 25-32 ms | |
| spray 3500 objects | 189-273 ms | 54-78 us |
| release 3500 objects | 186-247 ms | 53-71 us |

A round is 1.21 s: 143 rounds in 174 s, 2.06M deletes.

- Arming costs more than deleting although nothing else runs on the helper: `timer_settime` for a
  process cpu clock takes the target's `sighand` lock, and seven racers take turns on the one
  helper's lock. Fewer racers per helper, or two helpers, shorten this step; they cost racers or
  a cpu.
- The helper was forked from the process that holds 28,000 sockets (`SOCK_CLOEXEC`), so each of its
  execs closed all of them. It ran 3.3 exec cycles per delete pass of 175 ms, 19 per second.
  What the cycle costs without those descriptors was not measured in this run.
- The same round, with its context probe of `/proc/self/attr/current` after the spray, ran 143
  times without the probe changing: the read is stable when nothing happened.
