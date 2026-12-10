# What runs around an app, as the kernel's log shows it

What the kernel's log shows of the image's own activity around a process of the app: what a warning
of the kernel starts, and what differs from one boot to the next. It was read in the kernel's log of
this image, on the kernel of android17-6.18-2026-09_r13 and on that of android17-6.18-2026-09_r2.

## What a warning starts

- **A warning has a tail.** After the first `WARN_ON_ONCE` of a boot init starts `dmesgd`, and
  `idmap2d` some time later. How long each runs is of the machine.

- What follows a warning, the services that init then starts, is to be waited out.

## What differs from one boot to the next

- The image is not quiet on every boot: on one, `artd` ran in the background and `vendor.ril-daemon`
  was restarted while the app ran.

- The cpuset of the app differs from one boot to the next, and so does what the shell user may do:
  see "What an app is on this image" and "The shell user and root on this image".
