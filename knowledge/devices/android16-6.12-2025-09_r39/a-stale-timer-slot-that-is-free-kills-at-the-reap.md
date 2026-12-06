# A stale POSIX timer slot that is still free kills at the reap

Shown by run 3 of 2026-12-05 (a development run as root): the device panicked in `rb_next`
under `posix_cpu_timers_exit` <- `release_task` <- `kernel_wait4`, with x9 = x0 =
`7c3c93c014328f24` and the fault at that + 0x10.

`CONFIG_SLAB_FREELIST_HARDENED` puts the free pointer of an object at
`ALIGN_DOWN(object_size / 2, sizeof(void *))` (`mm/slub.c`, `calculate_sizes`), which for the
256-byte `k_itimer` is offset 128, and stores it as `ptr ^ s->random ^ swab(&ptr)`
(`mm/slub.c`, `setup_object`/`set_freepointer`). Offset 128 is `it.cpu.node.node.rb_right`, 8
bytes after the node at 120 (`lpx/types.h`). So when a timer that was freed while still queued
is unlinked and nothing has taken its slot, `rb_next()` follows the encoded free pointer and
faults: the knowledge's "a page that was freed but not taken is harmless" is false on this
kernel for this object. The same holds for any stale object in a cache of even size whose
node straddles the middle.

What follows for an exploit: the stale slot must be back in the exploit's hands before the
reap, every time; a reap on a miss is a panic (`CONFIG_PANIC_ON_OOPS=y`).

Also from that run: the bug's own warning is `WARN_ON_ONCE` in `posix_cpu_timer_del` (inlined
`timer_lock_sighand`), and in its register dump x20 is the timer and x21 its node (x21 = x20 +
120). Only the first victim of a boot is named; as root the kernel log (`syslog` READ_ALL)
gives the address.

The trigger that worked there, as root, in the first attempt: the helper's `mprotect()` over
4096 mappings, signal 0 to the old tid, `SIGKILL`; the warning came from `exit_itimers` under
`do_exit` <- `get_signal`.
