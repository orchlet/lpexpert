# A relative nanosleep on a CPU clock, interrupted, answers EINTR and the time left

`clock_nanosleep()` relative, on the SCHED clock of another process of the app
(`(~pid << 3) | 2`), with a handler that has no `SA_RESTART`, cut by a signal before the
clock moved: the kernel answers `-EINTR` (4 in `errno` through bionic's `syscall()`, which
answers -1; see "bionic's syscall() answers minus one and leaves the reason in errno") and
`rmtp` holds a time.

- Read as the app, by eight threads each woken by a signal from a thread of the app, over
  162 s: 80688 calls, none answered 0. Where `errno` was read it was `EINTR`. A caller that
  counts the answer 0 as "the sleep was cut" counts none: it tests -1 and `errno == EINTR`,
  then reads `rmtp`.
- `rmtp` is the time asked for less what the clock of the other process gained between the
  two samples of the call (the clock moves at its ticks, 4 ms apart), and the time asked for
  itself when the clock did not move between them; the two were told apart by a thread that
  watched the clock.
- The time asked for was an hour (3600 s); no call ran out, and the emulator stayed up over
  minutes with four such calls asleep at any moment.
