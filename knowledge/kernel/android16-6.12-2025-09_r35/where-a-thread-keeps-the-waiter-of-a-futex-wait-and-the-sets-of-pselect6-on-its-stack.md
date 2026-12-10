# Where a thread keeps the waiter of a PI futex wait and the descriptor sets of pselect6 on its stack

Two calls of a thread put things at one depth of its kernel stack on this build: the
`rt_mutex_waiter` of a `FUTEX_WAIT_REQUEUE_PI()` and the descriptor sets of a `pselect6()` over
320 descriptors. Measured as root with kprobes: `%sp` at the entry of the calls of a thread, the
address of the waiter handed to `rt_mutex_start_proxy_lock()`, the `struct fd_set_bits` printed
by a probe on `do_select()`, and the words of the stack read back by a probe that reads memory.
As the app, a `pselect6()` that waits laid the waiter in four boots.

## The depth of a call

With S the `sp` of a thread at the entry of a system call, every call of every thread measured
began at the same depth: `gettid`, `futex` and `pselect6` on one thread gave the same S, and
every thread the same low bits (`e20`). `CONFIG_RANDOMIZE_KSTACK_OFFSET` is built in and off:
`/proc/sys/kernel/randomize_kstack_offset` is not there (errno 2).

## pselect6() over 320 descriptors

`core_sys_select()` keeps the `struct fd_set_bits` of six pointers at [S-560, S-512) and the
six sets at [S-512, S-256), 40 bytes each, five words: `in`, `out`, `ex`, the sets asked for,
then `res_in`, `res_out`, `res_ex`, the sets of the answer. A probe on `do_select()` prints the
address of the struct of the six pointers: the sets begin 48 bytes above it. The three sets
asked for are copied in before the call waits; the three of the answer are zero while it waits
and written when it returns. On its return the kernel copies the three sets of the answer over
the three sets asked for, in user memory.

`select` is not a system call on arm64: number 23 is `dup()`.

## The waiter of a FUTEX_WAIT_REQUEUE_PI

A thread blocked in `FUTEX_WAIT_REQUEUE_PI` keeps its `futex_q` at S-656 and the
`rt_mutex_waiter` it hands to the requeue at S-496: 112 bytes, the words 2 to 15 of the sets
asked for. Its fields, by the types listing, word by word: the parent and the colour of its
tree node `in[2]`, its right child `in[3]`, its left child `in[4]`; its priority `out[0]` and
its deadline `out[1]`; the node of its second tree `out[2]`, `out[3]`, `out[4]`, its priority
`ex[0]` and its deadline `ex[1]`; the task `ex[2]`; the lock `ex[3]`; the wake state `ex[4]`;
the pointer to the context of a ww mutex `res_in[0]`, zero while the call waits.

As the requeue left it, in six boots: its own address, 0, 0, the priority of the thread (0x64
for nice -20), 0, its own address + 40, 0, 0, the priority, 0, the task of the thread, the
lock, 3, and 0 for the last word.

`pi_blocked_on` of the thread named that waiter while the thread slept after the requeue, and
still after its call had returned `-ETIMEDOUT`: read by a kprobe in four boots. It was 0 after
the thread had blocked on a PI futex that another thread held and taken it.

## What a pselect6() that waits holds

Every descriptor of a bit set in the sets asked for is to be open and not ready (the read end
of an empty pipe, duplicated), and the count of descriptors is cut to the largest one the
table holds. The wchan of the thread in the call read `poll_schedule_timeout`.

With the thread there and its `pi_blocked_on` still naming the waiter, a `sched_setattr()` on
it from another thread made the probe on `rt_mutex_adjust_pi` fire with that waiter as the
value of the pointer, in four boots. Woken then by a signal, the call answered -1 with errno 4.

In the built kernel the erase of that walk is called from `rt_mutex_adjust_prio_chain+0x190`:
the `lr` in the oops of a walk whose node was made to rebalance (one boot, as root).
