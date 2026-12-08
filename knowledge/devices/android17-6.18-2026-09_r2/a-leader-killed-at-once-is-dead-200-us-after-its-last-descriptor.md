# A thread-group leader killed at once loses its tgid 200 us after its last descriptor closes

A process of two threads execs in the second: the first (the leader) is killed by the exec, and
the exec'ing thread takes the number of the leader (`transfer_pid`, the taking of the tgid)
when the leader is a zombie. The leader held thirty-two pipes; at its death they are closed
from the last to the first, and the closing of the first one is the last mark before the taking.

With the leader killed a few microseconds after it entered a blocking call, the taking came
101 / 161 / 217 / 367 / 834 us after the closing of that pipe was seen (least / 5 / 25 / 50 / 75
/ 95 per cent; 12290 attempts, the shell user, probes on the road of the leader adding about
50 us). With the same leader killed after a wait of fifty milliseconds in the same call, the
taking came 946 / 1020 / 1225 / 1345 / 1753 / 2862 / 4545 us after it (2597 attempts): never
under 946 us.

What differs is the time the leader spent asleep before it was killed. A thread that was just
running is quick to die; why one that slept is slow was not measured (its pages may have left
the table of its cpu).
