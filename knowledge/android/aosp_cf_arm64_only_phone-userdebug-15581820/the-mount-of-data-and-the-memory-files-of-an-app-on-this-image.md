# The mount of /data and the memory files of an app on this image

How the image mounts `/data`, what the app makes of the files under its directory there, and
of what type a memory file of an app is and what the app may not change on it. Read by the
app's process, on the kernel of android16-6.12-2025-09_r32. What the app may call is in "What
an app may call on this image while the policy enforces, and what is refused to it"; what the
shell user may do under `/data/local/tmp` is in "The shell user and root on this image: their
domains, what they read and write, and how the one becomes the other".

## The mount of /data

The mount of `/data`, as `/proc/self/mounts` has it: `/dev/block/dm-105 /data ext4
rw,seclabel,nosuid,nodev,noatime,errors=panic`. It is `nosuid`: the set-user-id bit has no
effect on a file under `/data`.

## The files of the app under /data

The app makes, reads, writes and maps files under `/data/user/0/<package>/files`; that it may
`splice` from such a file into a pipe is in "What an app may call on this image while the
policy enforces, and what is refused to it".

## A memory file of the app

A memory file of the app (`memfd_create`) is of the type `appdomain_tmpfs` with the
categories of the app (`u:object_r:appdomain_tmpfs:s0:c116,c256,c512,c768`), and while the
policy enforces the app may not change its mode: `fchmod` is refused (`{ setattr }`).

## /data/local/tmp

`/data/local/tmp` is of the type `system_data_file`.
