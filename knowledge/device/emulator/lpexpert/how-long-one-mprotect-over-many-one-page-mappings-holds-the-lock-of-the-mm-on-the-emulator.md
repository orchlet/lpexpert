# How long one mprotect over many one-page mappings holds the lock of the mm on the emulator

What one `mprotect()` over many one-page mappings holds the lock of the mm for, on the
emulator, in a quiet minute and in the first; and what a thread parked on that lock costs: how
long the park of a thread in an exec lasts against a signal, how it shows from userland, how
long a thread killed in the wait of an exec takes to die, the first of a boot with its warning
and the next ones, and what the wait of its reaper answers. That a thread that execs parks in
`exec_mmap()` for as long as another task holds the old mm's write lock, what a range of VMAs
must look like for one `mprotect` to walk them all, and what a thread killed in that wait
leaves behind are the kernel's ("How a thread that execs parks in `exec_mmap`, and how the park
shows in `/proc`" and "What a range of VMAs must look like for one `mprotect` to walk them all:
no gaps, no merging", under android17-6.18-2026-09_r13; "An exec that goes through cleans the
timers of its thread; a killed one leaves them" and "The warning that the deletion of the timer
of a thread killed in an exec prints is printed once a boot, by the dying task, and its taint
tells the first of a boot", under android16-6.12-2025-09_r39). Measured on the kernels of
android16-6.12-2025-09_r38 and android16-6.12-2025-09_r39 in the image
`aosp_cf_arm64_only_phone-userdebug-15581820`, and on the kernel of android17-6.18-2026-09_r13
in the image `aosp_cf_arm64_only_phone-userdebug-17087704`, as the app and as root in the
background groups where the text says so. What `bench/costs.py` costs one `mprotect()` over
8192 VMAs that hold no page is in "What a call costs alone in a loop on one cpu on the emulator".

## On the kernel of android17-6.18-2026-09_r13: the park of a thread in `exec_mmap`

A thread that execs parks in `exec_mmap()`'s `mmap_read_lock_killable()` for as long as another
task holds the old mm's write lock, and a helper can hold that lock with one `mprotect()` over
a range of many VMAs.

- A pass over an every-other-page layout fails on its first gap, and a failed pass holds
  nothing: such cycles gave windows of 0 to 3 ms.
- **The cost.** One mprotect pass over 16384 such VMAs takes about 20 to 150 ms (about 100 ms
  typical); three back-to-back passes held the write lock 197 to 424 ms over about twenty
  cycles.
- **How long a pass lasts.** As the app, `mprotect()` over 16384 alternating VMAs (`/dev/zero`
  mapped privately and anonymous, one page each, no page resident): 14.8 ms the first time,
  39 to 123 ms in the next twelve. The first pass is the short one and it comes when every
  other first call of the program is slow too.
- As the app, the first `mprotect()` over the mappings is the short one as well: 13 to 20 ms
  in some processes, 15 in most. A warning that is to be raised on purpose before the work
  that matters is not raised by a pass of the lock that ends before what it was to catch.
- `mprotect()` over the 4096 mappings of a fresh process held the mmap lock for 75 to 610 ms.
- **The park lasts one call, not the span of several.** Measured as the app: a signal that
  came 7 ms after the writer's first call of 17 ms had ended left the thread running the
  exec'd binary; one that came 1.0 to 2.6 ms after the exchange of the tids, with the writer's
  call still running, ended the thread in the wait every time.
- **The park is visible from userland.** With the exec'ing thread left alive, the tid oracle
  (the thread's old tid answering ESRCH to `tgkill`) was answered 98 and 149 ms after the
  exec began, and the exec'ed image wrote its marker: the thread had waited the write lock
  out and then run the exec to its end.

## On the kernel of android16-6.12-2025-09_r38: the first minute

**One `mprotect()` over single-page mappings that hold no page, by a thread of the app, holds
the lock of its mm** for 34 ms over 4096 of them, 166 to 578 ms over 16384 (the longest of
seven calls), and 2.1 s once, in the first minute after the app starts.

## On the kernel of android16-6.12-2025-09_r39: what one `mprotect()` holds

- The lock that stops the thread in its exec has to be let go before the reaper is free to
  wait. One `mprotect()` over 4096 one-page mappings of a range of 16384 held it for 15 to
  29 ms (as root in the background groups and as an app), where the whole range held it for
  70 to 311 ms; the thread comes to the wait in a tenth of the time of the whole pass.
- With 24576 mappings of a page of `/dev/zero`: `mprotect()` held the lock of the mm for 0.1
  to 2.6 s, 3.9 s once: in a busy minute it can outlast any wait an app plans on it. The
  making of the mappings took 2.9 s on one boot and 4.4 s on another.
- As root, one `mprotect()` over the 16384 mappings: 136 ms to 2.8 s.

## On the kernel of android16-6.12-2025-09_r39: a thread signalled or killed on that lock

- **A thread of the app that is signalled while it waits for a lock may run long after**:
  killed in such a wait, it ran only once the lock was let go. A thread that waits in exec
  for the lock of its mm went on with its exec once the lock was let go, after 135 to 809 ms;
  one signalled in its wait, at 1216 ms into a lock held to 2617 ms, ran only after the lock
  was let go.
- The wait for a thread killed while another thread held the lock of its mm took 2 ms to
  2.4 s: its exit waits in `exit_mm()` for the other thread's `mprotect()` to end.
- A thread sent `SIGKILL` after the lock its exec waited for was let go runs the exec to its
  end: the new program is killed on its return to user mode, before it runs, and the wait
  answers `signal 9`, not the new program's exit.

## On the kernel of android16-6.12-2025-09_r39: a thread killed in the wait of an exec

- **The dying task prints the warning itself.** Measured as an app and as root in the
  background groups: the first thread with a timer that was killed in the wait of an exec on
  a boot died 86, 91, 105, 156, 164, 258, 377 and 385 ms after its kill, and its lines took 36
  to 80 ms in the kernel's own timestamps. The next ones died 1.2 to 19 ms after their kill.
- Measured as root in the background groups: the first task of a boot killed in the wait of
  an exec for the lock of its mm took 108 to 218 ms to die, and the next ones 2 to 10 ms (in
  a process of the root groups: 153 and 170 ms for the first).
- Measured again with a task that had no timer: killed in the wait of an exec for the lock of
  its mm, it died 2 ms after the kill, as the first one of its boot. One that drew the
  kernel's first warning on its way out died 86 to 430 ms after the kill, and its lines took
  36 to 80 ms in the kernel's own timestamps. The next ones with a timer died in 1.2 to 17 ms.
- The reaper: measured, as root in the background groups and as an app, a thread with a timer
  killed in the wait of an exec, reaped by a process that was in its wait before the kill.
  The wait answered 86, 91, 105, 164 and 377 ms after the kill (the printing of the warning
  is most of that) and nothing else came of it: the kernel's log has the warning and no fault.
