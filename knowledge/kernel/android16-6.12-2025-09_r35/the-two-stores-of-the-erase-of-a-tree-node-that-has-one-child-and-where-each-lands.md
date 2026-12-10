# The erase of a node of a red-black tree that has one child: two stores, and where each lands

What the kernel writes when it takes a node out of the tree of an rt_mutex (`rb_erase_cached()`
in `rt_mutex_dequeue()`), for a node whose three words and two pointers behind it are chosen
beforehand. Measured as root with a kprobe that reads memory: the words were read back before
each time, and the places of the stores after. Five boots as root; the store of zero was met
as the app as well.

## The node

`struct rb_node` (the types listing, and the stores landed as it says): the parent and the
colour at +0, with black as bit 0 set and red as bit 0 clear; `rb_right` at +8; `rb_left` at
+16. The node here had 88 more bytes behind it: the priority and the deadline of the waiter
(+24, +32), a second tree node with a priority and a deadline of its own (+40 to +79), the
task it names (+80), the lock (+88) and the wake state (+96).

## A red node with no right child and a left child X

Two stores, and nothing else:

1. The first word at X becomes the parent and the colour of the node.
2. X is written at parent + 8, unless the word at parent + 16 is the node itself: then at
   parent + 16 (lib/rbtree.c, `__rb_change_child()`).

Shown with these parents, each time with X at + 8 of the parent:

- a word of an array of zeros of the image whose word at + 16 is 0, and the same with a word
  at + 16 that is not 0 (one boot: the word at + 16 was unchanged);
- `init_task` + 1600, the `prev` of its list of tasks, whose word at + 16 is a pointer of the
  kernel: X at + 1608, the priority word of the node of the pushable tasks of the idle task,
  in three boots (the third of four words printed from `tasks`: `8c` before the store, X
  after);
- the parent with its low two bits made 3 (black and one more): the first word at X then ends
  with 03.

The word at X is written before the one at the parent.

## A red node with no child

One store: 0 at parent + 8 (the word at parent + 16 is compared with the node first, as
above). Shown in an array of zeros and at + 24 of a cred, where the word at + 32, `fsuid` and
`fsgid`, became 0 and the word at + 40 did not move.

A black node with no child is not erased so: its erase is rebalanced from the parent, and the
rebalancing reads the children of the parent. Made once, as root, with a parent whose two
children were 0: the kernel faulted on the address 0 in `rb_erase`, called from
`rt_mutex_adjust_prio_chain`, and the kernel panicked.

## After the erase

The node is put into the tree of the lock it names: the word at + 8 of the lock (its root)
and the word at + 16 (its leftmost) become the node, in every boot. With the word of the owner
of the lock (+ 24; the spinlock is the first word) at 0, the walk ends there, after
`wake_up_state()` on the task the node names. `init_task` was so named in each boot measured,
and the words of its list of tasks did not move beyond the store of the parent.
