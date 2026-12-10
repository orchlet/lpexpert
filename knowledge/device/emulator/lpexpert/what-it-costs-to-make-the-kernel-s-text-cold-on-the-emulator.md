# What it costs to make the kernel's text cold on the emulator

What it costs, on the emulator, to have the kernel patch a page of its text and drop it from
the tables of every cpu, and what the calls after it pay: a classic filter of BPF attached to
a socket, the key of the encapsulation of UDP switched, and four socket options. That each has
the kernel patch a page of its text and drop that page from the tables of every cpu is the
kernel's ("Four socket options have the kernel patch a page of its text and drop it from the
tables of every cpu"); that the app is allowed the calls is the image's ("What an app may call
on this image while the policy enforces, and what is refused to it", "What the policy lets an
app read and call while it enforces, and what it refuses"). Measured as the app and as root,
on the kernel of android16-6.12-2025-09_r38 in the image
`aosp_cf_arm64_only_phone-userdebug-15581820`, and on the kernel of android17-6.18-2026-09_r2
in the image `aosp_cf_arm64_only_phone-userdebug-17087704`. What a read of a page made cold
costs is in "What a call costs alone in a loop on one cpu on the emulator".

## On the kernel of android16-6.12-2025-09_r38

- As the app, `setsockopt(SOL_SOCKET, SO_ATTACH_FILTER)` on a socket of UDP of its own: the
  first attach took 3.7 to 16.3 ms, then 1.1 to 1.9 ms on
  average once the device lies still, and the first call of no effect after an attach took
  28 to 29 us against 12.7 to 13.9 us before it. An answer of `ENOTSOCK` ("Socket operation
  on non-socket") was seen as well, from a call on descriptor 0, the standard input: an
  error of the program that called, not a refusal of the device.
  `setsockopt(IPPROTO_UDP, UDP_ENCAP, 2)` on a socket of UDP undoes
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

## On the kernel of android17-6.18-2026-09_r2: four socket options

Measured in the app, 40 times each, on a quiet device where four processes of the app were
just starting; a call is undone by `close()` of the socket, or by a work of the kernel.

- `setsockopt(fd, IPPROTO_UDP, UDP_ENCAP, 2)` on a socket of IPv4: made, 9.5 ms; undone,
  10.8 ms.
- The same on a socket of IPv6: 10.8 ms; undone, 11.7 ms.
- `SO_ATTACH_FILTER` with a classic filter of one instruction on a unix socket in datagram
  mode: 9.6 ms; undone, 2.1 ms.
- `SO_TIMESTAMP` on a socket of IPv4: 1.5 ms; undone, 2.5 ms.

Of these calls:

- **Too slow to come between two events a few tens of microseconds apart.** The first of
  these calls made by a process is the longest: 42 to 104 ms.
- **What it costs after it.** A call of no effect (`gettid`) cost 25.4 us before the first
  `SO_ATTACH_FILTER`, 42.3 us for the first call after it and 38.3 us for the next: the table
  of the kernel's half of that cpu was dropped. The first system call made right after a
  switch took 50 to 190 us on average, at least 8 us, where the same call takes about 15 us
  when nothing was switched and 40 us as the second call after a switch. The cost of a call
  is noisy (22 to 26 us at times around a flush): one call does not tell whether the table
  was dropped.
- **The two ways differ in what they wait for.** `UDP_ENCAP` switches a key of the kernel,
  one at a time for the whole kernel: it took 3.2 to 5.4 ms on average in the app (at most 65
  to 264 ms), and about 250 switches a second is the most it gives. `SO_ATTACH_FILTER` on a
  socket of UDP of the app's own waits for nothing: after the first, one attach took 1.5 to
  2.0 ms on average, at most 25 to 54 ms.
