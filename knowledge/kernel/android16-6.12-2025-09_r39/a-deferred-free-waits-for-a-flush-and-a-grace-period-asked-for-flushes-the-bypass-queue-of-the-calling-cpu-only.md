# A deferred free waits for a flush, and a grace period asked for flushes the bypass queue of the calling cpu only

What the kernel of android16-6.12-2025-09_r39 does with a free deferred by `call_rcu()` or
`kfree_rcu()`: the callback is lazy (`CONFIG_RCU_LAZY`) and waits in the bypass queue of its cpu
for a flush, a grace period asked for flushes the bypass queue of the calling cpu alone, and a
grace period begun before a callback is queued does not release it. The durations in the text are
facts of the machine ("How long a grace period asked for with membarrier(MEMBARRIER_CMD_GLOBAL)
takes on the emulator").

Measured as root, and read in the tree. What a measurement showed is marked so; the
rest is read in the source and is to be checked against a measurement.

## A deferred free waits for a flush

- `call_rcu()` and `kfree_rcu()` are lazy here (`CONFIG_RCU_LAZY`, on by default): the callback
  goes to the bypass queue of its cpu and stays there for ten seconds (`LAZY_FLUSH_JIFFIES`)
  unless something flushes it (read in `kernel/rcu/tree.c` and `tree_nocb.h`).
- **A grace period asked for flushes the bypass queue of the calling cpu only.** Read in the
  tree: `call_rcu()` queues a lazy callback in the bypass queue of the cpu it is called on.
  `membarrier(MEMBARRIER_CMD_GLOBAL, 0, 0)`, which a process of the shell user may call, is
  `synchronize_rcu()`, then `synchronize_rcu_normal()`, then `wait_rcu_gp(call_rcu_hurry)`: it
  queues one callback that is not lazy on the calling cpu, and `rcu_nocb_try_bypass()` flushes
  that cpu's bypass queue before it. It returns when that grace period has ended and its own
  callback has run. The bypass queues of the other cpus are not touched: a lazy callback there
  waits for a grace period asked for on its own cpu, for a callback that is not lazy queued on
  it by any task, for ten seconds, or for more than twice `qhimark` callbacks. Measured as
  root: called from another cpu than the one where the lazy callbacks were queued, it released
  none of them (a deleted timer was still in its slab 350 ms after the call); called from the
  cpu they were queued on, it released them every time.

- A callback is queued on the cpu its caller runs on, and a child inherits the affinity of the
  thread that made it. A thread pinned to one cpu, and all it forked meanwhile, have their
  callbacks flushed by a grace period asked for on that cpu.
- The callbacks of a cpu run in the order in which they were queued (the bypass queue is
  appended to the main list in order), in the kthread `rcuop/<cpu>`. That kthread is bound to
  no cpu, and calls `cond_resched()` after every callback, so it may be moved from one cpu to
  another in the middle of a batch.
- A grace period begun before a callback is queued does not release it: the task that queues
  it must have run first. A dying task queues the callback that frees its POSIX timers in
  `exit_itimers()`, before `exit_mm()` waits for the lock of its old mm (read in
  `kernel/exit.c`, and measured: a task killed in an exec is a zombie only when the lock of
  its old mm is let go).
