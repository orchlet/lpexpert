# A thread woken on a guest cpu is late to run, and a signal sent to a sleeper on another cpu costs 250 us

- A thread at the highest priority, asleep in a wait on a futex on a cpu that is idle for two
  thirds of the time, woken by a futex wake from another cpu: asked to make a call 215 to
  285 us after the wake and to skip it when more than 100 us late, it made 6 to 10 of 100
  (1137, 1545, 1248 and 983 of about 15,100 on four such threads). In the rest the thread did
  not run within 300 us of the wake, in nine cases of ten.
- A thread woken by a signal sent from a thread spinning on the cpu it is pinned to
  (`tgkill`) reaches its next call 105 to 180 us after the wake.
- The call that sends a signal to a sleeper on another cpu (`tgkill`) took 250 to 330 us on
  average (the least of the means seen 187 us, the most 6 ms), with the pages of the kernel
  made cold by patches of the text. A signal sent that way is not delivered within 25 to
  45 us of the beginning of the call.
