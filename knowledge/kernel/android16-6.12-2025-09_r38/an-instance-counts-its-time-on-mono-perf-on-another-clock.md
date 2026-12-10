# An instance of tracefs counts its time on mono, and the samples of perf on another clock

The clocks of the two records of one event on this kernel: an instance of tracefs counts its
time on `mono`, the clock of a `CLOCK_MONOTONIC` of the guest, and an event of perf stamps
its samples with the clock of the scheduler unless it asks for another (`use_clockid` with
`CLOCK_MONOTONIC`).

- **An instance counts its time on `mono`, the clock of a `CLOCK_MONOTONIC` of the guest;
  the samples of perf are on another clock.** `trace_clock` takes `mono`. An event of perf
  stamps its samples with the clock of the scheduler unless it asks for another
  (`use_clockid` with `CLOCK_MONOTONIC`). The two were about 137 ms apart at 485 s after
  boot: an object that an instance shows made between 485.210525 and 485.212174 was stamped
  485.347367 by perf. With `use_clockid` and `CLOCK_MONOTONIC` on the event, its samples
  carry the times of an instance on `mono`: an object was stamped 485.815404 by perf and
  made, by the instance, among 32 between 485.814099 and 485.815886.
