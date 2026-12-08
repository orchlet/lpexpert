# A read of a cold page costs a microsecond and a half

A read of a user page that was made cold (the page made read-only and writable again, which
flushes its entry) cost 1.91 us; the same page read warm, 0.29 us; two reads of the clock
alone, 0.50 us. The fill of the emulator's table of a cpu costs about 1.6 us for one page.

Measured once, as the shell user, on a system that was loaded (a `gettid` cost 17 us, a
`poll` 26 us, where a quiet one answers in 6 and 7 us). So a path that reads two pages that
are not in the table of its cpu is about 3 us slower than the same path with them warm, and
more pages cost more: a thread whose death touches many pages cold takes a millisecond where a
warm one takes a fifth.

The second number is an inference from two measurements (the same death measured at 200 us
after a short wait and at a millisecond and more after a long one), not a measurement of the
pages.
