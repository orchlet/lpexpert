# /proc/self/status prints the ids of the group leader to every thread of the group

Read as the app by a thread that is not the leader of its group (made with
`pthread_create`), just before it opened a file of root of mode 600 with a `fsuid` of 0 (the
open succeeded, so its own `fsuid` was 0). The line it printed was the app's uid four times:

    Uid:    10124    10124    10124    10124

- `/proc/self` is the directory of the thread group, and `status` in it is written from the
  task of that directory, the leader (`task_state()`, `fs/proc/array.c`: the line `Uid:` is
  the `uid`, `euid`, `suid` and `fsuid` of that one task). `fsuid` is a field of the cred of
  each thread.
- So that line is no check of an identifier written into the cred of one thread. By the source
  the file of the thread itself is `/proc/self/task/<tid>/status`; that file was not read on
  the device.
- The check that needs no file is the open of a file of root whose mode lets its owner read
  it: `EACCES` while the `fsuid` is the app's, open when it is 0, with the device permissive
  and no capability
  (a-thread-with-fsuid-0-and-no-capability-reads-a-file-of-root-mode-600-once-the-app-s-directory-is-searchable.md).
