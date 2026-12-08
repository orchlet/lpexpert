# An exec of a static image of 800 KB costs 30 ms and lets 120 cycles a second; one of three pages costs 5 ms and lets 337

**Measured as the app, with the policy enforcing.** A process of two threads whose second
thread execs, so that each cycle of the process is one exec. The image is the app's own, a
static executable of about 800 KB, or an image of 4352 bytes in a memfd (three pages). Four
such processes at a time, each helped by two threads of the app on another cpu.

- A cycle of the big image is 32 to 34 ms late after the start and 44 to 71 ms in its first
  30 s: 94 to 130 cycles a second for four processes (22 to 31 a second for each, late in
  the time measured). A cycle of the small image is 4 to 5.5 ms: 337 a second for four, and
  four processes of it are made in 0.4 s. The cycles a second are what decide how many wins
  a time gives
  (a-race-between-a-pid-lookup-and-a-sighand-lock-is-won-once-in-35000-attempts.md).
- The start of the big image is what costs: `main()` comes 21.8 to 23.0 ms after the exec was
  entered, and the cpu time of the thread there is 17.8 to 18.1 ms (user 4.2 to 4.3, system
  11.9 to 12.0), with 107 minor faults. Where the time goes (the kernel's exec, the faults,
  the start of the C library) was not measured.
- Around the exec, in a cycle of the big image: from the leave of the thread that execs to
  its entry into the exec 2.5 to 6 ms (a thread that polls a word with sleeps of 50 us loses
  the rest: a timer of the guest is met half a millisecond to milliseconds late, and a wait
  that is woken, `waitid` or a futex, takes under a millisecond); from `main()` to the making
  of the thread that will exec next about 1 ms; 32 pipes 3.5 to 5 ms (130 us each); their
  read ends sent over a unix socket 0.5 to 1 ms; from the exec entered to the closing of the
  last descriptor of the old leader 2.0 to 2.7 ms.
