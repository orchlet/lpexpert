# An app cannot use the message queues of System V

A process of the app that calls msgget(IPC_PRIVATE, IPC_CREAT | 0600) ends with signal 31 (bionic names
it "Unknown signal 31": SIGSYS) before it prints anything of its own. So msgget is outside the filter of
seccomp of an untrusted app on this device, and msgsnd and msgctl were not reached.

What it rules out: objects of `msg_msg` made by an app. A message of 208 bytes would be an object of
256 bytes (48 bytes of the kernel, then the text) that stays until its queue is removed.
