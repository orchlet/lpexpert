# An app may have the kernel patch its text with a socket option, and the calls after it pay a fill

Four `setsockopt` calls are in the filter of seccomp of the app and are not refused by the
policy while the device enforces. Each has the kernel patch a page of its text (a jump label
switched, or a filter copied) and drop that page from the tables of every cpu before and
after.

| call | made | undone |
|---|---|---|
| `setsockopt(fd, IPPROTO_UDP, UDP_ENCAP, 2)` on a socket of IPv4 | 9.5 ms | 10.8 ms |
| the same on a socket of IPv6 | 10.8 ms | 11.7 ms |
| `SO_ATTACH_FILTER` with a classic filter of one instruction on a unix socket in datagram mode | 9.6 ms | 2.1 ms |
| `SO_TIMESTAMP` on a socket of IPv4 | 1.5 ms | 2.5 ms |

Measured in the app, 40 times each, on a quiet device where four processes of the app were
just starting. The calls are undone by `close()` of the socket (the count of the label goes
down), or by a work of the kernel (the stamp of time is switched by `netstamp_work` after the
call).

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
