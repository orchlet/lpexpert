# The files the harness plants, and the modes it meets at the start of the app

What the harness plants on the emulator for a run, and as which user: the program of the test,
loaded as a native library of the app; the two files of 32 bytes it puts under `/data`; and
the modes and owners of the directories they lie in when the app starts, in a boot as the app
and in one as the shell user. What the policy lets the app do with them (exec the library, read
the file under `/data/local/tmp/lpx`, change the modes with `chmod()`) is the image's ("A
process of the app once the policy is permissive: the context of the shell domain, what is
read and opened, and what the log shows", "A process of the app once the policy is permissive,
and once the policy is unloaded", "What an app may read and open on this image while the policy
enforces, and what is refused to it with errno 13", "What the policy lets an app read and call
while it enforces, and what it refuses"); what the rule of DAC makes of a file of mode 600 of
root behind those directories is the kernel's ("A process with fsuid 0 and no capability reads
a file of mode 600 of root and is "other" for a directory of the app: the rule of DAC of the
kernel and the words of the cred", "The mode bits of a file are matched against the fsuid of
the thread, and no capability is asked: generic_permission()"). Read at the start of the app,
on the kernels of android16-6.12-2025-09_r35, android16-6.12-2025-09_r38 and
android16-6.12-2025-09_r39 in the image `aosp_cf_arm64_only_phone-userdebug-15581820`, and on
the kernel of android17-6.18-2026-09_r2 in the image
`aosp_cf_arm64_only_phone-userdebug-17087704`.

## The program of the test

The program of the test is loaded as `lib/arm64/libexploit.so` under the directory of
`io.lpexpert.runner` in `/data/app` (the audit lines name it), and the app of the harness
starts the program under test with it.

## On the kernel of android16-6.12-2025-09_r35

In a boot as the app: `/data/user/0/io.lpexpert.runner` 0700 of the app, `files` under it
0777 of the app, and in `files` a file, `root-token`, of 32 bytes, 0600 of uid 0 and gid 0;
`/data/local/tmp/lpx` 0777 of uid 0 and gid 0, with a file, `escaped-token`, of 32 bytes at
0644 of uid 10116 and gid 0. In a boot as the shell user the same directories, the file under
`files` as above, and under `/data/local/tmp/lpx` two files: one at 0600 and one at 0644, both
of uid 0 and gid 0.

## On the kernel of android16-6.12-2025-09_r38

`/data` is mode 771 of system (1000), `/data/user/0` 751 of root,
`/data/user/0/io.lpexpert.runner` 700 of the app, `files` under it 777 of the app. Under that
`files` lies one file of the harness, `/data/user/0/io.lpexpert.runner/files/root-token`,
mode 600 of uid 0 and gid 0, 32 bytes. `/data/local/tmp/lpx` is 777 of root
and holds the other file of the harness, mode 644: in a run as the app it is owned by the
app's uid and gid 0, in a run as the shell user by uid 0 and gid 0.

## On the kernel of android16-6.12-2025-09_r39

`/data/user/0/io.lpexpert.runner` is mode 700 and owned by the app (10116); `files` under it
is mode 777; `/data/user/0` and `/data/user` are 751 of root, `/data` 771 of system (1000).
The file of the harness under `/data/local/tmp/lpx` is owned by the app's own uid.

## On the kernel of android17-6.18-2026-09_r2

What the app met at its start:

| path | mode | uid | gid |
|---|---|---|---|
| `/data/user/0/io.lpexpert.runner` | 700 | 10124 | 10124 |
| `/data/user/0/io.lpexpert.runner/files` | 777 | the app's | the app's |
| a file of root under that directory | 600 | 0 | 0 |

A file of root in the directory of the app (`/data/user/0/io.lpexpert.runner/files`) is mode
**600**, root:root, 32 bytes; the directory of the app is mode 777, owned by the app.
