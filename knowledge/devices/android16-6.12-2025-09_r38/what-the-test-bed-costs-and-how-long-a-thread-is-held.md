# What the test bed costs and how long a thread is held

Eight guest cpus. What follows was measured on single cpus, by threads pinned to them.

## Calls

- A call in a loop on one cpu: `gettid` 4.3 to 14.3 us (387 us once in the first seconds
  after the start of an app), a read of the clock by the vDSO 0.23 to 0.40 us, `epoll_wait`
  over one empty pipe 4.9 to 18.1 us, `poll` over one 16.2 to 52.1 us, a `read` on an empty
  pipe 6.7 to 27.1 us.
- A `pselect6()` over 320 descriptors (a pipe with a byte on each descriptor whose bit is
  set in the set asked): 26.0 to 26.7 us at least, 60 to 65 us on average (166 of 300 calls
  under 30 us, two over 500 us), at most 1 ms.
- A read of a page made cold by a flush of it (the page made read-only and writable again):
  0.97 to 2.44 us; the same page warm 0.28 to 0.31 us. Two reads of the clock alone: 0.49 to
  0.62 us.

## How long a thread is held

- **A thread that spins alone on its cpu, reading the clock, sees a gap over 8 us about two
  thousand times a second**: 405 to 421 gaps in 200 ms, of which 186 to 225 over 100 us, 12
  to 15 over 500 us; the longest 0.9 to 1.1 ms. The kernel took the cpu from the thread 7
  to 10 times in the 200 ms: most of the gaps are no switch of the guest. The count of
  involuntary switches of the thread is what tells the two apart.
- **With a thread of nice 10 woken on the cpu every 300 us and a signal delivered at 5 ms**:
  26 to 37 gaps in 20 ms, 0 to 3 switches.
- **A gap follows a call.** A thread that made such a `pselect6()`, then read its clock in a
  loop and made the call again at the first gap over 8 us, made 98 calls in 4.9 ms as root
  and 9 in 0.8 ms as the app: a gap came within some 20 us of the end of each call. The
  thread was not switched in those 4.9 ms: its count of involuntary switches did not move.
  The words the call left 50 us after its end were as laid, each time they were read
  (where-two-calls-keep-their-things-on-the-stack-of-a-thread.md). The cause of the gaps is
  not known.
- **The wake of a thread by a signal**: the call the thread was in ended 190 to 205 us after
  the wake at least, 400 to 1100 us on average, at most 4 ms (as the app, once the device
  lies still).

## The kernel's text patched

- As the app, `setsockopt(SOL_SOCKET, SO_ATTACH_FILTER)` on a socket of UDP of its own was
  allowed: the first attach took 3.7 to 16.3 ms, then 1.1 to 1.9 ms on
  average once the device lies still, and the first call of no effect after an attach took
  28 to 29 us against 12.7 to 13.9 us before it. An answer of `ENOTSOCK` ("Socket operation
  on non-socket") was seen as well, from a call on descriptor 0, the standard input: an
  error of the program that called, not a refusal of the device.
  `setsockopt(IPPROTO_UDP, UDP_ENCAP, 2)` on a socket of UDP is allowed, and undoes
  with the `close()` of the socket: 27 ms the first time, 4 to 6 ms a switch once the device
  lies still, 10 to 14 ms in its first minute (averages over 37 to 1329 switches by a
  thread), 1.03 s and 1.18 s once each. The first call of no effect after a switch took 17
  to 39 us on average (at least 7.5 us) against 4 to 14 for `gettid`.
- **The cost of a flush is not to be seen while the device is busy.** In the first second
  after the app starts, over twelve attaches of the filter, the first call of no effect after
  an attach took 23.4 us against 29.0 us for the calls before it: there the calls are slow for
  other reasons. The same measure once the device lies still gives 28 to 29 us against 12.7
  to 13.9 us.
- As root the switch took 27.5 ms once; the first call after it 15.2 us and the next 14.4,
  against 14.7 before it, on the cpu that made the switch.

## An exec, a kill

- **An exec of a static binary of the size of the exploit** (the image is main() 26 ms after
  the exec was entered once the device lies still, as the app): 17.3 ms of cpu for it (user
  3.9 ms, system 11.6 ms), 106 minor faults, 1.6 voluntary and 3 involuntary switches. The
  pipes that the image hands over were sent 5 ms later. In the first seconds after the
  snapshot, as root: 57 to 145 ms from the exec to main(), 19 to 22 ms of cpu.
- **Where that time goes.** As the app, over 1770 to 1788 execs on each of
  three cpus once the device lies still: main() 28.9 to 32.7 ms after the exec was entered, and the first constructor of
  the image 26.7 to 31.7 ms after it. So 26 to 32 ms are spent before the first constructor
  (the exec in the kernel, then what the library does before the constructors), and 1 to 2 ms
  after it. The cpu time of the thread at the entry was 18.5 to 18.7 ms (user 4.1 to 4.3 ms,
  system 12.5 to 12.8 ms), with 110 minor faults.
- Over 412 to 810 execs on each of three cpus in the first minute after the app started:
  main() 39 to 59 ms after the exec was entered, and the first constructor 35 to 55 ms after
  it; the cpu time of the thread 16.8 to 19.1 ms.
- **An exec of a small image in a memfd** (4352 bytes, no library): as the app, with the
  policy permissive, a thread exec'd it with `execveat()` (an empty path and `AT_EMPTY_PATH`
  on a descriptor of the memfd that was still open for writing) about 3000 times in 13 s on
  three cpus, and none was refused. A cycle around such an exec (the image made ready again,
  the kernel's text patched before it, a call of about 0.3 to 1 ms) took 13.4 to 13.8 ms,
  against 28 to 31 ms for the image of the size of the exploit once the device lies still.
- **A process killed with SIGKILL** was waitable 1.2 ms after the kill as the app, 5.3 ms
  and 34 ms as root.
- **A process killed with SIGKILL while one of its threads was in an exec** ended 1.2 to
  8.7 ms after the kill (the image of the size of the exploit) and 3.9 to 11.8 ms
  after it (the small image in a memfd), as the app.
