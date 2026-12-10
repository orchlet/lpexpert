# How often the race between a pid lookup and a sighand lock is won against a non-leader exec

How often one race is won on the emulator, what a win looks like, where the taking of the pid
lies in time, and why a win is taken to be a stop of the host. The race, as measured on the
kernel of android16-6.12-2025-09_r38 in the image
`aosp_cf_arm64_only_phone-userdebug-15581820`: a relative `clock_nanosleep()` on the SCHED
clock of the process of another process of the app (the CPU clock of the whole process,
`(~pid << 3) | 2`), asked for an hour and cut by a signal, whose disarming call looks that
process up by its pid and then asks for its sighand lock, against a non-leader exec of the
same process, repeated by a thread that is not the leader. A win is a call that answers
`-EINTR` with the time asked still in `rmtp` while the clock of the target grew over the call.
The thread that sleeps is woken a chosen time after the mark, the closing of the last
descriptor of the old leader, the time swept over 0 to 60 us in steps of 4; every thread at
nice -20; and before each exec the kernel's text is made cold (a classic filter of BPF
attached to a socket, or the key of the encapsulation of UDP switched: "What it costs to make
the kernel's text cold on the emulator"). On the kernel of android17-6.18-2026-09_r2, in the
image `aosp_cf_arm64_only_phone-userdebug-17087704`, the same race was measured on the
process CPU clock of another process of the app, the thread that sleeps woken a chosen time
after the last descriptor of the old leader closed, the mark that comes before the exec'ing
thread's taking of the pid. What the kernel does between the two events is the kernel's
("What the kernel does between the taking of a pid and the siglock of a dying leader", under
android16-6.12-2025-09_r38; "From the taking of the tgid to the siglock in __exit_signal():
two more transfer_pid(), two list replacements, write_unlock_irq(), percpu_up_write() and the
start of release_task()", under android17-6.18-2026-09_r2).

## The rate on the kernel of android16-6.12-2025-09_r38

- **As the app, the policy enforcing, the image of the program as what is exec'd**: six wins
  in about 32,500 attempts over seven boots, one in about 5,400. Over three such threads
  together 87 attempts a second once the device lies still, 64 a second over a measurement of
  168 s, 10 to 25 a second in the first minute. In six of the seven boots the first win came
  50 to 111 s after the program started; in the seventh, 10,773 attempts in 168 s had none.
- **With the small image in a memfd as what is exec'd**, the policy permissive: four wins in
  about 17,300 attempts, one in about 4,300; 130 to 230 attempts a second; a win came 13 to
  41 s after this race began.
- **The wakes that won** came 4 to 60 us after the mark, at nine of the sixteen offsets of the
  sweep: 4, 12, 24, 28, 36 (twice), 40, 44, 56 and 60 us. No offset stands out.
- The race was won with the filter of BPF as the patch, with the key alone (a boot in which
  the filter was refused to the program), and with both in one race.

## The rate on the kernel of android17-6.18-2026-09_r2

- As the app, with the policy enforcing: about one win in 35,000 attempts at 115 attempts a
  second (four wins in about 140,000), the wake swept over 150 to 270 us after the mark. With
  an image of three pages as what is exec'd: 337 attempts a second and about one win in 5,000
  attempts, too few wins to trust.
- As the shell user, with the kernel's text made cold before every attempt (a thread that
  returns from a system call over cold text pays a fill for each of 50 pages and more): one
  win in 3,100 attempts.
- The wakes that won came 160 to 270 us after the mark: too few and too spread to centre a
  sweep on.

## Where the taking lies, on the kernel of android16-6.12-2025-09_r38

- **Where the taking lies.** With a stall (a kprobe) put between the two reads of the racer,
  as root, thirteen attempts with the racer woken 0 to 50 us after the mark gave one win,
  with the racer woken 28 us after it: the taking comes some 45 us after the mark, within
  some 20 us. The mark is seen by a `poll()`, which takes 16 to 52 us, and the racer enters
  its call 380 to 420 us after its wake, so no offset is exact.
- **Not measured here**: the time from the first read of a racer to its request of the
  siglock, with and without the patch of the text, and the time from the taking to the lock.
  From the cost of a cold read (1 to 2.4 us against 0.3 warm) the first is about 2 us with
  two or three cold reads.

## What a win looks like

On the kernel of android16-6.12-2025-09_r38:

- From the wake of the sleeping thread to the return of its call, the calls that won took 240
  to 633 us. The calls that did not win end 180 to 200 us after their wake at the shortest,
  with means of 280 to 1280 us (lifted by calls that end up to 4 ms after the wake). The
  length of a call does not tell a win.
- The whole duration of the call, from the arm of the sleep to its return, is the time the
  thread slept: one cycle of the target, with the image of the program or with the small image
  ("What an exec and a kill cost on the emulator").
- Every attempt answers `-EINTR`. A disarm that ran answers with less than the time asked,
  since the clock of the target grew over the call. No attempt answered `ESRCH` at the arm.

On the kernel of android17-6.18-2026-09_r2:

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
- For the stretch from the taking of the tgid to the siglock, the exec'ing thread needs 1 to
  3 us; a thread that must fill two pages needs 2.7 us from its first read to its request of
  the lock. Without a stop the window is a few tenths of a microsecond.
- The host takes a busy thread off its core about a thousand times a second for 5 to 50 us
  ("How long a busy thread is held on the emulator, and how often"), which fits the rate.
  That the wins are these stops is an inference from the numbers above.

## That a win is a stop of the host is an inference

On the kernel of android16-6.12-2025-09_r38: a busy thread alone on its cpu is held about two
thousand times a second for 8 us and more, and a few hundred times for 100 us and more ("How
long a busy thread is held on the emulator, and how often"). Nothing seen as the app says
what held a racer between its two reads.
