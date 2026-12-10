# How late a woken thread runs, and what a wake costs, on the emulator

What a wake costs on the emulator and how late the woken thread runs: a thread woken by a
futex, by a signal, or for a command; a thread that wakes another through a socket; and a
signal sent to a sleeper on another cpu. Measured as the app on the kernel of
android16-6.12-2025-09_r38 in the image `aosp_cf_arm64_only_phone-userdebug-15581820`, and on
the kernel of android17-6.18-2026-09_r2 in the image
`aosp_cf_arm64_only_phone-userdebug-17087704`. The costs of `bench/costs.py` for
a wake are in "What a call costs alone in a loop on one cpu on the emulator"; how late a thread
of the app is served in the background groups is in "What the background groups cost a thread
of the app on the emulator".

## On the kernel of android17-6.18-2026-09_r2

- A thread at the highest priority, asleep in a wait on a futex on a cpu that is idle for two
  thirds of the time, woken by a futex wake from another cpu: asked to make a call 215 to
  285 us after the wake and to skip it when more than 100 us late, it made 6 to 10 of 100
  (1137, 1545, 1248 and 983 of about 15,100 on four such threads). In the rest the thread did
  not run within 300 us of the wake, in nine cases of ten.
- A thread woken by a signal sent from a thread spinning on the cpu it is pinned to
  (`tgkill`) reaches its next call 105 to 180 us after the wake.
- The call that sends a signal to a sleeper on another cpu (`tgkill`) took 250 to 330 us on
  average (the least of the means seen 187 us, the most 6 ms), with the pages of the kernel
  made cold by patches of the text. A signal sent that way is not delivered within 25 to
  45 us of the beginning of the call.

## On the kernel of android16-6.12-2025-09_r38

- **The wake of a thread by a signal**: the call the thread was in ended 190 to 205 us after
  the wake at least, 400 to 1100 us on average, at most 4 ms (as the app, once the device
  lies still).
- In the first minute after the app starts, as the app: **eight threads asleep on a futex**,
  woken for a command and answering it: 30 to 139 ms for all eight. 96
  `setsockopt(IPV6_RTHDR)` of a thread woken for them took 264 to 1580 ms.
