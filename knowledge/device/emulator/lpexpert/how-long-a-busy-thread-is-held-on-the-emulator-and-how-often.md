# How long a busy thread is held on the emulator, and how often

What the host does to a thread that spins on a guest cpu of the emulator: how often it takes
it off its core and for how long, by the number of cpus busy, and what a thread that spins or
that makes calls sees of it. The tables were measured with `bench/holds.py`: a loop that reads
the virtual counter every 64 turns, pinned to its cpu, for 3 seconds, by the median over the
threads, on the emulator as it is and in brackets on the one as it was. A hold is a gap between
two reads of the counter longer than the loop takes; in the tables a bare count is a number of
holds a second. Measured on the kernel of android16-6.12-2025-09_r40 in the image
`aosp_cf_arm64_only_phone-userdebug-15581820`, and on the kernels of android17-6.18-2026-09_r13
and android17-6.18-2026-09_r2 in the image `aosp_cf_arm64_only_phone-userdebug-17087704`; what
a thread that spins or makes calls sees was measured on the kernel of android16-6.12-2025-09_r38.
On the emulator as it was, every read of the virtual counter had taken the lock of the emulator,
and a thread that found that lock taken was put to sleep at once; since then it was made
faster ("What a call costs alone in a loop on one cpu on the emulator").

## On the kernel of android16-6.12-2025-09_r40

|cpus busy|a turn|held 5 to 50 us|held 50 us to 5 ms|holds of 300 to 1000 us|the longest hold|
|---|---|---|---|---|---|
|1|6.3 ns (7.8)|3.1 %, 1,556 (10 %, 6,089)|20.2 % (17.4 %)|126 (91)|4 ms (7 ms)|
|2|7.3 ns (12.8)|2.7 %, 1,781 (17 %, 9,176)|25.2 % (20.8 %)|177 (168)|3 ms (81 ms)|
|4|8.4 ns (45.1)|2.4 %, 1,866 (18 %, 10,048)|31.3 % (51.7 %)|195 (282)|5 ms (10 ms)|
|7|6.5 ns (73.7)|1.2 %, 1,004 (37 %, 20,104)|10.2 % (37.9 %)|105 (215)|5 ms (24 ms)|

## On the kernel of android17-6.18-2026-09_r13

|cpus busy|a turn|held 5 to 50 us|held 50 us to 5 ms|holds of 300 to 1000 us|the longest hold|
|---|---|---|---|---|---|
|1|4.7 ns (6.0)|1.4 %, 1,158 (5 %, 2,925)|6.4 % (10.8 %)|55 (93)|1 ms (1 ms)|
|2|4.9 ns (8.3)|1.4 %, 1,208 (7 %, 4,028)|6.7 % (13.8 %)|58 (134)|1 ms (1 ms)|
|4|5.3 ns (17.8)|1.2 %, 1,050 (12 %, 8,014)|5.4 % (16.4 %)|44 (188)|1 ms (2 ms)|
|7|5.9 ns (54.4)|1.2 %, 1,026 (50 %, 28,533)|7.0 % (24.3 %)|69 (223)|4 ms (3 ms)|

## On the kernel of android17-6.18-2026-09_r2

The same measure, three times. First the table of the emulator as it is and as it was:

|cpus busy|a turn|held 5 to 50 us|held 50 us to 5 ms|holds of 300 to 1000 us|the longest hold|
|---|---|---|---|---|---|
|1|5.6 ns (8.3)|1.3 %, 1,040 (6 %, 3,483)|6.8 % (17.0 %)|61 (161)|105 ms (116 ms)|
|2|5.8 ns (9.9)|1.1 %, 959 (7 %, 3,946)|6.2 % (14.7 %)|48 (140)|114 ms (117 ms)|
|4|6.1 ns (19.1)|1.1 %, 963 (12 %, 8,522)|4.8 % (17.3 %)|29 (193)|1 ms (1 ms)|
|7|6.9 ns (55.4)|1.1 %, 1,007 (48 %, 27,269)|6.9 % (25.4 %)|77 (232)|2 ms (3 ms)|

Measured again the same way, a loop with a read of the counter every 64 turns and the gaps
between two reads counted (`bench/holds.py`, 3 s, the median over the threads), on the emulator
as it is:

|cpus busy|a turn|held 5 to 50 us|held 50 us to 5 ms|holds of 300 to 1000 us|the longest hold|
|---|---|---|---|---|---|
|1|5.6 ns|1.3 % of the time, 1,000|6.8 %|60|105 ms|
|7|6.9 ns|1.1 %, 1,000|6.9 %|80|2 ms|

As it was: 8.3 ns a turn alone and 55 beside six others; held 5 to 50 us for 6 % of the time
alone and 48 % beside six others (3,500 and 27,300 gaps a second); the longest hold 116 ms
and 3 ms. So a busy thread is on its cpu 90 to 98 % of the time by the count of the guest, and
what is left of the holds is the guest's own, the timer tick and what Android does in the
background. The first of the consequences below stands in its principle and far less in its
numbers; the others were measured as it was.

### With the gaps counted by length

Seven threads that read the counter no longer wait for one lock. Measured with
`bench/holds.py` on the emulator, 3 s, the median over the threads:

|cpus busy|a turn|gaps over 50 us|over 300 us|over 1 ms|the longest|
|---|---|---|---|---|---|
|1|5.6 ns|470|60|2|105 ms|
|7|6.9 ns|420|80|1|2 ms|

As it was: 8.3 ns a turn alone and 55 beside six others, with 2,000 and 10,700 gaps over 50 us
a second. The loop is no longer slower on seven cpus than on one; the counter still goes on
while a vCPU thread is stopped, and the time of a loop is still set by the stops. A second on
one vCPU is still counted in hundreds of stops, the most of them under 50 us.

## What is left of the holds

The text of each of the three kernels says the same. What is left comes from the guest: its
timer tick, 250 a second on each cpu, and what Android does in the background. As it was, the
emulator held a thread beside six others, in waits for the lock it took for every read of the
clock, for half of the time on the Android 17 image and three quarters on the Android 16 one.
A thread that must be delayed between two instructions by something outside the guest, where
interrupts are off and a spinlock is held, is delayed by these holds alone.

## On the kernel of android17-6.18-2026-09_r2: the holds by their length, as it was

As it was, as the app, a loop read the virtual counter `cntvct_el0` for 10 s, one thread
pinned to each of cpus 4..7 and nothing else on those cpus. Per thread:

|hold|per second|mean|share of the 10 s|
|---|---|---|---|
|20-100 us|5.4k-6.9k|39 us|21-27 %|
|0.1-1 ms|0.85k-1.14k|250 us|20-28 %|
|1-10 ms|45-70|2.3 ms|11-24 %|
|10 ms and more|1.5-6|19-29 ms|4-12 %, longest 108-132 ms|

A turn of the loop itself is 2.5-3.8 us, so holds under 2 us cannot be counted this way; holds
of 5-20 us were 7.2k-8.5k per second and 7-9 % of the time. The guest timer tick is 250 per
second. The same holds hit syscalls: 2.7 % of 489k `timer_delete` calls per thread took over
150 us, 0.17 % over 1 ms.

## On the kernel of android17-6.18-2026-09_r2: as the app, right after its start

The same loop of 2,000,000 turns on 1, 2, 4 and 7 cpus at once. The virtual counter was read
every 64 turns; a gap is a jump of the counter from one block to the next.

|cpus busy|the loop|gaps over 50 us|over 100 us|over 1 ms|over 5 ms|the longest|
|---|---|---|---|---|---|---|
|1|143 ms|119|71|8|6|41.8 ms|
|2|276 ms|317|170|19|17|24.9 ms|
|4|242 ms|130|71|12|11|53.5 ms|
|7|81 ms|184|89|8|1|11.5 ms|

What it showed:

- The loop on 7 busy cpus took less time than on 1: the eight vCPUs are not one thread of the
  host that takes them in turn.
- The counter goes on while a vCPU thread is stopped (the gaps are seen at all). So the
  scheduler of the guest books the time of a stop to the thread that was running, and the cpu
  time of a thread (CLOCK_THREAD_CPUTIME_ID) is not the time it ran.
- A second on one vCPU: 540 to 2300 gaps over 50 us, 300 to 1100 over 100 us, 50 to 100 over
  1 ms, 12 to 62 over 5 ms. The time of a loop is set by the stops, and it differs by two
  between the lines above.
- In a loop of deletes made by seven such threads at the same time, a delete took 73 us of cpu
  for 101 of wall. Per thread 10 % of the deletes took more than 150 us of wall (21207 of
  216064) and 1 % more than 1 ms (2136); the slow ones add up to 12.6 s of the 174 s.
- A `usleep` of 6 ms that every such thread made after its loop took 26 to 29 ms.

So nothing in the guest can stop a thread between the two reads of the delete inside
`posix_timer_delete`, where the lock of the timer is held and interrupts are off ("Inside
posix_timer_delete the caller stands between the two reads of the delete with the lock of the
timer held and interrupts off"); a stop at that point comes from the host alone.

## On the kernel of android17-6.18-2026-09_r2: the consequences

- A guest thread that must be delayed at a chosen point by the emulator cannot rely on guest
  means (interrupts off and a spinlock keep everything guest-made out); only these holds do
  it, and they start at random points: the chance per syscall is the length of the critical
  stretch divided by the few microseconds of the call.
- Whether other vCPU threads run during a hold of one thread was not measured. A race that
  needs another cpu to progress while this one is held did not come off in two million
  attempts with a critical stretch of about half a microsecond, which suggests the holds often
  stop several vCPUs at once, or are short relative to what the other cpu has to do.

## On the kernel of android16-6.12-2025-09_r38: what a thread that spins or makes calls sees

Measured on single cpus, by threads pinned to them:

- **A thread that spins alone on its cpu, reading the clock, sees a gap over 8 us about two
  thousand times a second**: 405 to 421 gaps in 200 ms, of which 186 to 225 over 100 us, 12
  to 15 over 500 us; the longest 0.9 to 1.1 ms. The kernel took the cpu from the thread 7
  to 10 times in the 200 ms: most of the gaps are no switch of the guest. The count of
  involuntary switches of the thread is what tells the two apart.
- **With a thread of nice 10 woken on the cpu every 300 us and a signal delivered at 5 ms**:
  26 to 37 gaps in 20 ms, 0 to 3 switches.
- **A gap follows a call.** A thread that made such a `pselect6()` (over 320 descriptors),
  then read its clock in a
  loop and made the call again at the first gap over 8 us, made 98 calls in 4.9 ms as root
  and 9 in 0.8 ms as the app: a gap came within some 20 us of the end of each call. The
  thread was not switched in those 4.9 ms: its count of involuntary switches did not move.
  The words the call left 50 us after its end were as laid, each time they were read ("Where
  two calls keep their things on the stack of a thread, and what writes over them"). The
  cause of the gaps is not known.
- **What a thread alone on its cpu sees**: over 200 ms of a spin in user mode the four words
  were other words at the end, and the kernel had taken the cpu from the thread 7 to 10 times
  in it.
- **A gap of the clock that is no switch.** As the app, a thread made that `pselect6()`, then
  spun in user mode for 2 ms without making it again while gaps of its clock came: its count
  of involuntary switches did not move, and the kernel read the four words 470 us after the
  end of the call as the call had laid them (it followed the left child the words named, and
  nothing else).
