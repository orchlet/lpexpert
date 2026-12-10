# The list of tasks holds the leader of each thread group, and a process just forked is its tail

Where a process made with `fork()` stands in the list that hangs in `init_task`, and what is
read in its task behind that place. Measured as root with a kprobe that reads memory in three
boots, then as the app in four.

## The list

- `init_task.tasks` is at +1592 of `init_task` (the types listing). The kernel keeps there the
  address of the image at boot: `&init_task.tasks` was ffffffd05f80d538, where the symbol
  table has ffffffc08240d538.
- One task by thread group is in the list, its leader: `copy_process()` puts a task there in
  the branch of the leader only (kernel/fork.c:2603-2604), at the tail.
- A thread made with `pthread_create()` just before a read of the tail was never the tail: six
  tries in one boot found a task named `re-initialized>` four times and one named
  `droid.bluetooth` twice.
- A process made with `fork()` just before the read was the tail each time: six tries in that
  boot, and the first try in four boots as the app and in one as root. Its name is that of the
  program that made it: a process made keeps `comm`.

## In the bytes from the place of the task in the list

- 0: `tasks.next`, the address of the head (`&init_task.tasks`) while the task is the last;
  its low 21 bits, d538, are those of the link-time address at every boot.
- 8: `tasks.prev`, the task before it.
- 704: `real_cred` (+2296 of the task); 712: `cred` (+2304); 720: the key last asked for; 728:
  `comm`, 16 bytes (+2320).

A cred read there was the task's own: the file that prints the bitmap a pointer names (see "An
entry of a sysctl table of the image prints the bitmap its data pointer names") gave
ffffff80324d3900 at 712, and a kprobe read ffffff80324d3900 at +2304 of the tail in the same
boot. The process made has a cred of its own and not that of the thread that made it: a copy
with the ids and the capabilities of that thread (`copy_creds()` makes one for a process that
is not a thread), read at +8 to +40 of the cred: uid 0 and fsuid 1234, as made.
