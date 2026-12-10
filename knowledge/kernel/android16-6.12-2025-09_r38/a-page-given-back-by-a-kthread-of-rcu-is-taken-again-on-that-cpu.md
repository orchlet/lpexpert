# A page of order one given back by a kthread of RCU on a cpu is taken again on that cpu

What was seen of the lists of pages of a cpu on this kernel, read as root: a page given
back on a cpu goes to the list of that cpu and is taken again by a thread on it, and the
list of order one of a cpu that is full moves its oldest pages to the buddy allocator as the
next is given back. The times are those of the emulator; the counts of the free memory of a
snapshot are facts of the machine ("A page of order one given back by a kthread of RCU:
where it is taken again, and how soon", "Where the kernel image lies in the snapshot, the
slide at every boot, and what the snapshot holds").

## The allocator gives a page back to the cpu that freed it

- **A page of order one given back by `rcuop/3` was taken again 0.9 to 4.0 ms later (31 ms
  once) by a thread making 256-byte objects on the cpu the kthread ran on**, with the cpus
  idle; that thread then made its 32 objects in the page in 0.8 to 3 ms. `rcuop/3` ran on
  cpu 1 in four cases and on cpu 0, cpu 5 and cpu 6 in one each: it is bound to no cpu.
  No page of order one was taken from a block of another kind, and the page left a cpu
  list from the list of the unmovable the one time it left one.
- **A kthread of RCU woken while at least five of the eight cpus were idle ran on an idle
  cpu each time (cpu 3, 5, 7 and 2), and the page of order one it gave back was taken again
  by the thread on that cpu 17 to 21 ms later.** In the same batch it gave back eight pages
  more in 0.1 ms, and that thread took them before the first. What a cpu cost in a measure
  of a `gettid` just before does not say where the kthread goes: it ran on the costliest
  cpu of one measure and on an idle cpu of others.
- **The list of order one of a cpu that is full moves its oldest pages to the buddy
  allocator as the next is given back.** 60 pages of order one were given back on one cpu,
  and with the third of a batch of nine came `mm_page_pcpu_drain` for six and more pages
  (499.939072 to 499.939092), a page given back 0.085 ms before among them. The next page
  of order one that cpu asked the allocator for was that page.
