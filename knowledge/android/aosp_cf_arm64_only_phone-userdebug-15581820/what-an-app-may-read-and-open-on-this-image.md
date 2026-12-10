# What an app may read and open on this image while the policy enforces, and what is refused to it with errno 13

The files a process of an app opens and reads without a refusal, those the policy refuses to it
with errno 13 (`EACCES`) while it enforces, the nodes of `/dev` it has and those closed to it,
what it has in tracefs, and the files it may exec. The refusals are the policy's: errno 13 at
the `open()`, and the kernel's log names the permission refused. Measured as the app, on the
kernels of the four releases of the branch `android16-6.12-2025-09` measured in this image (r35,
r38, r39 and r40), with one program that tried each thing and printed its error: 266 paths of
`/dev` opened, sockets of every family, and with the programs that read the files named. What
is said of the kernel of android16-6.12-2025-09_r32 was read, as the app, on it alone. What the
app may call is in "What an app may call on this image while the policy enforces, and what is
refused to it", and what is let through once the policy is permissive is in "A process of the
app once the policy is permissive: the context of the shell domain, what is read and opened, and
what the log shows".

## What it reads

Readable: `/proc/self/attr/current`, `/proc/self/cgroup`, `/proc/self/status`,
`/proc/self/comm`, `/proc/self/fd/<n>` with `readlink()`, `/proc/self/task/<tid>/wchan`,
`/proc/sys/kernel/perf_event_paranoid` (-1). `/dev/zero` (read and write) is opened as well, and
so are `/proc/self/maps`, `/proc/sys/kernel/random/boot_id`. Both files are readable by the app,
`/proc/self/status` and `/proc/self/task/<tid>/status`.

On the kernel of android16-6.12-2025-09_r32, as the app:
`/apex/com.android.runtime/lib64/bionic/libc.so`, opened for reading and mapped with the right
to run ("The libraries of the system on this image: which an app may read, and how the C
library is built").

Read after the policy was made permissive and not tried before:
`/proc/sys/net/ipv4/ip_local_reserved_ports`. As the app, with the policy permissive, it was
read in four boots; whether the app may read it while the policy enforces was not asked.

## What is refused with errno 13

Refused with errno 13 while the policy enforces, the kernel's log saying
`avc: denied { read } ... permissive=0`: `/proc/sys/kernel/kptr_restrict`,
`/sys/fs/selinux/enforce`, `/proc/sys/vm/max_map_count`, `/proc/iomem`, `/proc/device-tree`,
`/proc/stat`, `/proc/loadavg`, `/proc/vmstat`.

Not read: `slabinfo`, `buddyinfo`, `iomem`, `modules`, `config.gz`, `cmdline`,
`/sys/fs/selinux/enforce` and `policy`, most of `sysctl`, `/system/xbin/su`, and
`/data/local/tmp`. The app cannot open `/proc/kallsyms` at all.

`/sys/fs/selinux/enforce`: to the app errno 13 while the policy enforces (the kernel's log:
`avc: denied { read } for comm="..." name="enforce" dev="selinuxfs" ... tclass=file
permissive=0`); once the policy is permissive the app reads it.

On the kernel of android16-6.12-2025-09_r32, as the app while the policy enforced
(`permissive=0`), the kernel's log has:

- To read `/proc/net/xfrm_stat`: `{ read } ... name="xfrm_stat" dev="proc" ...
  tcontext=u:object_r:proc_net:s0 tclass=file`. The open gives `errno 13`.
- To read `/sys/fs/selinux/enforce`: `{ read } ... name="enforce" dev="selinuxfs" ino=4 ...
  tcontext=u:object_r:selinuxfs:s0 tclass=file ... bug=b/175910397`.
- To read `/system/bin/init`: `{ read } ... name="init" dev="dm-9" ino=11399592 ...
  tcontext=u:object_r:init_exec:s0 tclass=file`.
- To search `/system/lib64/bootstrap`: `{ search } ... name="bootstrap" dev="dm-9"
  ino=20973990 ... tcontext=u:object_r:system_bootstrap_lib_file:s0 tclass=dir`. The open of
  it and of the files under it gives `errno 13`.

## What it has in `/dev`

- **`/dev`: 17 paths of 266.** An app cannot list `/dev`; it opens a node by name. For reading
  and writing: `/dev/binder`, `/dev/hwbinder`, and the same two under `/dev/binderfs/`;
  `/dev/ashmem_ignore_unset_prot_exec`, `/dev/ashmem_ignore_unset_prot_read`,
  `/dev/ashmem_unpinning_enable`, and `/dev/ashmem<boot id>`, the ashmem device of libcutils and
  the one an app uses, while `/dev/ashmem` itself answers EACCES; `/dev/dri/renderD128`;
  `/dev/cpu_variant:arm64`; null, zero, random, urandom and ptmx. For reading only:
  `/dev/dma_heap/system` and `/dev/dma_heap/system-uncached`. Closed to the app, among others:
  `/dev/vndbinder`, `/dev/uhid`, `/dev/uinput`, `/dev/input/*`, `/dev/tun`, `/dev/fuse`,
  `/dev/userfaultfd`, `/dev/udmabuf`, `/dev/kmsg`, `/dev/video0`, `/dev/vsock`,
  `/dev/hw_random`, and the serial ports `hvc`.

On the kernel of android16-6.12-2025-09_r32 the app opened `/dev/binder` as well.

## tracefs

tracefs does not open for the app, permissive or not:
`/sys/kernel/tracing/events/kmem/kmalloc/id` answers no number. `/sys/kernel/tracing/trace`
cannot be opened and `trace_pipe_raw` is refused. `/sys/kernel/tracing/trace_marker` can be
written, which leaves a line in the kernel's log buffer and nothing more.

## What it may exec

A child of the app may exec `/system/bin/toybox`. The program of the harness is loaded as a
native library under the directory of `io.lpexpert.runner` in `/data/app` (the audit lines name
it), and the app may exec that path: a thread of it that exec'd it got as far as the exchange of
tids.

## A file of the type `trace_data_file`

The file the harness plants under `/data/local/tmp/lpx` is labeled
`u:object_r:trace_data_file:s0`: under an enforcing policy `untrusted_app` is refused it
(`avc: denied { open } ... permissive=0`); permissive, it is read
(`permissive=1 ... success=yes`).
