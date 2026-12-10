# What the kernel does between the taking of a pid and the siglock of a dying leader

Read in the tree of this release: the calls that lie between `transfer_pid()` of
`PIDTYPE_TGID` (the taking of the pid in a non-leader exec) and the siglock that
`__exit_signal()` takes, and what a read of the sighand answers once NULL is stored in it.
How often a race over these two events is won is a fact of the machine and is not held here.

## What the kernel does between the two events

- Read in the tree: from `transfer_pid()` of `PIDTYPE_TGID` (the taking) to the siglock in
  `__exit_signal()` lie two more `transfer_pid()`, two list replacements, `write_unlock_irq()`,
  `cgroup_threadgroup_change_end()` and the start of `release_task()`. A read of the sighand
  after the store of NULL answers NULL, through the loop of the lock as well.
