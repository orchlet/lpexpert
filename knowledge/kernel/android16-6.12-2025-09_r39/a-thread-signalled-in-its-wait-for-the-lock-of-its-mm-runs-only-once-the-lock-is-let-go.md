# A thread signalled in its wait for the lock of its mm runs only once the lock is let go

What the kernel of android16-6.12-2025-09_r39 does with a thread that is signalled while it
waits for the lock of its mm, in an exec or elsewhere: it goes on with the exec, or runs, only
once the lock is let go. The two times in the text are facts of the machine ("How long one
mprotect over many one-page mappings holds the lock of the mm on the emulator").

- **A thread of the app that is signalled while it waits for a lock may run
  long after**: killed in such a wait, it ran only once the lock was let go. A
  thread that waits in exec for the lock of its mm went on with its exec once
  the lock was let go, after 135 to 809 ms; one signalled in its wait, at
  1216 ms into a lock held to 2617 ms, ran only after the lock was let go.
