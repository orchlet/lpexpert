# Where the slabs of a cache lie once its objects were made and freed in order on one cpu

Read as root under `/sys/kernel/slab/<cache>` on this kernel: a slab put on the list of a cpu
when its first object is freed goes to the node's list when four are there, and stays on it
while an object of it is alive.

## The lists of a slab, as root reads them

Of 716 objects of 256 bytes of one cache made in order on one cpu and 704 of them freed
in order on it, twelve left alive one in each of twelve of the first slabs: the twelve
slabs are on the node's list afterwards, each with its one object (`/sys/kernel/slab/
<cache>`: `node partial 13`, `in partial 13`, with one more slab of one object). A slab
put on the list of a cpu when its first object is freed goes to the node's list when four
are there, and stays on it while an object of it is alive.
