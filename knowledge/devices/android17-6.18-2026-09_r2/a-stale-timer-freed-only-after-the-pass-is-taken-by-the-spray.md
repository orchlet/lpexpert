# A stale timer freed only after the pass is taken by the spray

Seven racers delete 512 timers each in a pass, on one helper. A block of the deferred free
holds 508 entries, so a block is full at the 508th delete of every racer, the end of the
pass, and the four that follow are handed to the same grace period. The owner waits 60 ms
after the image of the last exec is up, then deletes its anchor, then every thread sprays 800
sticky routing headers.

Run 42, as the app: a win in round 40 was converted ("ESCAPED" at t=43.7 s, the escaped
token readable), with no page of a timer freed while other racers were still deleting; no
panic in 204 rounds. In runs 40 and 41 (1016 timers a racer) the first block was free in
the middle of the pass, which is the exposure that ended in the panic of run 38.

So all the frees of a pass can be left to the end of the pass: the grace period is over
within the 60 ms, or lands during the spray (50 to 90 ms), often enough for the one win of
that run. Whether a win is ever lost there is not shown by this run.

## The final code does not follow this

From run 54 on a racer deletes 2048 timers a round (the limit of descriptors lets it), so the
blocks of 508 fill three times inside a pass of a few hundred ms, and a stale timer won early
in a pass is freed while the other racers still delete. No panic came of it in the nine runs 54
to 62 (exit status 0 in each), and the three wins that went on to ROOT (runs 55, 59, 62) were
all converted. What stands between that exposure and the panic of run 38: the anchor keeps
the collector of the helper off the stale node until after the pass, and a freed page keeps
its bytes until a spray takes it. Not shown by a run: what happens when something else
allocates such a page before the spray.
