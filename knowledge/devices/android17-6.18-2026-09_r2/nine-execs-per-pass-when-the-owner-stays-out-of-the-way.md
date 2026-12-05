# Nine execs per pass when the owner stays out of the way

**Measured on the emulator as it was.** It was made faster on 2026-12-05: every read of the virtual
counter had taken the lock of the emulator, and a thread that found that lock taken was put to sleep at
once.

On the emulator as it is, by the wall clock and by the median over the lines of the racers in four runs
of the same exploit: to arm a timer 46 us for its two calls, to delete one 47 us, to spray an object
33 us and to clear one 29 us; a racer made 1.4 rounds a second (0.6 as it was). The cpu time of a racer
per call was not measured again; by `bench/costs.py` an exec of a static binary of 9 MB from the thread
that leads costs 7.9 ms of the time of its process on its cpu (10.6 as it was).

The owner thread (the one that feeds the helper) demoted to nice 15, waiting with
`poll(5 ms)` and `usleep(1 ms)`: the helper of a pass (195 ms) ran 9.2 exec cycles
(1274 execs in 139 rounds) and spent 18.3 ms of guest cpu on one cycle, 86 % of the pass.

Shown by run 29 and run 28 (10.4 execs per pass, 20.2 ms per cycle), as the app, the
helper forked from the spawner. Before: 5.0 execs per pass and 25-31 ms per cycle with
the owner at nice 0 polling every millisecond (runs 26 and 27).

The racers in the same runs, own cpu per call: create and arm 85-100 us (113-116 us with
the owner at nice 0), delete 58-71 us, spray one object about 50 us, clear one about 50 us.
Wall minus own: 30-50 us (create), 25-35 (delete), 15-35 (spray, clear). A round took
1.27 s (1.18 s before): the owner's own spray and clear are 330 ms on its cpu.

What it gives: the cycle cost that is left is the exec of the binary itself (about 800 KB).
The rate of exec events per pass, not per second, is what the race sees.

Also from run 29: `/sys/fs/selinux/enforce` is not readable by the app ("thread 7:
/sys/fs/selinux/enforce: not readable"). An `open` of the escaped token each round leaves
four audit records per round in the kernel log ("avc: denied { open } for
comm="libexploit.so" path="/data/local/tmp/lpx/escaped-token" ... tcontext=u:object_r:
trace_data_file:s0 tclass=file permissive=0"), enough to fill the last 20 KiB of it.
