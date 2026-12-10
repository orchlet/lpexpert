# Four socket options have the kernel patch a page of its text and drop it from the tables of every cpu

What the kernel of android17-6.18-2026-09_r2 does for four `setsockopt` calls (`UDP_ENCAP`,
`SO_ATTACH_FILTER`, `SO_TIMESTAMP`): each has it patch a page of its text, a jump label switched
or a filter copied, and drop that page from the tables of every cpu before and after; the switch
is undone by `close()` of the socket or by a work of the kernel (`netstamp_work`). That the calls
are in the filter of seccomp of the app and not refused by the policy is the image's ("The filter
of seccomp of the app: what lets the process go on and what ends it", "What the policy lets an
app read and call while it enforces, and what it refuses"), and what the calls cost is a fact of
the machine ("What it costs to make the kernel's text cold on the emulator").

Each of the four calls has the kernel patch a page of its text (a jump label switched, or a
filter copied) and drop that page from the tables of every cpu before and after.

Measured in the app, 40 times each, on a quiet emulator where four processes of the app were
just starting. The calls are undone by `close()` of the socket (the count of the label goes
down), or by a work of the kernel (the stamp of time is switched by `netstamp_work` after the
call).
