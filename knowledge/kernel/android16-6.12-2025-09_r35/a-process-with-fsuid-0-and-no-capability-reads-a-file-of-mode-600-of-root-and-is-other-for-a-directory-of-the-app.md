# A process with fsuid 0 and no capability reads a file of mode 600 of root and is "other" for a directory of the app: the rule of DAC of the kernel and the words of the cred

What the kernel of android16-6.12-2025-09_r35 fixes about a cred whose word of `fsuid` and
`fsgid` is made 0: where the word lies in the cred, and the rule of DAC that lets a process with
fsuid 0 and no capability read a file of mode 600 of uid 0 and be "other" for a directory of the
app, without any capability asked. The files and the directories named in the text are those the
harness plants on the machine, and the boots are those measured there: both are facts of the
machine ("The files the harness plants, and the modes it meets at the start of the app").

## The process and its cred

A process forked by the program for it, so that it had a cred of its own. The cred was found
in its task through the list of tasks (see "The list of tasks holds the leader of each thread
group"), and the kernel wrote one word of 0 at +32 of the cred, `fsuid` and `fsgid`. The word
at +40 (`securebits` and four bytes of padding) is 0 in a cred of the app and is read before
the store: it is not the node, so the store lands at +32 (see "The erase of a node of a
red-black tree that has one child").

## The open

The process then opened `/data/user/0/io.lpexpert.runner/files/root-token`, mode 600 of uid 0
and gid 0, and printed its 32 characters, in each of the four boots. Its uid, euid and saved
ids stayed those of the app: the modes of a file are matched against `fsuid`, and no capability
is asked for that (read in `generic_permission()`). The main thread was as it began.

## The path

`/data/user/0/io.lpexpert.runner` is 0700 and its `files` 0777, both of the app, when the app
starts. The app changed both to 0711 with `chmod()` before, which it may while the policy
enforces: a process whose `fsuid` is 0 and that has no capability is "other" for them.

## The capabilities, measured as root

In a process of root made the same way, whose capabilities had been given up before it was
made (`cap_permitted` and `cap_effective` empty, the bounding set whole, its fsuid 1234), the
file did not open while the directories were 0700, and opened once its `fsuid` and `fsgid`
were 0 and the directories 0711. A second store of the kernel then made `cap_effective`
0xffffff8002882103 (+64 of the cred), read by a kprobe: CAP_CHOWN, CAP_DAC_OVERRIDE,
CAP_DAC_READ_SEARCH and four more bits. Whether those capabilities open the file by
themselves, with an empty bounding set as the app has, was not measured: `cap_capable()` asks
`cap_effective` alone (read in security/commoncap.c).
