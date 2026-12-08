# A thread's kernel stack keeps its offset from one system call to the next

Read as root: `/proc/sys/kernel/randomize_kstack_offset` does not exist on this image, so
nothing moves the kernel stack of a thread from one call to the next.

Measured with kprobes, as root (the `su` domain), on one thread pinned to a cpu: probes on
`do_el0_svc` (its first argument is the `pt_regs`), on the entry of
`__arm64_sys_clock_nanosleep` and of `__arm64_sys_nanosleep` (`%sp`), on
`posix_cpu_timer_set` (first argument and `%sp`), on `core_sys_select`, `do_select` and
`do_sys_poll` (`%sp`, and for `do_select` its second argument read at +0 and +8), and on
`arch_do_signal_or_restart`, `get_signal` and `exit_to_user_mode_loop` (`%sp`).

All offsets are from S, the stack pointer at the entry of `__arm64_sys_<call>`. S was the same
for every call the thread made (`clock_nanosleep`, `nanosleep`, `pselect6`).

| what | place |
|---|---|
| `pt_regs` of the call | S + 112 |
| entry of `exit_to_user_mode_loop` | S + 64 |
| entry of `arch_do_signal_or_restart` | S |
| entry of `get_signal` | S - 336 |
| entry of `posix_cpu_timer_set`, called from `do_cpu_nanosleep` | S - 784 |
| the `struct k_itimer` of `do_cpu_nanosleep` | S - 720 (to S - 336) |
| its `it.cpu.node`: parent-colour, right, left | S - 496, S - 488, S - 480 |
| its `expires`, its `head` | S - 472, S - 464 |
| entry of `core_sys_select` | S - 144 |
| entry of `do_select` | S - 576 |
| its `fd_set_bits` (first argument of `do_select`) | S - 560 |
| `stack_fds` of `core_sys_select` | S - 512 to S - 256 |
| entry of `do_sys_poll` | S - 160 |

- The `timerqueue_add` of the arm of a `clock_nanosleep` queued the node of its timer at
  S - 496, and the `sp` at the entry of a later `pselect6` of the same thread is S: the same
  address in the trace of both events.
- **The three input sets of `pselect6`** (`n` = 320, 40 bytes a set) are at S - 512 to
  S - 392, the three result sets behind them, to S - 256. The words a thread writes into its
  sets are found there unchanged while it sits in the call: word 0 of the first set at
  S - 512, words 2, 3 and 4 at S - 496, S - 488 and S - 480, and words 0 and 1 of the second
  set at S - 472 and S - 464. They stay the same while the thread sleeps in the call, and also
  after another process is killed and reaped meanwhile.
- **Two calls of a thread give the same places twice**: the `k_itimer` was at S - 720 in two
  calls of `clock_nanosleep`, and `stack_fds` at S - 512 in two calls of `pselect6`.
- **The signal path of the thread starts at S and is deeper than S - 336 at the entry of
  `get_signal`**: a frame between S - 336 and S is rewritten when a signal is delivered to
  the thread. Whether the words at S - 496 are rewritten by it was not read.

## The probes, as they were written

- Written to `/sys/kernel/tracing/kprobe_events` as root, one line each, for example
  `p:<group>/<event> __arm64_sys_clock_nanosleep sp=%sp` and
  `p:<group>/<event> posix_cpu_timer_set timer=%x0 sp=%sp`. A filter of
  `common_pid == <tid>` in `events/<group>/<event>/filter` keeps the lines of one thread.
- **A probe on `__arm64_sys_<name>` does not see the arguments in x0..x5**: x0 is the
  `pt_regs` and the arguments follow at +0, +8, ... A read of memory at the second argument is
  `p=+8(%x0):x64 a=+0(+8(%x0)):x64[32]`, which printed `p=0x... a={0x...,0x...,...}` (32
  words). With `a=+0(%x1):x64[32]` the line showed the number of the call (`p` of an earlier
  probe was not the argument) and zeros.
- The lines of `trace` print what a kprobe read from memory in full, not hashed.
- arm64 has no `select` and no `pause` call: only `pselect6` (72) and `nanosleep` (101).
