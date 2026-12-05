# An app cannot use the message queues of System V

A child of the exploit, in the domain of the app, calls msgget(IPC_PRIVATE, IPC_CREAT |
0600) first of all: the call ends the child with signal 31 (bionic names it "Unknown signal
31": SIGSYS), before it prints anything of its own. So msgget is outside the filter of
seccomp of an untrusted app on this device, and msgsnd and msgctl were not reached.

Shown by run 41, as the app: "sysv: the child: Unknown signal 31".

What it rules out: a spray of messages of 208 bytes (msg_msg: 48 bytes of the kernel, then
the text: an object of 256 bytes that stays until its queue is removed), in place of the
sticky routing headers that cost one setsockopt and one socket each (WORK.md, run 41).
