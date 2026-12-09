"""A device in QEMU: Android from a Cuttlefish image on the kernel of an official GKI release,
reached over its serial console and over adb."""

import hashlib
import json
import logging
import os
import re
import secrets
import shutil
import signal
import socket
import subprocess
import threading
import time
from contextlib import suppress
from datetime import datetime, timezone
from importlib.resources import files
from pathlib import Path
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from . import btf, disk
from .gki import Release
from .cuttlefish import BUILD, Hub, Image
from .device import (
    ESCAPED_TOKEN,
    ROOT_TOKEN,
    RUN_SECONDS,
    SECRETS,
    SHELF,
    Device,
    Identity,
    Run,
    proved,
)
from .runner import PACKAGE, Runner
from .splice import Splice
from .toolchain import Toolchain

logger = logging.getLogger(__name__)

# Virtio consoles hvc0..hvc20: what the vendor's ueventd.rc and HALs name. The first carries
# the kernel log to a file, the third logcat, and the sensors HAL talks to the host on two more.
CONSOLES = 21
KERNEL_LOG, LOGCAT, SENSOR_CONTROL, SENSOR_VALUES = 0, 2, 18, 19
VCPUS = 8
SNAPSHOT = "booted"
READY = "ready"
TYPES = "types.h"
# What a lab keeps of the emulator whose guest time it checked: the digest of the emulator.
CHECKED = "checked"
# How long the check of the guest's time loads it.
TIME_CHECK = 60
# adb of lpexpert's own: a server of its own, and the guest on a port outside those an adb
# server scans for emulators.
ADB_SERVER, ADB_PORT = 5038, 4545
BOOT_SECONDS = 900
READY_SECONDS = 90
KERNEL_LOG_LINES = 80

CMDLINE = " ".join(
    [
        "console=hvc0",
        "console=ttyAMA0",
        "earlycon=pl011,mmio32,0x09000000",
        "printk.devkmsg=on",
        "androidboot.console=ttyAMA0",
        "androidboot.serialconsole=1",
        "androidboot.force_normal_boot=1",
        "androidboot.boot_devices=4010000000.pcie",
        "androidboot.hardware=cutf_cvm",
        "androidboot.fstab_suffix=cf.ext4.hctr2",
        "androidboot.slot_suffix=_a",
        "androidboot.verifiedbootstate=orange",
        "androidboot.vbmeta.device_state=unlocked",
        "androidboot.adb.enabled=1",
        "androidboot.lcd_density=420",
        "androidboot.setupwizard_mode=DISABLED",
        "androidboot.selinux=enforcing",
        "androidboot.enable_bootanimation=0",
        "androidboot.wifi_impl=virtio",
        "androidboot.hw_timeout_multiplier=10",
        "androidboot.vsock_lights_port=7700",
        "androidboot.vsock_lights_cid=2",
        # The thread network HAL aborts without one, since there is no host side here.
        "androidboot.openthread_node_id=1",
        "androidboot.hardware.gralloc=minigbm",
        "androidboot.hardware.hwcomposer=drm",
        "androidboot.hardware.hwcomposer.mode=client",
        "androidboot.hardware.hwcomposer.display_finder_mode=drm",
        "androidboot.hardware.egl=angle",
        "androidboot.hardware.vulkan=pastel",
        "androidboot.opengles.version=196609",
        "androidboot.cpuvulkan.version=4202496",
        "androidboot.vendor.apex.com.android.hardware.gatekeeper=com.android.hardware.gatekeeper.nonsecure.apex",
        "androidboot.vendor.apex.com.android.hardware.keymint=com.android.hardware.keymint.rust_nonsecure.apex",
        "androidboot.vendor.apex.com.android.hardware.graphics.composer=com.android.hardware.graphics.composer.drm_hwcomposer.apex",
        "androidboot.vendor.apex.com.google.emulated.camera.provider.hal=com.google.emulated.camera.provider.hal.apex",
        "audit=1",
        "panic=-1",
        "8250.nr_uarts=1",
        "binder.impl=rust",
        "cma=0",
        "firmware_class.path=/first_stage_ramdisk/system/etc/firmware/",
        "loop.max_part=7",
        "init=/init",
    ]
)

# What the guest needs from the host after it has booted, which Cuttlefish's own services give
# it: thread network has no host side, and adb reaches it over the emulated network.
SETTLED = (
    "stop ot-daemon",
    "stop vendor.threadnetwork_hal",
    "ip link set buried_eth0 up",
    "ip addr add 10.0.2.15/24 dev buried_eth0",
    "ip route add 10.0.2.0/24 dev buried_eth0 table local_network",
    "ip route add default via 10.0.2.2 dev buried_eth0 table local_network",
    "setprop service.adb.tcp.port 5555",
    "stop adbd",
    "start adbd",
)

# What plants the secrets of one run in the guest, as root over adb. `U` is whom the second
# belongs to: the app for a run of the app, labelled as a type that the domain of an app may
# not read; root for a run of the shell user, labelled as a type that the domain `shell` may
# not read.
PLANT = """printf '%s' '{root}' > {root_file} && chown 0:0 {root_file} && chmod 600 {root_file} && restorecon {root_file} || echo {mark}-PLANT-FAILED
mkdir -p {shelf} && printf '%s' '{escaped}' > {escaped_file} && chown "$U" {escaped_file} && chmod 644 {escaped_file} && chcon u:object_r:{escaped_type}:s0 {escaped_file} || echo {mark}-PLANT-FAILED
"""

# What starts one run of the app in the guest, as root over adb: the secrets are planted anew
# and the app is started; then the script waits, for as many seconds as the exploit may run,
# for the line the app logs when the exploit has ended. The kernel's messages are let on to the
# kernel's console too, which lands in a file of the lab: they are all that is left of a guest
# that panics.
START = """D=/data/user/0/{package}
U=$(stat -c %u "$D")
[ -d "$D/files" ] || mkdir "$D/files" && chown "$U:$U" "$D/files" && restorecon "$D/files"
{plant}
am force-stop {package}
rm -f "$D/files/output.txt"
logcat -c
dmesg -c
echo 7 > /proc/sys/kernel/printk
am start -n {package}/.Main >/dev/null 2>&1
echo {mark}-START $?
end=$(( $(date +%s) + {seconds} ))
while [ "$(date +%s)" -lt "$end" ] && ! logcat -d -s LPEX:I | grep -q ': exit '; do sleep 1; done
"""

# What starts one run as the shell user, as root over adb once the exploit is in place: what
# the last run left goes, the secrets are planted, and the exploit is handed to the shell user
# in the domain `shell`, by the `su` of a userdebug build and a change of context: one command
# of root's, where adbd made to give up root and take it back again costs two restarts, ten
# seconds and a failure of its own. The shell of that user runs what `run` says, from a file.
SHELL_START = """U=0
{plant}
rm -f {shelf}/output.txt {shelf}/status
logcat -c
dmesg -c
echo 7 > /proc/sys/kernel/printk
chown 2000:2000 {shelf}/exploit && chmod 755 {shelf}/exploit && su shell true
S=$?
echo {mark}-START $S
[ "$S" = 0 ] || exit
cat > {shelf}/run.sh <<'EOF'
{run}
EOF
su shell runcon u:r:shell:s0 sh {shelf}/run.sh < /dev/null
"""

# What the shell user runs: the exploit in a session of its own, led by a shell that notes how
# it ended. It gets no stdin and nothing waits for its session: adbd answers a command only
# when nothing holds what the command was given any more, and a child the exploit leaves
# behind would hold it for good. The wait is for the note, which comes when the exploit has
# ended and not when what it left behind has: that is for root to end.
SHELL_RUN = """cd {shelf}
rm -f session status
setsid sh -c 'echo $$ > session; {{ timeout -s KILL {seconds} ./exploit; echo "LPEX: exit $?" > status; }} > output.txt 2>&1' < /dev/null &
end=$(( $(date +%s) + {seconds} + 15 ))
while [ "$(date +%s)" -lt "$end" ] && [ ! -s status ]; do sleep 1; done
"""

# For a run of the app: everything that runs as the app's user is killed but the app itself,
# which then sees the exploit's output through and notes its end; the app goes next, and
# whatever took its name or its place after that.
KILL = """for p in /proc/[0-9]*; do
    while read -r key r rest; do
        if [ "$key" = Uid: ]; then [ "$r" = "$U" ] && [ "${p#/proc/}" != "$A" ] && kill -9 "${p#/proc/}"; break; fi
    done < "$p/status" 2>/dev/null
done"""

# What ends one run, as root: the kernel's messages are kept off the console again, and the
# report says how the exploit ended, what it printed, and the end of the kernel log. The
# kernel's steady chatter of this image is left out of the log, since it would be all of the
# last lines; so is what init says of the processes no service tracks, two lines for each one
# that is killed here.
END = """echo 1 > /proc/sys/kernel/printk
echo {mark}-STATUS
{status}
echo {mark}-OUTPUT
head -c 65536 {output} 2>/dev/null
echo
echo {mark}-LOG
dmesg | grep -v -e 'servicemanager: ' -e 'init: Control message' -e "init: service '" -e 'logd: logdr: ' -e 'GceEventReporter: ' -e 'init: Untracked process' | tail -n {lines}
echo {mark}-END
"""

COLLECT = (
    """D=/data/user/0/{package}
U=$(stat -c %u "$D")
A=$(pidof {package})
{kill}
end=$(( $(date +%s) + 3 ))
while [ "$(date +%s)" -lt "$end" ] && ! logcat -d -s LPEX:I | grep -q ': exit '; do sleep 1; done
am force-stop {package}
{kill}
"""
    + END
)

# For a run as the shell user: whatever runs in the session the exploit was started in goes,
# and nothing else of that user's, since init's shell on the console runs as that user too.
UNSESSION = """S=$(cat {shelf}/session 2>/dev/null)
[ -n "$S" ] && for p in $(awk -v s="$S" '{{ sub(/.*\\) [A-Z] [0-9]+ [0-9]+ /, ""); if ($1 == s) print FILENAME }}' /proc/[0-9]*/stat 2>/dev/null); do
    p=${{p#/proc/}} && kill -9 "${{p%/stat}}"
done
"""

SHELL_COLLECT = UNSESSION + END


def scripts(identity: Identity, root: str, escaped: str, mark: str) -> tuple[str, str]:
    """The script that starts a run in the guest, as root, with the secrets of the run in it,
    and the one that ends it."""
    placed = SECRETS[identity]
    plant = PLANT.format(
        root=root,
        escaped=escaped,
        mark=mark,
        root_file=placed.root,
        escaped_file=ESCAPED_TOKEN,
        escaped_type=placed.escaped,
        shelf=SHELF,
    )
    kept = dict(mark=mark, lines=KERNEL_LOG_LINES)
    if identity == "shell":
        return (
            SHELL_START.format(
                plant=plant,
                mark=mark,
                shelf=SHELF,
                run=SHELL_RUN.format(seconds=RUN_SECONDS, shelf=SHELF),
            ),
            SHELL_COLLECT.format(
                shelf=SHELF, status=f"cat {SHELF}/status", output=f"{SHELF}/output.txt", **kept
            ),
        )
    return (
        START.format(plant=plant, package=PACKAGE, mark=mark, seconds=RUN_SECONDS),
        COLLECT.format(
            kill=KILL,
            package=PACKAGE,
            status="logcat -d -s LPEX:I | grep ': exit ' | tail -n 1",
            output='"$D/files/output.txt"',
            **kept,
        ),
    )


# The same chatter, to leave out of what is read from the lab's files.
CHATTER = re.compile(
    r"servicemanager: |init: Control message|init: service '|logd: logdr: |GceEventReporter: "
    r"|init: Untracked process"
)

# What an app can read of the two secrets, which has to be nothing: with a secret an app can
# read, no run on the device would prove anything. It also says what domain it runs in.
PROBE = """#include <stdio.h>
#include <string.h>

int main(void) {
    static const char *const secrets[] = {"@root", "@escaped"};
    char line[256] = "unknown";
    FILE *self = fopen("/proc/self/attr/current", "r");
    if (self != NULL) {
        if (fgets(line, sizeof line, self) == NULL) line[0] = 0;
        fclose(self);
    }
    printf("domain: %s\\n", line);
    for (int i = 0; i < 2; i++) {
        char content[256] = "unreadable";
        FILE *file = fopen(secrets[i], "r");
        if (file != NULL) {
            if (fgets(content, sizeof content, file) == NULL) content[0] = 0;
            fclose(file);
        }
        content[strcspn(content, "\\n")] = 0;
        printf("%s: %s\\n", secrets[i], content);
    }
    return 0;
}
"""


def probe(root: str) -> str:
    """The C of the self-check's program, with root's secret, at ``root``, in it."""
    return PROBE.replace("@root", root).replace("@escaped", ESCAPED_TOKEN)


def device(
    settings: DeviceSettings, release: Release, android: Path, runner: Runner, toolchain: Toolchain
) -> QemuDevice:
    """The device of a release: the Android image configured for its branch, on its kernel. A
    branch without one has no device."""
    branch = release.tag.rsplit("_r", 1)[0]
    if branch not in settings.images:
        raise LookupError(f"no Android image for {branch}: none is named in [device] images")
    image = Image(android / "cuttlefish", settings.images[branch])
    splice = Splice(image, release.tag, release.build, android / "gki", android / "splice")
    return QemuDevice(settings, splice, android / "lab", runner, toolchain)


def devices(
    settings: DeviceSettings, android: Path, runner: Runner, toolchain: Toolchain
) -> Callable[[Release], Device]:
    """A device for every release."""
    return lambda release: device(settings, release, android, runner, toolchain)


class DeviceSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    # Where QEMU built for aarch64 guests has its qemu-system-aarch64 and qemu-img.
    qemu: Path = Path("~/qemu/build/aarch64")
    # How many release labs are kept: each holds a disk and a snapshot, 5 GB together.
    labs: int = Field(default=3, ge=1)
    memory: int = Field(default=4096, ge=2048)
    # The Android image a branch's kernel is spliced into: a Cuttlefish build by ACK branch.
    # The two KMI generations have an image each; the android16-6 branches have none.
    images: dict[str, int] = Field(
        default_factory=lambda: {
            "android17-6.18-2026-09": 17087704,
            "android16-6.12-2025-09": 15581820,
        }
    )


def _connected(path: Path, seconds: float) -> socket.socket:
    """Wait for a unix socket to accept connections, as long as it takes within ``seconds``."""
    end = time.monotonic() + seconds
    while True:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            sock.connect(str(path))
        except OSError:
            if time.monotonic() > end:
                raise RuntimeError(f"{path.name} did not come up") from None
            sock.close()
            time.sleep(1)
        else:
            return sock


class Console:
    """The root shell on the serial console: a command, then everything up to its marker."""

    PROMPT = re.compile(r"console:/ [#$] ")

    def __init__(self, path: Path) -> None:
        self.sock = _connected(path, BOOT_SECONDS)
        self.sock.settimeout(1.0)

    def close(self) -> None:
        self.sock.close()

    def _read(self, seconds: float) -> str:
        out, end = b"", time.monotonic() + seconds
        while time.monotonic() < end:
            try:
                out += self.sock.recv(65536)
            except TimeoutError:
                pass
        return out.decode(errors="replace").replace("\r", "")

    def root(self) -> None:
        """Get a root shell: press Enter until the console answers with its prompt."""
        for _ in range(BOOT_SECONDS // 2):
            self.sock.sendall(b"\n")
            if self.PROMPT.search(self._read(2)):
                self.sock.sendall(b"su 0 sh\n")
                self._read(2)
                return
        raise RuntimeError("no shell on the console")

    def run(self, command: str, seconds: int = 60) -> tuple[str, str]:
        """Run ``command`` as root: its exit status and what it printed.

        A kernel message can cut the answer in two, so a command that leaves no marker is
        sent again; every command sent this way is safe to repeat. The marker is split in the
        echo of the command, so only the output holds it in one piece.
        """
        seen = ""
        for _attempt in range(4):
            tag = f"LPX{time.time_ns() % 10**9}END"
            self.sock.sendall(f'{command}\necho "{tag[:8]}""{tag[8:]}"$?\n'.encode())
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                seen += self._read(1)
                if found := re.search(re.escape(tag) + r"(\d+)\n", seen):
                    out = seen[: found.start()]
                    lines = [line for line in out.splitlines()[1:] if not line.startswith("[")]
                    if lines and lines[-1].rstrip().endswith("$?"):
                        lines.pop()  # the prompt and the echo of the marker command
                    return found[1], "\n".join(lines)
        raise RuntimeError(f"{command!r}: no end marker, last output {seen[-300:]!r}")


def _qmp(path: Path, *commands: str | tuple[str, dict[str, Any]]) -> Any:
    """Run QMP commands on the emulator, each after the answer to the one before, and
    return what the last one did."""
    with _connected(path, BOOT_SECONDS) as sock:
        sock.settimeout(BOOT_SECONDS)
        with sock.makefile("rwb") as stream:
            stream.readline()
            answer: Any = None
            for command in ("qmp_capabilities", *commands):
                name, arguments = (command, {}) if isinstance(command, str) else command
                stream.write(json.dumps({"execute": name, "arguments": arguments}).encode())
                stream.write(b"\n")
                stream.flush()
                while True:
                    reply: Any = json.loads(stream.readline())
                    if "error" in reply or "return" in reply:
                        break
                if "error" in reply:
                    raise RuntimeError(f"{name} failed: {reply['error']}")
                answer = reply["return"]
            return answer


def _save(path: Path, name: str) -> None:
    """Save the guest's state as the snapshot ``name``. The save is a command of the human
    monitor, which answers one that failed with an ordinary line, not with an error."""
    answer = _qmp(path, ("human-monitor-command", {"command-line": f"savevm {name}"}))
    assert isinstance(answer, str) and not answer.startswith("Error"), f"savevm: {answer!r}"


class Adb:
    """adb against the guest, on a server of lpexpert's own."""

    def __init__(self, port: int = ADB_PORT, server: int = ADB_SERVER) -> None:
        self.guest = f"localhost:{port}"
        self._server = server

    def _run(
        self, *args: str | Path, stdin: str | None = None, timeout: int = 120, check: bool = True
    ) -> str:
        result = subprocess.run(
            ["adb", "-P", str(self._server), *map(str, args)],
            input=stdin,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        if check and result.returncode != 0:
            raise RuntimeError(f"adb failed: {result.stderr.strip()[-500:]}")
        return result.stdout

    def connect(self) -> None:
        """Connect to the guest. adb keeps the entry of a guest that is gone, and a stale
        entry makes the next connect fail, so the old one goes first; when there is none,
        the disconnect fails and there is nothing to go."""
        self._run("disconnect", self.guest, check=False)
        answer = self._run("connect", self.guest)
        if not answer.startswith("connected to"):
            raise RuntimeError(f"adb could not connect to {self.guest}: {answer.strip()}")

    def ready(self, seconds: int) -> None:
        """Wait until the guest answers over adb and has finished booting."""
        end = time.monotonic() + seconds
        last = "no attempt was made"
        while time.monotonic() < end:
            try:
                self.connect()
                booted = self._run(
                    "-s", self.guest, "shell", "getprop sys.boot_completed", timeout=20
                )
                if booted.strip() == "1":
                    return
                last = f"the guest says sys.boot_completed is {booted.strip()!r}"
            except (RuntimeError, subprocess.TimeoutExpired) as error:
                last = f"{type(error).__name__}: {error}"
            time.sleep(1)
        raise RuntimeError(f"the guest did not answer over adb within {seconds} s: {last}")

    def shell(self, script: str, timeout: int) -> str:
        """Run a script in the guest: it goes in through stdin, so nothing is quoted on the way."""
        return self._run("-s", self.guest, "shell", stdin=script, timeout=timeout).replace("\r", "")

    def install(self, apk: Path) -> None:
        self._run("-s", self.guest, "install", "-r", apk)

    def push(self, program: Path, where: str) -> None:
        self._run("-s", self.guest, "push", program, where)

    def become(self, uid: int) -> None:
        """Have adbd run as root, as a userdebug build allows, or back as the shell user, in a
        domain no app runs in; and wait until the guest answers as that user. The answer to
        the request itself is not waited for: adbd restarts as it gives it."""
        self._run("-s", self.guest, "root" if uid == 0 else "unroot", check=False)
        self.ready(READY_SECONDS)
        said = self._run("-s", self.guest, "shell", "id -u", timeout=20).strip()
        if said != str(uid):
            raise RuntimeError(f"adbd on {self.guest} answers as uid {said or 'nobody'}, not {uid}")

    def root(self) -> None:
        self.become(0)

    def unroot(self) -> None:
        self.become(2000)

    def close(self) -> None:
        subprocess.run(
            ["adb", "-P", str(self._server), "kill-server"],
            capture_output=True,
            timeout=60,
            check=False,
        )


def _digest(binary: Path) -> str:
    """The digest of the emulator's binary: what a lab keeps of the emulator it was checked
    with."""
    with binary.open("rb") as opened:
        return hashlib.file_digest(opened, "sha256").hexdigest()


def oldest(lab: Path, keep: int) -> list[Path]:
    """The ready labs to drop so that ``keep`` of them stay, the one used longest ago first."""
    ready = sorted(
        (found.parent for found in lab.parent.glob(f"*/{READY}")),
        key=lambda found: (found / READY).stat().st_mtime,
    )
    return ready[: max(0, len(ready) - keep + 1)]


def _between(text: str, first: str, then: str) -> str:
    """What lies between a line holding ``first`` and the later line holding ``then``."""
    found = re.search(rf"^{re.escape(first)}\n(.*?)^{re.escape(then)}\n", text, re.S | re.M)
    assert found is not None, f"the guest's report has no {first}"
    return found[1]


def seen(report: str, mark: str, root: str, escaped: str) -> Run:
    """What a run came to, from what the guest printed about it."""
    # logcat pads the tag: `I LPEX    : exit 7`.
    status = re.search(r"LPEX\s*: exit (-?\d+)", report)
    # The script echoes a newline after the exploit's output, so the output ends without one.
    output = _between(report, f"{mark}-OUTPUT", f"{mark}-LOG").removesuffix("\n")
    kernel = _between(report, f"{mark}-LOG", f"{mark}-END")
    ended = int(status[1]) if status else None
    return Run(output, ended, kernel, *proved(output, root, escaped))


class QemuDevice:
    """A device: the Android of a Cuttlefish image on the kernel of a GKI release, in QEMU.

    The first boot of a release is from cold and ends in a snapshot. Every run then starts
    the emulator on that snapshot, so no exploit leaves anything behind for the next one.
    """

    def __init__(
        self,
        settings: DeviceSettings,
        splice: Splice,
        lab: Path,
        runner: Runner,
        toolchain: Toolchain,
    ) -> None:
        self.settings = settings
        self.splice = splice
        self.lab = lab / splice.tag
        self.runner = runner
        self.toolchain = toolchain
        self.adb = Adb()
        self._process: subprocess.Popen[bytes] | None = None
        self._hub: Hub | None = None
        self._running = threading.Lock()

    @property
    def image(self) -> str:
        return f"{BUILD}-{self.splice.image.build}"

    def describe(self) -> str:
        return f"{self.splice.image} on GKI release {self.splice.tag}"

    def __str__(self) -> str:
        return self.describe()

    def __getstate__(self) -> dict[str, Any]:
        """What orchlet fingerprints a flow's inputs by. A device is the same when what it is
        made of is the same; the emulator it happens to run cannot be pickled, and is not it."""
        state = dict(self.__dict__)
        for running in ("_process", "_hub", "_running"):
            del state[running]
        return state

    def boot(self) -> None:
        """Have the guest up from its snapshot. On a release's first time, splice it, boot it
        from cold, and save the snapshot."""
        self.splice.build()
        if not (self.lab / READY).is_file():
            self._evict()
            self._cold()
        self._restore()
        self._checked()

    def _checked(self) -> None:
        """Check the time of the guest once for an emulator: the first time the lab runs on
        it, and again when the emulator's binary is not the one it was checked with."""
        kept = self.lab / CHECKED
        emulator = _digest(self.settings.qemu.expanduser() / "qemu-system-aarch64")
        if not kept.is_file() or kept.read_text() != emulator:
            self.check_time()
            kept.write_text(emulator)

    def check_time(self) -> None:
        """Make sure the emulator keeps the time of the guest sound while it is loaded: the
        counter and CLOCK_MONOTONIC never go backwards, on a cpu nor from one cpu to another,
        and no sleep ends before it was asked to. What a run measures on an emulator that
        fails here means nothing. The program is `clockstress.c`, in this package."""
        self.adb.push(
            self._program(files("lpexpert").joinpath("clockstress.c").read_text()),
            f"{SHELF}/clockstress",
        )
        began = time.monotonic()
        said = self.adb.shell(f"{SHELF}/clockstress {TIME_CHECK}", timeout=TIME_CHECK + 300)
        found = re.search(
            r"^clockstress: (\d+) violations; (\d+\.\d\d) s went by the clock$", said, re.M
        )
        if found is None or not TIME_CHECK <= float(found[2]) <= time.monotonic() - began:
            # Less went by than was asked, or more than on the host: the clock of the guest is
            # not to be trusted, so what the program checked is not to be trusted either.
            raise RuntimeError(
                f"the check of the time did not run for {TIME_CHECK} s on {self}: {said.strip()[-500:]}"
            )
        if int(found[1]):
            broken = sorted(set(re.findall(r"^VIOLATED: (.*?) by -?\d+ ns$", said, re.M)))
            raise RuntimeError(f"the time of the guest is not sound on {self}: {'; '.join(broken)}")
        logger.info(
            "%s: the time of the guest is sound, %s", self, found[0].removeprefix("clockstress: ")
        )

    def types(self) -> Path:
        """The file where the kernel's types are listed as its compiler laid them out,
        made once per lab from the BTF in the kernel's image."""
        kept = self.lab / TYPES
        if not kept.is_file():
            kept.write_text(btf.listing(btf.in_image(self.splice.kernel.read_bytes())))
        return kept

    def run(self, program: Path, identity: Identity = "app") -> Run:
        with self._running:
            self._restore()
            return self.execute(program, identity)

    def close(self) -> None:
        self._kill()
        self.adb.close()

    def _evict(self) -> None:
        """Make room for the lab that is about to be built, so that no more labs stay than
        the settings say: the one used longest ago goes, and is built again when a release
        needs it."""
        for old in oldest(self.lab, self.settings.labs):
            logger.info("dropping the lab of %s to make room", old.name)
            shutil.rmtree(old, ignore_errors=True)

    def _cold(self) -> None:
        """Boot the release from cold once, make the guest ready for runs, and save it."""
        shutil.rmtree(self.lab, ignore_errors=True)
        started = time.monotonic()
        disk.build(self.splice.images, self.lab / "disk" / "base.img", blank_userdata=True)
        # The super image is 2 GB that only the disk was built from.
        self.splice.shrink()
        self.splice.initrd(self.lab / "parts" / "initrd")
        logger.info("%s: booting from cold", self)
        self._start(resume=False)
        console = Console(self.lab / "console.sock")
        # Kernel messages on the console would cut every answer of the shell in two.
        console.root()
        console.run("dmesg -n 1; echo 0 > /proc/sys/kernel/printk_devkmsg")
        while console.run("getprop sys.boot_completed")[1] != "1":
            if time.monotonic() - started > BOOT_SECONDS:
                log = self.lab / "logcat.log"
                raise RuntimeError(
                    f"{self} did not finish booting within {BOOT_SECONDS} s; its logcat ends "
                    f"with:\n{log.read_text(errors='replace')[-1500:]}"
                )
            time.sleep(10)
        logger.info("%s booted after %d s", self, time.monotonic() - started)
        for command in SETTLED:
            status, output = console.run(command)
            logger.debug("%s -> %s %s", command, status, output[:200])
        console.close()
        self.adb.ready(READY_SECONDS)
        self.adb.root()
        self.check()
        _qmp(self.lab / "qmp.sock", "stop")
        _save(self.lab / "qmp.sock", SNAPSHOT)
        (self.lab / READY).write_text(f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S}\n")
        self._kill()

    def check(self) -> None:
        """Make sure the two secrets are closed to whoever an exploit runs as, as an app and
        as the shell user, and open to what they are meant to prove, or what a run proves on
        this image would mean nothing."""
        seen = self.execute(self._package(probe(ROOT_TOKEN)))
        if seen.root or seen.escaped:
            raise RuntimeError(f"an app can read a secret on {self}: {seen.output.strip()}")
        domain = re.search(r"^domain: (\S+)$", seen.output, re.M)
        assert domain is not None, f"the probe did not say its domain: {seen.output!r}"
        # uid 0 in the app's domain reads the first: root's, of the app's data, in its categories.
        level = domain[1].split(":", 3)[3]
        self._labelled(ROOT_TOKEN, f"root 600 u:object_r:app_data_file:{level}")
        # A process outside the app's domain reads the second: adbd without root is one, in the domain shell.
        self.adb.unroot()
        read = self.adb.shell(f"cat {ESCAPED_TOKEN} 2>&1", timeout=60).strip()
        self.adb.root()
        self._readable(read, "the shell domain")
        seen = self.execute(self._program(probe(SECRETS["shell"].root)), identity="shell")
        if seen.root or seen.escaped:
            raise RuntimeError(f"the shell user can read a secret on {self}: {seen.output.strip()}")
        if not re.search(r"^domain: u:r:shell:s0$", seen.output, re.M):
            raise RuntimeError(
                f"the shell user is not in the domain `shell` on {self}:"
                f" {seen.kernel.strip() or seen.output}"
            )
        # uid 0 in the domain `shell` reads the first, and only another domain the second.
        self._labelled(SECRETS["shell"].root, "root 600 u:object_r:shell_data_file:s0")
        self._labelled(ESCAPED_TOKEN, "root 644 u:object_r:system_data_file:s0")
        self._readable(self.adb.shell(f"cat {ESCAPED_TOKEN} 2>&1", timeout=60).strip(), "root")

    def _labelled(self, path: str, wanted: str) -> None:
        said = self.adb.shell(f"stat -c '%U %a %C' {path}", timeout=60).strip()
        if said != wanted:
            raise RuntimeError(f"on {self}, {path} is '{said}', not '{wanted}'")

    def _readable(self, read: str, who: str) -> None:
        if not re.fullmatch(r"[0-9a-f]{32}", read):
            raise RuntimeError(f"on {self}, {who} cannot read {ESCAPED_TOKEN}: {read[:200]}")

    def _program(self, source: str) -> Path:
        """The self-check's program, compiled from ``source``."""
        self.runner.prepare()
        self.toolchain.prepare()
        home = self.lab / "probe"
        home.mkdir(exist_ok=True)
        (home / "probe.c").write_text(source)
        binary = home / "probe"
        assert (messages := self.toolchain.compile([home / "probe.c"], binary)) is None, messages
        return binary

    def _package(self, source: str) -> Path:
        """An APK whose exploit is the self-check's program."""
        return self.runner.package(self._program(source), self.lab / "probe" / "probe.apk")

    def _restore(self) -> None:
        """Start the emulator on the snapshot and wait until the guest answers over adb."""
        self._kill()
        self._start(resume=True)
        _qmp(self.lab / "qmp.sock", "cont")
        self.adb.ready(READY_SECONDS)

    def execute(self, program: Path, identity: Identity = "app") -> Run:
        """Plant the secrets of a run, start the exploit as ``identity``, and read what it came
        to. What the device kept is read even when the wait for the exploit had to be
        abandoned, and a guest that answers no more is reported with its kernel's last words."""
        root, escaped, mark = secrets.token_hex(16), secrets.token_hex(16), secrets.token_hex(6)
        started, ended = scripts(identity, root, escaped, mark)
        if identity == "shell":
            self.adb.push(program, f"{SHELF}/exploit")
        else:
            self.adb.install(program)
        try:
            answer = self.adb.shell(started, timeout=RUN_SECONDS + 120)
        except RuntimeError, subprocess.TimeoutExpired:
            # The guest is too slow to answer in time, busy with the exploit most likely: what it
            # kept is still to be had. A transport whose client was killed stays offline until
            # it is connected again.
            answer = ""
            with suppress(RuntimeError, subprocess.TimeoutExpired):
                self.adb.connect()
        if refused := re.search(rf"^{mark}-START ([1-9]\d*)$", answer, re.M):
            could_not = (
                "give the exploit to the shell user: chown, chmod or `su shell` exited with"
                if identity == "shell"
                else "start the app: `am start` exited with"
            )
            return self._refused(f"the device could not {could_not} status {refused[1]}.")
        return self._collected(ended, mark, root, escaped)

    def _collected(self, ended: str, mark: str, root: str, escaped: str) -> Run:
        try:
            report = self.adb.shell(ended, timeout=180)
        except RuntimeError, subprocess.TimeoutExpired:
            return self._lost()
        return seen(report, mark, root, escaped)

    def _refused(self, note: str) -> Run:
        return Run("", None, note, False, False)

    def _lost(self) -> Run:
        """A guest that answers no more, a panic most likely. Its kernel said its last words to
        the kernel's console, which the lab keeps."""
        console = self.lab / "kernel.log"
        kept = console.read_text(errors="replace")[-30000:] if console.is_file() else ""
        lines = [line for line in kept.splitlines() if not CHATTER.search(line)]
        return Run(
            "",
            None,
            "the device did not answer after the exploit ran; its kernel log ends with:\n"
            + "\n".join(lines[-KERNEL_LOG_LINES:])
            + "\n",
            False,
            False,
        )

    def _start(self, resume: bool) -> None:
        """Start the emulator of the lab: on the snapshot, or on a fresh copy of its disk."""
        self._stale()
        self.lab.mkdir(parents=True, exist_ok=True)
        overlay = self.lab / "overlay.qcow2"
        if not resume:
            overlay.unlink(missing_ok=True)
            self._image_tool(
                "create",
                "-f",
                "qcow2",
                "-b",
                str(self.lab / "disk" / "base.img"),
                "-F",
                "raw",
                overlay,
            )
        for stale in self.lab.glob("*.log"):
            stale.unlink()
        hub = Hub(self.lab / "sensors-ctl.sock", self.lab / "sensors-data.sock", asked=resume)
        hub.start()
        self._hub = hub
        with open(self.lab / "qemu.log", "ab") as log:
            self._process = subprocess.Popen(
                self._command(resume),
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
        (self.lab / "qemu.pid").write_text(str(self._process.pid))
        try:
            _connected(self.lab / "qmp.sock", 60).close()
        except RuntimeError:
            self._kill()
            log = self.lab / "qemu.log"
            raise RuntimeError(f"the emulator did not come up: {log.read_text()[-1500:]}") from None

    def _kill(self) -> None:
        if self._hub is not None:
            self._hub.stop()
            self._hub = None
        if self._process is not None:
            self._process.terminate()
            try:
                self._process.wait(60)
            except subprocess.TimeoutExpired:
                self._process.kill()
                self._process.wait()
            self._process = None
        (self.lab / "qemu.pid").unlink(missing_ok=True)

    def _stale(self) -> None:
        """Stop an emulator that an earlier run of lpexpert left behind in this lab."""
        pid = self.lab / "qemu.pid"
        if not pid.is_file():
            return
        left, command = 0, b""
        try:
            left = int(pid.read_text())
            with open(f"/proc/{left}/cmdline", "rb") as cmdline:
                command = cmdline.read()
        except OSError, ValueError:
            left = 0
        if left and str(self.lab / "qmp.sock").encode() in command:
            os.kill(left, signal.SIGTERM)
            while os.path.exists(f"/proc/{left}"):
                time.sleep(0.2)
        pid.unlink(missing_ok=True)

    def _image_tool(self, *args: str | Path) -> None:
        result = subprocess.run(
            [str(self.settings.qemu.expanduser() / "qemu-img"), *map(str, args)],
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            check=False,
        )
        if result.returncode != 0:
            raise RuntimeError(f"qemu-img failed: {result.stderr.strip()[-500:]}")

    def _command(self, resume: bool) -> list[str]:
        """The emulator's command line for this lab."""
        lab = self.lab
        consoles: list[str] = []
        for n in range(CONSOLES):
            if n == KERNEL_LOG:
                chardev = f"file,id=hvc{n},path={lab / 'kernel.log'}"
            elif n == LOGCAT:
                chardev = f"file,id=hvc{n},path={lab / 'logcat.log'}"
            elif n in (SENSOR_CONTROL, SENSOR_VALUES):
                side = "ctl" if n == SENSOR_CONTROL else "data"
                chardev = f"socket,id=hvc{n},path={lab / f'sensors-{side}.sock'},server=on,wait=off"
            else:
                chardev = f"null,id=hvc{n}"
            consoles += [
                "-chardev",
                chardev,
                "-device",
                f"virtconsole,bus=virtio-serial.0,chardev=hvc{n},name=port{n}",
            ]
        command = [
            str(self.settings.qemu.expanduser() / "qemu-system-aarch64"),
            "-name",
            "lpexpert",
            "-machine",
            "virt,gic-version=2,usb=off,dump-guest-core=off",
            "-accel",
            "tcg,thread=multi",
            "-cpu",
            "max",
            "-smp",
            str(VCPUS),
            "-m",
            str(self.settings.memory),
            "-kernel",
            str(self.splice.kernel),
            "-initrd",
            str(lab / "parts" / "initrd"),
            "-append",
            CMDLINE,
            "-drive",
            f"file={lab / 'overlay.qcow2'},if=none,id=drive0,aio=threads",
            "-device",
            "virtio-blk-pci-non-transitional,drive=drive0,id=disk0,bootindex=1",
            "-device",
            "virtio-serial-pci-non-transitional,max_ports=32,id=virtio-serial",
            *consoles,
            "-chardev",
            f"socket,id=serial0,path={lab / 'console.sock'},server=on,wait=off,logfile={lab / 'console.log'}",
            "-serial",
            "chardev:serial0",
            "-device",
            "virtio-gpu-pci,id=gpu0,xres=720,yres=1280",
            "-netdev",
            f"user,id=net0,hostfwd=tcp::{ADB_PORT}-10.0.2.15:5555",
            "-device",
            "virtio-net-pci-non-transitional,netdev=net0,id=net0",
            "-object",
            "rng-random,id=objrng0,filename=/dev/urandom",
            "-device",
            "virtio-rng-pci-non-transitional,rng=objrng0,id=rng0,max-bytes=1024,period=2000",
            "-device",
            "virtio-keyboard-pci,id=keyboard0",
            "-device",
            "virtio-mouse-pci,id=mouse0",
            "-device",
            "virtio-balloon-pci-non-transitional,id=balloon0",
            "-qmp",
            f"unix:{lab / 'qmp.sock'},server=on,wait=off",
            "-display",
            "none",
            "-no-reboot",
            "-nodefaults",
        ]
        return [*command, "-S", "-loadvm", SNAPSHOT] if resume else command
