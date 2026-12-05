# A second win was never seen through run 54; run 55 showed the cause and got ROOT

The exploit has two stages. The first win clears the enforcing byte of SELinux (stage 0).
The second win is to zero fsuid and fsgid of the cred of the token reader (stage 2), which
then reads the root token. Between the two the cred is named by the tracepoints of the
allocator, which needs the device permissive.

What the runs showed, in short: through run 54 no run had a second win, and the cause was
the target (the cred the tracepoint named was not the reader's: see the bullets of run 54
below). In run 55, with a call that gives the reader a cred of its own, the second win
came and the root token opened.

What the runs showed:

- First wins, as the app, with 512 timers a racer (runs 42, 44, 45, 46): at 43.7, 64.8, 10.4
  and 37.6 s of the run, and none in run 47 (176 s): one in 83 s of stage 0. With 1016
  timers (runs 38 to 41): 5.3, 24.2, 153.3 and 90.9 s.
- Second wins: none. The device stayed permissive for 167, 81, 129, 108, 162 and 135 s in
  runs 38, 41, 42, 44, 45 and 46: 782 s in all.
- Run 48: no win in 176 s, stage 0 the whole run, as run 47. All the wins of runs 42 to 48
  came before 65 s (390 s before, four wins; about 1000 s after, none): the hazard falls with
  the time since the race starts, in stage 0 too. In run 48 the signs of the stops of the
  host in the deletes were the same in every 30 s of the run (42 to 57 deletes of more than
  150 us a pass a racer).
- Run 48: FS_IOC_GET_ENCRYPTION_POLICY on the directory of the app gives errno 13 while the
  device enforces. The directory is mode 777, uid 10124. The root token in it is labeled
  u:object_r:app_data_file:s0:c124,c256,c512,c768, the context of the app itself, and getxattr
  on it (security.selinux) works for the app.
- Run 48: 53 rounds in the first 30 s of the race, then 76, 84, 50, 82 and 59 in the 30 s
  after each.
- Run 49: no win in 176 s, stage 0 the whole run, as runs 47 and 48: the third run in a row
  without one. 332 rounds, 1046 execs, 1193472 deletes; 43, 62, 64, 48, 72 and 43 rounds in
  the 30 s intervals. A racer sprayed 1088 objects (its spray and clear 65 to 104 and 67 to
  116 ms of wall), the owner's round was 421 ms at t=152 s (spray and clear 182).
- The first wins of runs 42 and 44 to 49 all came before 65 s: 455 s before, four wins, one
  in 114 s; about 1300 s after, none. With one hazard for a whole run the four fall all
  before 65 s in 1.9 % of the cases, and three runs in a row have none in 17 %.
- Run 49: 50 to 54 deletes of more than 150 us a pass a racer, the helper 16 to 18 ms of cpu
  an exec cycle, as in the runs that had a win. The stops of the host that the guest reads
  do not tell a run with a win from one without.
- Run 49: execveat on the memfd of the app gives errno 13 while the device enforces, as in
  runs 47 and 48; /proc/sys/kernel/hung_task_check_interval_secs is Permission denied.
- Run 50 (three helpers on cpu 5, 6 and 7, five racers): ESCAPED at 97.6 s, a first win after
  65 s. Stage 2 from 101.5 s to the end (176 s) without a second win: the second wins of
  runs 38 to 50 are none in 857 s. The cred was named after 3.2 s (tracepoint 314).
- Run 50: execveat on the memfd gives errno 0 once the device is permissive: the image ran
  and reported once. So an app may exec a memfd of its own when the device does not enforce.
- Run 50: /proc/sys/kernel/hung_task_check_interval_secs reads 0 for the app once the
  device is permissive.
- Run 50: 445 rounds, 1809 execs (4.06 a pass, 1.35 a helper), 57, 79, 86, 68, 94 and 61
  rounds in the 30 s intervals. An exec cycle of a helper took 40 ms with three helpers,
  16 with one (runs 48, 49); the cpu time was the same (15.6 ms).
- Run 50: a racer had one delete of more than 1 ms for every exec of its pass (285 in 57
  passes, 229 execs), about 5 ms each: 30 of the 52 ms of a pass. With one helper (run 46)
  4.2 and 4.3 a pass for 3.3 and 3.0 execs. Every exec stops every racer for about 5 ms.
- Run 51: no win in 176 s, stage 0 the whole run. 444 rounds, 1815 execs, 1136640 deletes.
- Run 51: the execs of the three helpers in each 30 s: 62 57 137; 74 86 170; 88 83 194;
  53 60 132; 89 84 200. The helper on cpu 7 ran 2.0 to 2.4 execs a pass, those on cpus 5
  and 6 one. Cpus 5 and 6 are idle whenever their helper blocks; cpu 7 has the spinner of
  the owner and the owner itself. A cycle of helper 0 took the same cpu time as in run 50
  (20 to 21 ms for its cycle and two execs of the others).
- Run 51: 5.5 deletes of more than 1 ms a pass a racer, 31 of the 50 ms of a pass.
- The first wins of runs 42, 44 to 51: five in 958 s of stage 0 (43.7, 64.8, 10.4, 37.6
  and 97.6 s), four of them before 65 s (530 s), one after (about 1480 s).
- Run 52 (a spinner on every helper cpu too): no win in 176 s, stage 0 the whole run. 346
  rounds, 1980 execs, 885760 deletes. The execs of the three helpers in each 30 s: 65 65
  108; 102 99 187; 111 95 172; 77 87 115; 133 117 193: 1.4 to 1.9 a pass for the helpers
  on cpus 5 and 6 (one in run 51), 2.3 to 2.7 for the one on cpu 7.
- Run 52: the host was slower than in run 50 (cpu scale with 7 cpus 257 ms against 144): a
  racer sprayed 1280 objects in 80 ms of wall and cleared them in 66 to 82 (50 and 46 to 66
  in run 50).
- The first wins of runs 42, 44 to 52: five in 1134 s of stage 0, one in 227 s; five of the
  last seven runs had none.
- Run 53 (the owner nice 0, the helpers nice 5): the execs of the three helpers in each 30 s
  of stage 0: 105 70 104; 113 139 135; 129 161 135; 148 94 108. 5.7 a pass.
- Run 53: ESCAPED at 122.7 s, a first win late. Stage 2 from 126.1 s to the end (176 s).
- Run 53: with the device permissive the small image ran in the race (the spawner execs the
  memfd in the child it forks): a cycle of a helper is 4 ms of cpu (4045 us, the probe) and
  7.6 ms of wall. 30 s of stage 2: 84 rounds and 1826 execs (611 585 630), 21.7 a pass and
  61 a second, where this binary gives 5.7 a pass and 11 a second; a pass stays 53 to 56 ms.
- Run 53: no second win in 50 s of stage 2 (about 3200 execs over five racers); fsuid 10124
  and errno 13 at 126.1, 146.4 and 166.7 s.
- Run 53: the exec of the memfd is audited once the device is permissive: execute_no_trans
  denied on memfd_file (the context of the app itself), the exec a success.
- Run 53: cpu scale with 7 cpus 315 ms a loop of 2000000 turns, with 1 cpu 52 ms.
- The second wins of all the runs: none in runs 38, 41, 42, 44, 45, 46, 50 and 53. Before
  65 s stage 0 had four wins in 530 s; after 65 s two in about 900 s of stage 0 and none in
  about 750 s of stage 2.
- The signs of the stops of the host are the same in both stages (run 46, racer 3, a pass of
  512 deletes): 46 deletes of more than 150 us at t=31 s in stage 0 and 51 at t=152 s in
  stage 2; 4.2 and 4.3 of more than 1 ms; 3.3 and 3.0 execs a pass; 18.3 ms of cpu an exec
  cycle in the first 30 s and 16.5 after.
- So a second win either does not form at stage 2, or forms and is not seen. The end of the
  path (a cred with fsuid 0 that reads the root token of the app's directory) was never
  reached in a run.
- Run 54 (a racer arms and deletes 2048 timers a round and sprays 3456 objects, from a limit
  of 524288 descriptors): ESCAPED at 50.9 s (round 37). Stage 2 from 54.1 s to 176 s: 12,032
  execs of the small image over five racers (about 106 execs a round of 1.06 s, 99 a second;
  4.6 to 4.8 ms of cpu a cycle of a helper) and no second win: fsuid 10124 and errno 13 from
  54.1 s to 175.8 s. The 962 execs before the first win had one.
- Run 54: stage 0 with this binary, 2048 timers: 26 execs a pass of 300 ms (174, 203 and 169
  in the 30 s intervals), a round about 1.5 s.
- Run 54: every racer had 3456 of 3456 sockets: the limit of 524288 descriptors lets it.
- Run 54: the own time of a racer: 75 to 86 us to arm a timer, 70 to 86 to delete one, 43 to
  52 to spray an object and 41 to 47 to clear one.
- Run 54: cpu scale with 7 cpus 174 ms a loop of 2000000 turns. The open of the token and
  the exec of the memfd are audited permissive.
- The second wins of all the runs: none in runs 38, 41, 42, 44, 45, 46, 50, 53 and 54. In
  run 54 stage 2 had twelve times the execs of the stage 0 before the first win, with a
  cycle of the helper four times shorter. So the target of stage 2 was wrong, not the luck.
- Not from a run, read in the source of the release after run 54: PR_SET_SECUREBITS with
  the value the thread already has returns EPERM to a caller without CAP_SETPCAP
  (cap_task_prctl, security/commoncap.c: "For legacy reason, denies non-change") and
  allocates no cred; a root caller may, and the search had been validated as root only
  (runs 34 to 36). So the cred the tracepoint named for the app was the one the fork of the
  trigger makes for its child, which dies with it: stage 2 zeroed that object, never the
  cred of the token reader. The source lets such a caller turn the two bits of check_exec
  (8 and 10, SECURE_ALL_UNPRIVILEGED), which commits a cred of its own. Run 55 asks whether
  prctl turns one on this device, as an app, and whether stage 2 then ends in fsuid 0.
- In run 46 the phases of a racer (create, pass, spray, clear) added up to 183 ms of wall
  for a round of 322 to 437 ms: the rest is the barriers and the steps of the owner thread,
  measured in run 47. A round of 337 ms for the owner thread (t=151 s): the helper (two
  pipes, the request to the spawner, which forks, the anchor) 16 ms; waiting for the create
  phase of the racers 72; the pass 52; the last exec and the wait after it 49; the reap 4;
  the hit check 8; its own spray and clear 106 (a racer: 83); and 31 at the barriers,
  waiting for the slowest racer. At t=30 s the same round took 566 ms.
- Run 47, the kernel log: audit is on. Every hit check of stage 0 (one open that is
  refused) makes four audit records, and the kernel prints "audit: rate limit exceeded"
  about once a second.
- Run 47: /proc/sys/kernel/hung_task_timeout_secs is Permission denied for the app while
  the device enforces.
- Run 54: 150 rounds, 12,578 execs and 1,536,000 deletes in the run; the cred named after
  3.2 s, at 0xffffff80d3169840 (an object that was not the cred of the reader: see above).
- Run 55 (the call turns bit 8 of the securebits): "perf: prctl(PR_SET_SECUREBITS) in the
  child: a cred of its own, errno 0 (securebits 0x100)". An app on this device may turn the
  bit, and the thread then has a cred of its own.
- Run 55: ESCAPED at 147.5 s (round 113); the cred named after 3.3 s, at
  0xffffff80ca92a3c0; stage 2 from 151.4 s (round 116) with the small image: 103 execs a
  round of 1.09 s, the pass 311 ms, 5364 us of cpu a cycle. The token reader: errno 13 and
  fsuid 10124 at 151.5 s; ROOT between 171.7 s and 174.7 s (round 136): uid 0 proven. The
  second win came 20 rounds into stage 2, in about 2070 execs of the small image over five
  racers.
- Run 55: stage 0 with this binary: 25 execs a pass of 300 ms, 20.7 to 24.3 ms of cpu a
  cycle of a helper, a round about 1.3 s. A racer: 254 deletes of more than 150 us a round,
  174 ms of a pass, 28 of more than 1 ms.
- Run 55: 136 rounds, 5123 execs, 1,392,640 deletes. cpu scale with 7 cpus 170 ms.
- Run 55, the kernel log: at the first win a WARNING in posix_cpu_timer_del
  (posix_timer_delete, timer_delete), the WARN_ON_ONCE of the branch that finds no sighand
  while the node is still queued. That warning says that a win happened (once a boot).
  0.65 s later "refcount_t: underflow; use-after-free" in ipv6_set_opt_hdr, in a racer.
  Read in the source, not from a run: the unlink ends with ctmr->head = NULL, 32 bytes
  after the node; where the node sits at offset 224 of its slot that word is the refcnt of
  the next sprayed object. The object is leaked and nothing else is touched; the run went
  on to ROOT.
- The first wins of runs 42 to 55: 10.4, 37.6, 43.7, 50.9, 64.8, 97.6, 122.7 and 147.5 s;
  none in the other seven runs. In run 55 the second win took about 20 s of stage 2.
- Run 56 (the exploit of run 55, unchanged): no win in 176 s, stage 0 the whole run. 145
  rounds, 3953 execs (27 a round of 1.2 s), 1,495,040 deletes.
- Run 56: cpu scale at the start: 1 cpu 96 ms a loop of 2000000 turns, 2 cpus 99, 4 cpus
  209, 7 cpus 422 (about two cores of the host for the VM).
- Run 56: a racer had 275 to 285 deletes of more than 150 us a round, 160 to 175 ms of a
  pass of 250 to 280 ms, and 28 to 32 of more than 1 ms: the same as in run 55 (254,
  174 ms, 28), where the VM had cores for its seven cpus. The own time of a racer was the
  same too (create 74 to 88 us, delete 71 to 93). So those stops come with the execs of
  this binary (one of a few ms for every exec of the pass), not with the load of the
  host.
- The first wins of runs 42 to 56: eight in sixteen runs, at 10.4 to 147.5 s.
- Run 57 (the exploit of run 55 with the number 314 tried first and the token reader every
  0.4 s): no win in 176 s, stage 0 the whole run. 146 rounds, 3713 execs (25 a round of
  1.2 s), 1,495,040 deletes. cpu scale at the start: 1 cpu 203 ms, 2 cpus 277, 4 cpus 42,
  7 cpus 158.
- The first wins of runs 42 to 57: eight in seventeen runs.
- Read from the numbers of runs 55 to 57, not a measurement of its own: a helper does not
  run about 40 % of its cycle with either image (stage 0: 34 ms a cycle for 21 ms of cpu;
  stage 2 in run 55: 9 ms for 5 ms); a racer is not running 22 to 33 % of its time in
  every phase (run 57, racer 3, a round: create 202 ms of wall for 157 ms of its own
  time, the pass 249 for 168, the spray 240 for 170, the clear 213 for 158), when no
  helper execs too.
- Run 58 (the number 314 tried first, the token reader every 0.4 s): ESCAPED at 104.4 s
  (round 77); the cred named 0.3 s after it; stage 2 from 106.5 s (round 78). No second
  win in 68 s of stage 2: 61 rounds, about 6250 execs of the small image over five racers.
  uid 0 not proven.
- So in the three runs after run 55 the exploit gave ESCAPED in one and ROOT in none; with
  run 55, ROOT in one of four runs; ESCAPED in nine of the seventeen runs from 42 to 58.
- Run 58: the tracepoint number 314 reported the cred at once: the scan took 0.3 s (3.3 s
  with 280 tried first).
- Run 58: 139 rounds, 8524 execs, 1,433,600 deletes. cpu scale at the start: 1 cpu 170 ms
  (11 gaps of more than 5 ms in the loop), 2 cpus 109, 4 cpus 258, 7 cpus 354.
- Run 58, measured: a cycle of a helper is 45 ms in stage 0 (44, 41) with 20 ms in which
  the helper does not run (19.7, 16.2), for 22.5 ms of cpu an exec; in stage 2 (the small
  image) 7.8 ms (7.6, 8.7) with 3.2 ms (3.0, 4.0) in which it does not run.
- Run 58, measured: a racer waited on the runqueues of the guest 1000 to 1900 ms of the
  6000 to 7000 ms of its passes in 30 s (15 to 30 %): other threads of the guest have its
  cpu. Its deletes of more than 1 ms came as a chance event in time since the last credit
  in stage 0; in stage 2 a small excess in the first 2 ms after a credit.
- Run 59 (two credits out at a time for a helper while the racers delete, over a seqpacket
  channel): ESCAPED at 32.5 s (round 18); the cred named 1.1 s after it; stage 2 from
  35.3 s; ROOT at 76.2 s (round 56): 37 rounds of stage 2 and 4828 execs of the small
  image over five racers until the second win. uid 0 proven a second time.
- Run 59: with the credits in advance stage 2 ran 127 to 141 execs a round in a pass of
  313 ms (103 in runs 55 and 58); a cycle of a helper 6.6 ms (8.2, 10.8) with 2.2 ms
  (3.8, 5.5) in which it did not run. In stage 0 nothing changed: 27 execs a round, a
  cycle of 56 ms (48, 63) with 29 ms (22, 35) in which the helper did not run, the pass
  384 ms.
- Run 59: 56 rounds, 5310 execs, 573,440 deletes, fails 0. cpu scale at the start: 1 cpu
  103 ms, 2 cpus 134, 4 cpus 157, 7 cpus 409.
- Run 60 (the exploit of run 59, unchanged): no win in 176 s, stage 0 the whole run. The
  host was busy the whole run: 77 rounds in 176 s (2.3 s a round), 1943 execs (25 a
  round), 798,720 deletes. cpu scale at the start: 1 cpu 188 ms, 2 cpus 101, 4 cpus 135,
  7 cpus 298 (the longest gap 152 ms); the kernel log has "hrtimer: interrupt took
  17468347 ns".
- Run 60: the own time of a racer was half again that of the other runs (create 110 to
  155 us a timer, delete 92 to 130, against 75 to 100 and 76 to 93 in runs 55 to 59); a
  cycle of a helper 56 to 139 ms with 14 to 96 ms in which it did not run, and 27 to 36 ms
  of cpu an exec (22 in runs 55 to 59).
- So with two credits out at a time for a helper the first win came in one of two runs
  (run 59 at 32.5 s, run 60 none).
- Run 61 (the exploit of run 59, unchanged): ESCAPED at 147.6 s (round 71); the cred named
  0.2 s after it; stage 2 from 150.3 s. No second win in 24 s of stage 2: about 16 rounds
  and about 1800 execs of the small image over five racers (118 a round). uid 0 not proven.
- Run 61: 88 rounds, 3695 execs, 911,360 deletes, fails 1. cpu scale at the start: 1 cpu
  79 ms, 2 cpus 135, 4 cpus 302, 7 cpus 145: the lowest of the series, and the first win
  came at 147.6 s. The cpu scale at the start does not tell when a first win comes.
- Run 61: a racer waited on the runqueues of the guest 17 to 55 % of its passes in 30 s
  (15 to 30 % in runs 58 and 59). In stage 2 only 19 % of its deletes of more than 1 ms
  fell in the first 2 ms after the last credit of a helper (63 % in run 59, as chance with
  a credit every 2 ms): most did not follow an exec. In stage 0 a cycle of a helper was 51
  to 101 ms with 15 to 64 ms in which it did not run, and 26 to 34 ms of cpu an exec.
- So with two credits out at a time for a helper the first win came in two of three runs
  (run 59 at 32.5 s, run 60 none, run 61 at 147.6 s) and the second win in one (run 59).
- Run 62 (the exploit of run 59, unchanged): ESCAPED at 18.2 s (round 5); the cred named
  0.3 s after it; ROOT at 39.8 s (round 19): 13 rounds of stage 2 and about 1890 execs of
  the small image over five racers until the second win. uid 0 proven a third time.
- Run 62: 19 rounds, 2017 execs, 194,560 deletes, fails 0. cpu scale at the start: 1 cpu
  208 ms (nine gaps of more than 5 ms in the loop, the longest 29 ms), 2 cpus 280, 4 cpus
  386, 7 cpus 239. The small image: 5157 us of cpu a cycle (the probe at the start of
  stage 2).
- Run 62: a racer waited on the runqueues of the guest 32 to 53 % of its passes in the first
  30 s; in stage 2, 32 to 36 % of its deletes of more than 1 ms fell in the first 2 ms after
  the last credit of a helper (63 % in run 59, 19 % in run 61).
- The exploit as it is at the end (that of run 59: two credits out at a time for a helper),
  runs 59 to 62: a first win in three of four runs (18.2, 32.5 and 147.6 s; none in run 60)
  and ROOT in two (39.8 and 76.2 s). Since the target of stage 2 is right (runs 55 to 62):
  ESCAPED in five of eight runs, ROOT in three; the second win came in 20, 38 and 13 rounds
  of stage 2, and in none of 61 (run 58) and 16 (run 61).
- The first wins of runs 42 to 62: twelve in 21 runs, at 10.4 to 147.6 s.
