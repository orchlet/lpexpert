# An exec from the second thread kills the leader and takes its number when the leader is a zombie

What the kernel of android17-6.18-2026-09_r2 does at an exec made from the second thread of a
process of two threads: the leader is killed by the exec, the exec'ing thread takes the number of
the leader (`transfer_pid`, the taking of the tgid) when the leader is a zombie, and the
descriptors of the leader are closed from the last to the first at its death. The thirty-two pipes
are the setup of a measurement whose times are facts of the machine ("What an exec and a kill cost
on the emulator").

A process of two threads execs in the second: the first (the leader) is killed by the exec, and
the exec'ing thread takes the number of the leader (`transfer_pid`, the taking of the tgid)
when the leader is a zombie. The leader held thirty-two pipes; at its death they are closed
from the last to the first, and the closing of the first one is the last mark before the taking.
