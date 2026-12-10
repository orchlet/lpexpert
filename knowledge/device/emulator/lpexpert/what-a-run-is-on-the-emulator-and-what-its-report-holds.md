# What a run is on the emulator, and what its report holds

What a run of the harness on the emulator is, as the app and as the shell user: where the
program starts, what is kept of what it prints, when the run ends, what the report holds of the
kernel's log, and what costs the program its output. That the shell user is uid 2000 in
`u:r:shell:s0` and becomes root with `/system/xbin/su` on this image is the image's ("The shell
user and root on this image: their domains, what they read and write, and how the one becomes
the other", "The shell user and root on this image"). The kernels are those of
android16-6.12-2025-09_r38 and android16-6.12-2025-09_r40 in the image
`aosp_cf_arm64_only_phone-userdebug-15581820`, and those of android17-6.18-2026-09_r13 and
android17-6.18-2026-09_r2 in the image `aosp_cf_arm64_only_phone-userdebug-17087704`, each
named where the text says so.

## A run as an app, and one as the shell user

- **A run as an app** (on the kernels of android16-6.12-2025-09_r40 and
  android17-6.18-2026-09_r13): an app with no permission but the Internet starts the program
  under test; its working directory is `/`; what it prints is kept, the first 64 KiB; the run
  ends when the program exits, and what it left running is killed then, or when the device
  stops it.
- **A run as the shell user** (the same two kernels): the working directory is
  `/data/local/tmp/lpx`, where the program itself is. Such a run is for looking only.
- On the kernel of android17-6.18-2026-09_r13: one still going at 180 seconds is killed, with
  the exit status 137. On the kernel of android16-6.12-2025-09_r38: the program is stopped at
  180 s; one whose last line comes at 177.6 s is killed at 180 s while it ends (exit status
  137); one whose last line came at 145 to 152 s ended with 0.
- On the kernel of android17-6.18-2026-09_r2: the stderr of a grandchild is not in the
  report: a failure of a process two levels down is to be sent back through a pipe.
- On the kernel of android17-6.18-2026-09_r2: a secret is to be printed exactly as it was
  read. Printed in hexadecimal (64 characters for 32 bytes) it is not known as the secret by
  the app of the harness, which marks it "not proven"; printed as the file holds it, it is.

## What the report holds of the kernel's log

On the kernels of android16-6.12-2025-09_r40 and android17-6.18-2026-09_r13:

- **The kernel's log is in the report.** An oops prints the registers, with addresses. An
  address read from the report is the emulator's and not a program's own: a run that uses one
  shows what a program does once it has an address, and nothing more. What counts is what an
  app got for itself: a leak it made, a pointer the kernel wrote for it, a table it can
  address without knowing the slide.

On the kernel of android17-6.18-2026-09_r13:

- **What a report of a run quotes of the kernel log is its tail.** A `WARN_ON_ONCE` raised
  minutes before the end of a run is above the quoted tail and is never seen. To have a
  warning in the quoted part, the act that raises it must be near the end of the run and
  the first of the boot, since the warning prints once per boot. Where a warning matters,
  have the code that raises it run last.
- **A panic costs the output.** When the kernel panics during a run, the report has no line
  of the program: its stdout comes back empty and the run is said not to have ended, whatever
  was printed before. What a program prints is delivered only if the device survives until
  the run is collected, so a wrong address in one write loses everything, the secrets
  printed before it included.

## What a write to the policy costs the run

On the kernel of android17-6.18-2026-09_r2:

- A run that unloads the policy loses the output of the program: with `enforcing` and
  `initialized` cleared together the framework and the output of the program are lost 10 to
  40 s after the write. The app's output stopped 10 to 40 s after the write (28 s after it in
  one case, between 10 and 40 s in another), and no exit status was reported either time: the
  program had not ended.

  What it gives: a run that unloads the policy this way ends there; nothing the program prints
  after the write is reported. To keep the run alive the write has to leave `initialized`
  alone: permissive, not unloaded.
- After the enforcing byte is cleared, the app's process keeps working (fork, execve, timers)
  for at least 90 s afterwards, and a program of the app prints every periodic line to the
  end of its run and ends with its exit status.
