# A race between a pid lookup and a sighand lock, against a non-leader exec: about one win in 5,400 attempts

The race measured: a relative `clock_nanosleep()` on the SCHED clock of the process of another
process of the app (the CPU clock of the whole process, `(~pid << 3) | 2`), asked for an hour and
cut by a signal, whose disarming call looks that process up by its pid and then asks for its
sighand lock, against a non-leader exec of the same process, repeated by a thread that is not
the leader. A win is a call that answers `-EINTR` with the time asked still in `rmtp` while the
clock of the target grew over the call. The thread that sleeps is woken a chosen time after the
mark, the closing of the last descriptor of the old leader, the time swept over 0 to 60 us in
steps of 4; every thread at nice -20; and before each exec the kernel's text is made cold (a
classic filter of BPF attached to a socket, or the key of the encapsulation of UDP switched:
what-the-test-bed-costs-and-how-long-a-thread-is-held.md).

## The rate

- **As the app, the policy enforcing, the image of the program as what is exec'd**: six wins in
  about 32,500 attempts over seven boots, one in about 5,400. Over three such threads together
  87 attempts a second once the device lies still, 64 a second over a measurement of 168 s, 10
  to 25 a second in the first minute. In six of the seven boots the first win came 50 to 111 s
  after the program started; in the seventh, 10,773 attempts in 168 s had none.
- **With the small image in a memfd as what is exec'd**, the policy permissive: four wins in
  about 17,300 attempts, one in about 4,300; 130 to 230 attempts a second; a win came 13 to 41 s
  after this race began.
- **The wakes that won** came 4 to 60 us after the mark, at nine of the sixteen offsets of the
  sweep: 4, 12, 24, 28, 36 (twice), 40, 44, 56 and 60 us. No offset stands out.
- The race was won with the filter of BPF as the patch, with the key alone (a boot in which the
  filter was refused to the program), and with both in one race.

## What a win looks like

- From the wake of the sleeping thread to the return of its call, the calls that won took 240
  to 633 us. The calls that did not win end 180 to 200 us after their wake at the shortest,
  with means of 280 to 1280 us (lifted by calls that end up to 4 ms after the wake). The length
  of a call does not tell a win.
- The whole duration of the call, from the arm of the sleep to its return, is the time the
  thread slept: one cycle of the target, 28 to 31 ms with the image of the program once the
  device lies still, 38 to 55 ms in its first minute, 13.4 to 13.8 ms with the small image.
- Every attempt answers `-EINTR`. A disarm that ran answers with less than the time asked,
  since the clock of the target grew over the call. No attempt answered `ESRCH` at the arm.

## What the kernel does between the two events

- Read in the tree: from `transfer_pid()` of `PIDTYPE_TGID` (the taking) to the siglock in
  `__exit_signal()` lie two more `transfer_pid()`, two list replacements, `write_unlock_irq()`,
  `cgroup_threadgroup_change_end()` and the start of `release_task()`. A read of the sighand
  after the store of NULL answers NULL, through the loop of the lock as well.
- **Where the taking lies.** With a stall (a kprobe) put between the two reads of the racer, as
  root, thirteen attempts with the racer woken 0 to 50 us after the mark gave one win, with the
  racer woken 28 us after it: the taking comes some 45 us after the mark, within some 20 us.
  The mark is seen by a `poll()`, which takes 16 to 52 us, and the racer enters its call 380 to
  420 us after its wake, so no offset is exact.
- **Not measured here**: the time from the first read of a racer to its request of the siglock,
  with and without the patch of the text, and the time from the taking to the lock. From the
  cost of a cold read (1 to 2.4 us against 0.3 warm) the first is about 2 us with two or three
  cold reads.
- **That a win is a stop of the host is an inference.** A busy thread alone on its cpu is held
  about two thousand times a second for 8 us and more, and a few hundred times for 100 us and
  more (what-the-test-bed-costs-and-how-long-a-thread-is-held.md). Nothing seen as the app says
  what held a racer between its two reads.
