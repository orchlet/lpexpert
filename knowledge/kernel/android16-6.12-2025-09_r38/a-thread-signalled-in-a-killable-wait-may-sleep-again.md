# A thread that is signalled in a killable wait may sleep again

On this kernel a thread that was signalled in a killable wait was seen to sleep again: the
count of its voluntary changes of context in `/proc/<pid>/status` grew some time after the
signal. The three times given are those of the emulator on which it was seen.

- **A thread that is signalled in a killable wait may sleep again**: the count of its
  voluntary changes of context in `/proc/<pid>/status` grew at once in one case, 330 ms
  after the signal in another and 3.4 s in a third.
