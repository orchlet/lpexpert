# Where two calls keep their things on the stack of a thread, and what writes over them

Measured as root with kprobes: `%sp` at the entry of the calls of a thread (a kprobe on the
entry of `clock_nanosleep` and one on the entry of `pselect6`), and the words below it read
afterwards by a kprobe that reads memory (`p:<group>/<name> __arm64_sys_umask
p=+0(%x0):x64 a=+0(+0(%x0)):x64[32]`: the address in the first word of a buffer, the buffer
as the argument of the call).

## The frames

With S the sp a thread has at the entry of a system call (the top of its kernel stack less the
256 bytes of `pt_regs`):

- **`pselect6()` over 320 descriptors**: `core_sys_select()` keeps its six descriptor sets
  (`stack_fds`, 32 words of 64 bits) at [S-512, S-256): the three asked (in, out, ex), then
  the three of the answer. The call zeroes the six when it is entered, copies the sets asked
  into the first three, and writes a word of the answer only at its end and only when it is
  not zero: a descriptor whose pipe holds a byte makes a 1 in the word of the answer, a
  descriptor over an empty pipe a 0.
- **`clock_nanosleep()` on a clock of a process**: `do_cpu_nanosleep()` keeps its `k_itimer`
  at [S-504, S-248), and its timerqueue node (32 bytes: parent and colour, right, left,
  expiry) at [S-384, S-352).

So the node is the words 16 to 19 of the sets: the answer for the descriptors 64 to 319 that
are ready to read. The offsets were the same in every call of every thread measured.
`CONFIG_RANDOMIZE_KSTACK_OFFSET` is built in and off: its default is off and it has no file
under `/proc/sys/kernel`.

## What writes over the words, and what does not

- Another call of the thread: each begins its frames at S.
- **A switch to another thread.** `__schedule()` runs on the stack of the thread that leaves
  the cpu. After one `sched_yield()` from user mode the four words held pointers and an
  address in a stack.
- **The delivery of a signal** to the thread.
- Not the call itself once it is over: the words were as the call left them 50 us after its
  end, each time they were read there.
- **What a thread alone on its cpu sees**: over 200 ms of a spin in user mode the four words
  were other words at the end, and the kernel had taken the cpu from the thread 7 to 10 times
  in it (what-the-test-bed-costs-and-how-long-a-thread-is-held.md).
- **A gap of the clock that is no switch.** As the app, a thread made the `pselect6()`, then
  spun in user mode for 2 ms without making it again while gaps of its clock came: its count
  of involuntary switches did not move, and the kernel read the four words 470 us after the
  end of the call as the call had laid them (it followed the left child the words named, and
  nothing else).

## How a switch of a thread is seen

`/proc/self/task/<tid>/status` has `voluntary_ctxt_switches:` and
`nonvoluntary_ctxt_switches:`; the second grew by the number of times the thread was taken
off its cpu. The whole file comes with one `pread()` on a descriptor kept open, and may be
read by another thread while the first spins. Read in the code, not measured: a call of
`__schedule()` that picks the same thread again is in neither count.

`rseq` is not built here (`# CONFIG_RSEQ is not set`): a thread in user mode has no word of
the kernel to tell it that it was moved.

## The interrupts of a thread in user mode

Read in the code: the handlers run on the stack of the cpu; the `pt_regs` of the thread is
built at the top of its own stack; a reschedule at the end of the interrupt runs
`__schedule()` on the stack of the thread.
