# What eight busy cpus get for a `gettid` on the emulator

What a `gettid` in a loop costs by the number of cpus busy at once, on the emulator, on the
kernel of android16-6.12-2025-09_r38 in the image
`aosp_cf_arm64_only_phone-userdebug-15581820`: a cost measured with all the threads of a
process running at once is not the cost on a cpu. What one `gettid` costs on an idle cpu is in
"What a call costs alone in a loop on one cpu on the emulator".

All measured with eight threads of one process, one a cpu, each alone on its cpu for 2000
`gettid` (10 ms on an idle cpu) or looping at once; the costliest of the threads is what is
given.

- **Measured one at a time, each alone on its cpu**: 3.9 to 8.7 us on every cpu once the
  device is quiet. Before that one or two cpus at a time show 10 to 316 us at a tick
  (125.5 us at 31 s, 145.0 us at 36 s, 136.1 us at 61 s, 316.0 and 302.0 at 36 s, 217.2 at
  61 s) while the others show 4 to 15: a cpu that is idle when asked is not left idle for
  the 10 ms of the measure. In 66 ticks from 75 s to 141 s after the app starts, 33 % had fewer than
  five of the eight cpus under 9 us, and 2 had none; the rest had five to eight. At most
  ticks one to three cpus cost 10 to 120 us and the others 4 to 8 us. At one tick all
  eight cost 9.6 to 17.0 us, at another 9.8 to 52.0 us: the bursts last longer than the
  measure, lie on one to three cpus or on all eight for a moment, and come and go within
  seconds.
- **With 1, 2, 4 and 8 threads looping at once, one a cpu**: 1 thread 4.4 to 28.6 us; 2:
  4.7 to 15.6 us (158.0 and 164.7 us at single ticks); 4: 5.6 to 30.9 us (405.4 us once);
  8: 15.4 to 66 us at most ticks, and 113 to 719 us at some, in the first minute and at
  61, 100 and 141 s. So four busy cpus are served as one is, and eight busy cpus are each
  served at about a quarter to a third of the speed of one: a cost measured with all the
  threads of a process running at once is not the cost on a cpu.
- **A thread alone on its cpu sees 3.8 to 8.5 us while its seven brothers loop**, mostly 4
  to 5 us; at 32.5 s after the app starts, the cpus 97 % busy, 110 to 129 us on all eight. The main
  thread alone saw 4.1 to 21.9 us from 121 s after the app starts on, and 41 to 488 us in the first
  100 s (487.6 us at 30.7 s: 2000 calls in 975 ms).
- **On at least one of the eight cpus a `gettid` never cost under 16 us in the 30 s from
  139.8 s to 170.6 s after the app started**: 16.4 to 199.5 us in 57 samples, on eight
  threads at once with the main thread on the cpu of the first, the threads all looping
  whenever one measured. That is what eight busy cpus get for a `gettid`, not the state of one cpu.
