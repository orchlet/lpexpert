# The first seconds after the app starts are slow, and not alike from one boot to the next

What the emulator does from the moment a program of the app starts, on a boot begun from the
snapshot, and what that costs the program in its first minutes: when a run begins by the
kernel's clock, how long the services of the image run then, how busy the cpus are, what calls
cost in that minute, and what the kernel's log shows around it. Which services run, and what
the log shows at work, is the image's ("What runs around an app on this image, as the kernel's
log shows it", "What runs around an app, as the kernel's log shows it"); the times and the
shares of the cpus are the emulator's. Measured on the kernels of android16-6.12-2025-09_r35,
android16-6.12-2025-09_r38 and android16-6.12-2025-09_r39 in the image
`aosp_cf_arm64_only_phone-userdebug-15581820`, and on the kernel of android17-6.18-2026-09_r13
in the image `aosp_cf_arm64_only_phone-userdebug-17087704`, as the app and as root where the
text says so.

## When a run begins, by the kernel's clock

- On the kernel of android16-6.12-2025-09_r35: the first line about the app's program in the
  last lines of the log is a refused read of `enforce`, stamped 457 s of the kernel's clock in
  each of the four boots. By the clock of the app's program that read comes 111 s after the
  app's start; the read at the app's start, answered errno 13 as well, is before the excerpt.
  So the app starts at about 346 s of the kernel's clock. A program of the shell user starts at
  about 340 s.
- On the kernel of android16-6.12-2025-09_r38: a run as the app begins at about 355 s of the
  kernel's clock; a run as the shell user at 342 to 344 s.
- On the kernel of android16-6.12-2025-09_r39: the program starts on the snapshot at about
  355 s of the kernel's clock.

## The first seconds are busy, and not alike from one boot to the next

- On the kernel of android16-6.12-2025-09_r35, the first second of the app is not alike from
  one boot to the next: the lines of the environment came within 50 ms of the start in three
  boots, 10 to 30 ms apart in the fourth.
- On the kernel of android16-6.12-2025-09_r39: `/proc/vmstat`'s `pgfree` grew by 35510 pages in
  a second in the first seconds after the app starts (measured from 55 to 155 ms after it
  began); the system was quiet by the seventh second. A fresh process there finds every cpu
  busy: eight `sched_setaffinity` in turn took 27 s of wall.

  **The first seconds after the app starts are slow, in wall time.** `sched_setaffinity` to
  each cpu in turn with 24 timer pairs on each (192 calls, 5 ms of cpu time) took 27 s;
  `/proc/vmstat` counted 35510 pages freed a second in the first 100 ms. By the seventh second
  a timer cost 27 us and a fork 218 ms. The rest is in "How long a busy thread is held on the
  emulator, and how often" (a second on a virtual cpu sees hundreds of stops) and in "What a
  call costs alone in a loop on one cpu on the emulator" (a wake of another cpu costs 334 us).
  At the start of the app the probe printed two consecutive lines 50 s apart.

  The first half minute after the snapshot is busy, and not alike from one boot to the next.
  Once the device is permissive the app reads `/proc/vmstat`: a thread that waited for quiet
  counted 2840 pages freed a second and waited 1.06 s.

  A boot may keep one cpu busy for long. On one boot seven of the eight cpus were quick only
  after 35 s (the costliest of the seven 88 us), and a later wait for all eight ran out after
  15 s with the same seven.
- On the kernel of android17-6.18-2026-09_r13, the image is not quiet on every boot: on one,
  `artd` ran for 89.7 s in the background and `vendor.ril-daemon` was restarted while the app
  ran, and allocations that worked on the other boots took nothing in three cycles of three.

## The services of the image, and how long they run

On the kernel of android16-6.12-2025-09_r38:

- **A service of the system runs for 65 to 111 s after the snapshot.** The kernel's log:
  `init: Service 'artd' (pid 5045) exited with status 0 oneshot service took 111.546997
  seconds in background`, ended at 450.8 s of the kernel's clock on one boot, and `... took
  81.244003 seconds ...`, at 420.86 s on another: about 95 s and about 65 s into a run as
  the app.
- **A bug report is taken on every boot, and the app starts inside it.** The kernel's log
  names `dumpstate` (pid 3989) and `bugreportd` (pid 5093, `bugreport_procd`) with `top`,
  `lsof`, `logcat` and `df`, and `init: Service 'bugreportd' (pid 3989) exited with status 0
  oneshot service took 311.763000 seconds in background`. The device lies still only from
  about 130 s after the app starts.

## How busy the cpus are

On the kernel of android16-6.12-2025-09_r38, measured as root:

- Root reads the share of all the cpus that was busy from the first line of `/proc/stat`: the
  time the cpus spent in each state, read twice a second apart. The app cannot: `/proc/stat`
  and `/proc/loadavg` are refused to it.
- `bugreport_procd` takes 320 to 500 % of a cpu until about 84 to 90 s after the app starts,
  `lsof` 490 % around 46 to 68 s, and from about 98 s to 135 s `binder:3989_2`, `logcat` and
  `logd` take 125 to 370 % of a cpu. With it `surfaceflinger` took up to 1556 % of a cpu,
  `system_server` 585 %, `systemui` up to 827 %: all the cpus together were 91 to 100 % busy
  for its first 40 s, 52 to 76 % at 46 to 80 s, 19 to 37 % from 86 s and about 5 to 7 % at
  141 s.

## What calls cost in that minute

On the kernel of android16-6.12-2025-09_r38:

- **A `gettid` in a loop on one cpu does not say that the system is idle.** At 39 and 40 s
  after the app starts it cost 4.6 and 5.2 us (4.0 idle) and an option 18 us, while the
  service still ran. In its first 32 s a `gettid` of the app cost 8 to 14 us (223 us in one
  sample) and an option 15 to 143 us, measured in a loop on one cpu; in the first 10 s it cost
  14 to 31 us, and 387 us once at 55 s. In the last 45 s of the wait for quiet a `gettid` cost
  5 to 14 us. The lines of a probe that prints in a loop came 15 ms apart in a slow minute.

Costs in that minute, as the app:

- 16384 `mmap(MAP_FIXED)` of a page by one thread took 3.7 to 6.2 s on one boot and 12.7
  to 15.8 s on another; 4096 of them 1.05 s in the first seconds after the app starts.
- 384 options of 184 bytes by each of eight threads, one a cpu: 70 ms, 1.4 s and 4.7 s; 192
  options by each of them 36 ms, 230 ms and 2.0 s. In such a minute one option in three or
  two came more than 200 us after the one before it.
- 15136 `socket(AF_INET6, SOCK_DGRAM)` by eight threads in 1.9 s on one boot; 31744 by
  eight threads, 3968 each, 38.8 to 41.0 s, and 148.1 s on a boot when the device lay still
  only at 151 s.
- **A thread that is signalled in a killable wait may sleep again**: the count of its
  voluntary changes of context in `/proc/<pid>/status` grew at once in one case, 330 ms
  after the signal in another and 3.4 s in a third.

What else that minute costs is elsewhere, measured in it: a grace period asked for by the
main thread ("How long a grace period asked for with membarrier(MEMBARRIER_CMD_GLOBAL) takes
on the emulator"), one `mprotect()` over 16384 single-page mappings ("How long one mprotect
over many one-page mappings holds the lock of the mm on the emulator"), eight threads woken
from a futex ("How late a woken thread runs, and what a wake costs, on the emulator"), and an
exec by a thread woken for it ("What an exec and a kill cost on the emulator").

## What the kernel's log shows around it

- On the kernel of android16-6.12-2025-09_r35, before the line of 457 s: `avc: denied { search }
  for comm="df" ... scontext=u:r:dumpstate:s0` at 418 s (a bug report is being taken) and
  `rust_binder: Transaction failed: BR_FAILED_REPLY { source: EACCES } my_pid:3951`, eight
  times, at 427 s.
- On the kernel of android16-6.12-2025-09_r35, after the policy is made permissive: `audit:
  rate limit exceeded`, `audit_lost` up to 168, and `avc: denied { getattr }` and `{ map }` for
  `path="/dev/__properties__/..."` from `priv_app`, `untrusted_app`, `untrusted_app_30`,
  `system_app` and `platform_app`, with `permissive=1`: the services of the framework are at
  work, 1 to 7 s after the program ended.
- On the kernel of android16-6.12-2025-09_r38, near the end of the first three minutes after
  the app starts: `apexd` (pid 6835) "88 packages restored", `init: Service 'apexd' (pid 6835)
  exited with status 0 oneshot service took 6.955000 seconds in background`, `init: Sending
  SIGKILL to service 'idmap2d'`, `init: starting service 'virtualizationservice'`, at 170 to
  178 s after the app starts; `logd: Skipping entries from slow reader`; `crash_dump64` for a
  process of the bluetooth service (uid 1002, `sig=6`).
