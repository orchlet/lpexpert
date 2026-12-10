# The end of a grace period releases the callbacks of every task, on every cpu

What the kernel of android16-6.12-2025-09_r39 does at the end of a grace period: every callback
that waited for it, on every cpu, runs then, and only callbacks already out of a bypass queue
wait for one, so that the flush asked for on a cpu moves every lazy callback queued on that cpu
into the wait. The counts of that trace are facts of the machine ("A page of order one given
back by a kthread of RCU: where it is taken again, and how soon").

## The end of a grace period releases the callbacks of every task

A flush asks for a grace period, and a grace period ends for all: every callback that waited
for it, on every cpu, runs then. Shown in the trace of the order-1 pages freed and taken in
the window of a grace period. Only callbacks already out of a bypass queue wait for a grace
period: the flush that precedes the grace period asked for on a cpu moves into the wait every
lazy callback queued on that cpu, the system's along with the caller's own, which is why
hundreds of pages come back with the caller's.
