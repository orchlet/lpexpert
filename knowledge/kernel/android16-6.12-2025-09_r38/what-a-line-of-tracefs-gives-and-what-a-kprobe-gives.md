# A line of tracefs prints a pointer hashed; a kprobe gives a register as it is and memory in hex

What a trace gives, read as root on this kernel: a line of tracefs prints a pointer hashed,
as the kernel prints `%p`, a kprobe on an instruction gives a register as it is, and a kprobe
with an argument read from memory prints it in hex, at the offsets of the running kernel. A
filter compares a field as it is, so a filter on an address still selects the right events.

- **A line of tracefs does not give an address.** A line of `kmem_cache_alloc` read from the
  `trace` of an instance: `call_site=do_timer_create+0xac/0x5f0 ptr=0000000037dbf99c
  bytes_req=256 bytes_alloc=256 gfp_flags=GFP_KERNEL|__GFP_ZERO node=-1 accounted=true`: the
  pointer is printed hashed, as the kernel prints `%p` unless its command line says
  otherwise. A filter compares the field as it is, so a filter on an address still selects
  the right events. A `pfn` is printed as it is (`pfn=0x...`). For an address, a record of
  perf is what carries the bytes as they are.
- **A kprobe on an instruction gives a register as it is.** Root writes the event to
  `/sys/kernel/tracing/kprobe_events` (`p:lpxk/s do_timer_create+0xac ptr=%x0`: the
  instruction by which the function comes back from its call of the allocator), and enables
  it under `instances/<name>/events/<group>/<name>/enable`. In the `trace` of the instance it
  printed `ptr=0xffffff80a31a4100`, while the line of the tracepoint beside it printed the
  same object hashed (`ptr=00000000c3ad9459`). A filter may name the fields a kprobe prints.
- **Kprobes with arguments read from memory print them in hex**, and the offsets of the
  types listing are those of the running kernel: a probe `p:<group>/<name> <function>
  arg=%x0 field=+<offset>(%x0):x64` printed the pointer in the first argument and the
  eight bytes at that offset of what it points to, as the kernel saw them at that
  instruction.
