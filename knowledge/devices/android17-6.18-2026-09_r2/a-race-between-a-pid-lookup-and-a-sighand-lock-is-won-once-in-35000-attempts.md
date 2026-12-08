# A race between a pid lookup and a sighand lock, against a non-leader exec: about one win in 35,000 attempts

The race measured: a relative `clock_nanosleep()` on the process CPU clock of another process
of the app, cut by a signal, whose disarming call looks that process up by its pid and then
asks for its sighand lock, against a non-leader exec of the same process. The thread that
sleeps is woken a chosen time after the last descriptor of the old leader closed, the mark
that comes before the exec'ing thread's taking of the pid.

## The rate

- As the app, with the policy enforcing: about one win in 35,000 attempts at 115 attempts a
  second (four wins in about 140,000), the wake swept over 150 to 270 us after the mark. With
  an image of three pages as what is exec'd: 337 attempts a second and about one win in 5,000
  attempts, too few wins to trust.
- As the shell user, with the kernel's text made cold before every attempt (a thread that
  returns from a system call over cold text pays a fill for each of 50 pages and more): one
  win in 3,100 attempts.
- The wakes that won came 160 to 270 us after the mark: too few and too spread to centre a
  sweep on.

## What a win looks like

- From the wake of the sleeping thread to the return of its call, the calls that won took
  2151, 1132, 595, 498 and 1367 us. The calls that did not win end 150 to 230 us after their
  wake at the shortest, with means of 490 to 1850 us (lifted by calls that end up to 4 ms
  after the wake). The length of the call does not tell a win.
- The whole duration of the call, from the arm of the sleep to its return, is the time the
  thread slept (about 30 ms with an image of 800 KB as what is exec'd, 12 ms with an image of
  three pages), the same for a call that won as for one that did not.
- The one win whose inside was read with kprobes, as root: the thread entered its disarming
  call 165 us after its wake, the exec'ing thread came out of `release_task()` 99 us after
  that entry, and the call lasted 1377 us. So the thread stood still for some 85 us between
  its first read and its lock: a stop of the host, not a window the guest made.

## What the kernel does between the two events

- From `transfer_pid()` of `PIDTYPE_TGID` (the taking) to the siglock in `__exit_signal()`:
  two more `transfer_pid()`, two list replacements, `write_unlock_irq()`,
  `percpu_up_write()` and the start of `release_task()`.
- The exec'ing thread needs 1 to 3 us for that stretch; a thread that must fill two pages
  needs 2.7 us from its first read to its request of the lock. Without a stop the window is
  a few tenths of a microsecond.
- The host takes a busy thread off its core about a thousand times a second for 5 to 50 us
  (what-the-test-bed-costs-and-how-long-a-thread-is-held.md), which fits the rate. That the
  wins are these stops is an inference from the numbers above.
