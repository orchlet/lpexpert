import os
import re
import subprocess
import socket
import sys
import tempfile
import threading
import time
import unittest
from collections.abc import Callable
from pathlib import Path
from unittest.mock import patch

from lpexpert import btf
from lpexpert.device import ESCAPED_TOKEN, ROOT_TOKEN, SHELF, Identity, Run, SECRETS
from lpexpert.cuttlefish import Image
from lpexpert.qemu import (
    TIME_CHECK,
    ADB_PORT,
    CHATTER,
    READY,
    SHELL_RUN,
    UNSESSION,
    Adb,
    Console,
    DeviceSettings,
    QemuDevice,
    oldest,
    probe,
    scripts,
    seen,
)
from lpexpert.runner import Runner
from lpexpert.splice import Splice
from lpexpert.toolchain import Toolchain
from orchlet.checkpoints import fingerprint
from test_btf import kernel

MARK = "a1b2c3d4e5f6"
MARKED = re.compile(rb'echo "(LPX\d{5})""(\d{4}END)"\$\?')


def guest(sock: socket.socket, *answers: bytes | None) -> None:
    """Stand in for the console: answer each command with the next of ``answers``, the echo of
    the command and what it printed, and then the prompt, the echo of the command that asks
    for the status, and the status itself. None answers nothing, as when a kernel message
    cuts the answer before its end."""

    def serve() -> None:
        for answer in answers:
            seen = b""
            while not (found := MARKED.search(seen)):
                data = sock.recv(65536)
                assert data, "the console was closed before its command came"
                seen += data
            if answer is None:
                continue
            asked = found[1].decode() + found[2].decode()
            sock.sendall(
                answer + f'console:/ # echo "{asked[:8]}""{asked[8:]}"$?\n{asked}0\n'.encode()
            )

    threading.Thread(target=serve, daemon=True).start()


def report(mark: str, status: str, output: str, log: str) -> str:
    """What the run's script prints, from its first line to its last."""
    return f"{mark}-STATUS\n{status}\n{mark}-OUTPUT\n{output}\n{mark}-LOG\n{log}{mark}-END\n"


class ConsoleTests(unittest.TestCase):
    def console(self, *answers: bytes | None) -> Console:
        ours, theirs = socket.socketpair()
        self.addCleanup(ours.close)
        self.addCleanup(theirs.close)
        console = object.__new__(Console)
        console.sock = ours
        ours.settimeout(1.0)
        guest(theirs, *answers)
        return console

    def test_a_command_comes_back_with_its_output_and_its_status(self):
        console = self.console(b"getprop sys.boot_completed\n1\n")
        self.assertEqual(console.run("getprop sys.boot_completed", seconds=5), ("0", "1"))

    def test_an_answer_that_never_comes_sends_the_command_again(self):
        console = self.console(None, b"getprop sys.boot_completed\n1\n")
        self.assertEqual(console.run("getprop sys.boot_completed", seconds=1), ("0", "1"))

    def test_no_marker_in_time_is_an_error(self):
        console = self.console()
        with self.assertRaises(RuntimeError):
            console.run("true", seconds=1)


class ProbeTests(unittest.TestCase):
    def test_the_probe_of_each_user_is_c_that_compiles_and_names_both_secrets(self):
        for identity in ("app", "shell"):
            with self.subTest(identity=identity):
                source = probe(SECRETS[identity].root)
                built = subprocess.run(
                    ["cc", "-Wall", "-fsyntax-only", "-x", "c", "-"], input=source, text=True
                )
                self.assertEqual(built.returncode, 0, built.stderr)
                root = SECRETS[identity].root
                self.assertEqual((root in source, ESCAPED_TOKEN in source), (True, True))
                self.assertNotIn("@", source)


class ReportTests(unittest.TestCase):
    def test_what_the_guest_printed_about_a_run_is_what_the_run_came_to(self):
        text = report(
            MARK,
            "12-02 06:22:29.416  4935  4958 I LPEX    : exit 7",
            "uid=10124\nhello\n",
            "[   10.000000] the kernel said\n[   11.000000] it is over\n",
        )
        self.assertEqual(
            seen(text, MARK, "root-secret", "escaped-secret"),
            Run(
                "uid=10124\nhello\n",
                7,
                "[   10.000000] the kernel said\n[   11.000000] it is over\n",
                False,
                False,
            ),
        )

    def test_a_secret_in_the_output_is_what_the_run_proved(self):
        text = report(MARK, "I LPEX    : exit 159", "uid=0\nroot-secret\nescaped-secret\n", "")
        self.assertEqual(
            seen(text, MARK, "root-secret", "escaped-secret"),
            Run("uid=0\nroot-secret\nescaped-secret\n", 159, "", True, True),
        )

    def test_an_exploit_that_did_not_end_has_no_status(self):
        text = report(MARK, "", "", "the log\n")
        self.assertEqual(seen(text, MARK, "r", "e").status, None)

    def test_the_kernel_log_of_a_run_is_the_kernel_s_and_not_the_chatter(self):
        # The guest cuts the log with the line of the second script that starts with dmesg;
        # here that line runs on a file.
        _, script = scripts("app", "r", "e", MARK)
        cutting = next(line for line in script.splitlines() if line.startswith("dmesg | "))
        noise = [
            "servicemanager: Caller(pid=1) Tried to start",
            "init: Control message:Processed",
            "init: service 'dmesgd' requested start",
            "logd: logdr: UID=1002 PID=5074",
            "GceEventReporter: 2",
            "init: Untracked process (pid: 5611 name: (libexploit.so) ppid: 1 pgrp: 835"
            " state: Z) received SIGKILL",
            "init: Untracked process (pid: 5611 name: (crash_dump64) ppid: 1 pgrp: 4681"
            " state: Z) exited with status 0",
        ]
        said = [
            "WARNING: CPU: 2 PID: 4922 at kernel/time/posix-cpu-timers.c:495"
            " posix_cpu_timer_del+0x140/0x160",
            'audit(1796205111.700:171): auid=4294967295 uid=1002 comm="droid.bluetooth"'
            " sig=6 res=1",
        ]
        with tempfile.TemporaryDirectory() as directory:
            log = Path(directory) / "log"
            log.write_text("\n".join([noise[5], *said, *noise[:5], noise[6], said[0]]) + "\n")
            kept = subprocess.run(
                ["sh", "-c", cutting.replace("dmesg", f"cat '{log}'")],
                capture_output=True,
                text=True,
                check=True,
            ).stdout
        self.assertEqual(kept.splitlines(), [*said, said[0]])
        # What the guest leaves out of a report, lpexpert leaves out of the files of the lab.
        for line in noise:
            self.assertIsNotNone(CHATTER.search(line), line)
        for line in said:
            self.assertIsNone(CHATTER.search(line), line)


class LabTests(unittest.TestCase):
    def test_the_lab_used_longest_ago_goes_when_one_more_than_kept_is_ready(self):
        with tempfile.TemporaryDirectory() as directory:
            lab = Path(directory) / "lab"
            for n, tag in enumerate("abcde"):
                (lab / tag).mkdir(parents=True)
                ready = lab / tag / "ready"
                ready.write_text("")
                os.utime(ready, (1000 + n, 1000 + n))
            (lab / "f").mkdir()  # one that is still booting: it has nothing to drop
            self.assertEqual([found.name for found in oldest(lab / "e", 4)], ["a", "b"])
            self.assertEqual([found.name for found in oldest(lab / "e", 5)], ["a"])
            self.assertEqual([found.name for found in oldest(lab / "e", 6)], [])
            self.assertEqual([found.name for found in oldest(lab / "g", 3)], ["a", "b", "c"])

    def test_a_lab_that_is_built_makes_room_and_one_that_is_there_drops_no_lab(self):
        def ready(lab: Path, tag: str, used: float) -> None:
            (lab / tag).mkdir(parents=True, exist_ok=True)
            mark = lab / tag / READY
            mark.write_text("")
            os.utime(mark, (used, used))

        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        lab = Path(temporary.name) / "lab"

        def device(tag: str) -> QemuDevice:
            splice = Splice(
                Image(lab.parent / "cuttlefish", 1),
                tag,
                1,
                lab.parent / "gki",
                lab.parent / "splice",
            )
            return QemuDevice(
                DeviceSettings(labs=3),
                splice,
                lab,
                Runner(lab.parent / "runner"),
                Toolchain(lab.parent / "toolchain"),
            )

        def built(device: QemuDevice) -> None:
            ready(lab, device.splice.tag, 4000)

        with (
            patch("lpexpert.qemu.Splice.build"),
            patch.object(QemuDevice, "_cold", built),
            patch.object(QemuDevice, "_restore"),
            patch.object(QemuDevice, "check_time"),
        ):
            for n, tag in enumerate("abc"):
                ready(lab, tag, 1000 + n)
            # The lab of the release is there: it is used again, and every lab stays.
            device("c").boot()
            self.assertEqual(sorted(found.name for found in lab.iterdir()), ["a", "b", "c"])
            # One more is built: the lab used longest ago makes room for it.
            device("d").boot()
            self.assertEqual(sorted(found.name for found in lab.iterdir()), ["b", "c", "d"])

    def test_a_lab_checks_the_time_of_its_guest_once_for_each_emulator(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        home = Path(temporary.name)
        emulator = home / "qemu" / "qemu-system-aarch64"
        emulator.parent.mkdir()
        emulator.write_text("the first emulator\n")

        def device() -> QemuDevice:
            return QemuDevice(
                DeviceSettings(labs=3, qemu=home / "qemu"),
                Splice(Image(home / "cuttlefish", 1), "a", 1, home / "gki", home / "splice"),
                home / "lab",
                Runner(home / "runner"),
                Toolchain(home / "toolchain"),
            )

        def built(device: QemuDevice) -> None:
            device.lab.mkdir(parents=True)
            (device.lab / READY).write_text("")

        with (
            patch("lpexpert.qemu.Splice.build"),
            patch.object(QemuDevice, "_cold", built),
            patch.object(QemuDevice, "_restore"),
            patch.object(QemuDevice, "check_time") as checked,
        ):
            device().boot()
            device().boot()
            checked.assert_called_once()
            emulator.write_text("another emulator\n")
            device().boot()
            self.assertEqual(checked.call_count, 2, "another emulator is checked too")


class AdbTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def test_the_guest_is_not_on_a_port_an_adb_server_scans(self):
        self.assertNotIn(ADB_PORT, range(5555, 5586, 2))
        self.assertEqual(ADB_PORT, 4545)

    def adb(self, *behaviour: str) -> Adb:
        """adb as a script: the first word of each line of its log says what it answered."""
        log = self.root / "adb.log"
        script = self.root / "adb"
        script.write_text(
            f"#!{sys.executable}\n"
            "import pathlib, sys\n"
            f"pathlib.Path({str(log)!r}).open('a').write(' '.join(sys.argv[1:]) + '\\n')\n"
            + "\n".join(behaviour)
            + "\n"
        )
        script.chmod(0o755)
        environ = patch.dict(os.environ, {"PATH": f"{self.root}{os.pathsep}{os.defpath}"})
        environ.start()
        self.addCleanup(environ.stop)
        return Adb()

    def test_the_guest_is_connected_though_adb_has_no_entry_of_it_yet(self):
        # adb answers a disconnect of what it is not connected to with an error.
        adb = self.adb(
            "if 'disconnect' in sys.argv: sys.exit('error: no such device')",
            "print('connected to ' + sys.argv[-1])",
        )
        adb.connect()
        self.assertEqual(
            (self.root / "adb.log").read_text().splitlines(),
            ["-P 5038 disconnect localhost:4545", "-P 5038 connect localhost:4545"],
        )

    def test_waiting_for_a_guest_that_never_comes_says_what_adb_answered(self):
        adb = self.adb("print(\"failed to connect to 'localhost:4545': timed out\")")
        with self.assertRaises(RuntimeError) as waiting:
            adb.ready(1)
        self.assertIn("failed to connect to 'localhost:4545': timed out", str(waiting.exception))


class Guest(Adb):
    """Stands in for adb and the guest behind it: from the scripts the device sends it takes
    the secrets and the marker, and answers the way the scripts print their report."""

    def __init__(self, prints: Callable[[str, str], str] = lambda root, escaped: "") -> None:
        super().__init__()
        self.prints = prints
        self.installed: list[Path] = []
        self.pushed: list[tuple[Path, str]] = []
        self.secrets: list[tuple[str, str]] = []
        self.scripts: list[str] = []
        self.answered = 0  # how adbd was left: as root or as the shell user

    def install(self, apk: Path) -> None:
        self.installed.append(apk)

    def push(self, program: Path, where: str) -> None:
        self.pushed.append((program, where))

    def root(self) -> None:
        self.answered += 1

    def unroot(self) -> None:
        self.answered -= 1

    def ready(self, seconds: int) -> None:
        pass

    @staticmethod
    def mark(script: str) -> str:
        found = re.search(r"echo (\w+)-(STATUS|START)\b", script)
        assert found is not None, "the script does not say where its report starts"
        return found[1]

    def started(self, script: str) -> str:
        """Answer the script that starts a run as a guest that started the app."""
        self.scripts.append(script)
        secrets = re.findall(r"printf '%s' '([0-9a-f]{32})'", script)
        self.secrets.append((secrets[0], secrets[1]))
        return f"{self.mark(script)}-START 0\n"

    def shell(self, script: str, timeout: int) -> str:
        if "PLANT-FAILED" in script:
            return self.started(script)
        self.scripts.append(script)
        return report(
            self.mark(script),
            "12-02 06:22:29.416  4935  4958  I LPEX    : exit 7",
            self.prints(*self.secrets[-1]),
            "[    1.000000] a kernel line\n",
        )


def plugged(guest: Adb, lab: Path) -> QemuDevice:
    """A device of which only the guest is there: nothing of it gets started."""
    made = object.__new__(QemuDevice)
    made.adb = guest
    made.lab = lab
    return made


class ExecuteTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.lab = Path(temporary.name)
        self.apk = self.lab / "exploit.apk"
        self.apk.write_bytes(b"apk")

    def test_a_run_installs_the_apk_and_comes_back_with_what_the_exploit_printed(self):
        guest = Guest(lambda root, escaped: f"uid=0\n{root}\n")
        run = plugged(guest, self.lab).execute(self.apk)
        self.assertEqual(guest.installed, [self.apk])
        self.assertEqual(
            run,
            Run(
                f"uid=0\n{guest.secrets[0][0]}\n",
                7,
                "[    1.000000] a kernel line\n",
                True,
                False,
            ),
        )
        start, collect = guest.scripts
        for path in (ROOT_TOKEN, ESCAPED_TOKEN):
            self.assertIn(path, start)
        for secret in guest.secrets[0]:
            self.assertNotIn(secret, collect)

    def test_a_run_as_the_shell_user_hands_it_the_exploit_and_reads_what_it_printed(self):
        program = self.lab / "exploit"
        guest = Guest(lambda root, escaped: f"uid=0\n{root}\n")
        run = plugged(guest, self.lab).execute(program, "shell")
        self.assertEqual(
            run,
            Run(
                f"uid=0\n{guest.secrets[0][0]}\n",
                7,
                "[    1.000000] a kernel line\n",
                True,
                False,
            ),
        )
        self.assertEqual(guest.pushed, [(program, f"{SHELF}/exploit")])
        start, collect = guest.scripts
        self.assertEqual((guest.installed, guest.answered), ([], 0))
        self.assertIn(f"chown 2000:2000 {SHELF}/exploit && chmod 755 {SHELF}/exploit", start)
        self.assertIn(SECRETS["shell"].root, start)
        # One command of root's hands the run to the shell user: adbd does not change user.
        self.assertIn(f"su shell runcon u:r:shell:s0 sh {SHELF}/run.sh < /dev/null\n", start)
        self.assertIn(f"cd {SHELF}\nrm -f session status\n", start)
        self.assertIn(f"{SHELF}/session", collect)
        self.assertNotIn("Uid:", collect)

    def test_a_device_that_cannot_hand_the_exploit_to_the_shell_user_says_so(self):
        class NoSu(Guest):
            def shell(self, script: str, timeout: int) -> str:
                return super().shell(script, timeout).replace("-START 0", "-START 1")

        run = plugged(NoSu(), self.lab).execute(self.lab / "exploit", "shell")
        self.assertEqual(
            run.kernel,
            "the device could not give the exploit to the shell user: chown, chmod or `su shell`"
            " exited with status 1.",
        )

    def test_every_run_is_judged_on_secrets_of_its_own(self):
        guest = Guest(lambda root, escaped: f"{root}\n{escaped}\n")
        device = plugged(guest, self.lab)
        self.assertEqual(
            (device.execute(self.apk).root, device.execute(self.apk).escaped), (True, True)
        )
        self.assertNotEqual(guest.secrets[0], guest.secrets[1])
        self.assertNotEqual(guest.secrets[0][0], guest.secrets[0][1])

    def test_no_secret_in_the_output_proves_nothing(self):
        run = plugged(Guest(lambda root, escaped: "uid=10124\n"), self.lab).execute(self.apk)
        self.assertEqual((run.root, run.escaped, run.output), (False, False, "uid=10124\n"))

    def test_a_wait_that_is_given_up_still_reads_what_the_device_kept(self):
        class Slow(Guest):
            """A guest that does not answer the wait for the exploit in time."""

            connected = 0

            def shell(self, script: str, timeout: int) -> str:
                if "PLANT-FAILED" in script:
                    self.started(script)
                    raise subprocess.TimeoutExpired("adb", timeout)
                return super().shell(script, timeout)

            def connect(self) -> None:
                self.connected += 1

        guest = Slow(lambda root, escaped: f"half a line of output and {root}\n")
        run = plugged(guest, self.lab).execute(self.apk)
        self.assertEqual((run.status, run.root), (7, True))
        self.assertEqual(guest.connected, 1)

    def test_an_app_that_the_device_cannot_start_is_said_so(self):
        class Refused(Guest):
            def shell(self, script: str, timeout: int) -> str:
                answer = super().shell(script, timeout)
                return answer.replace("-START 0", "-START 1")

        guest = Refused()
        run = plugged(guest, self.lab).execute(self.apk)
        self.assertEqual(
            (run.output, run.status, run.kernel),
            ("", None, "the device could not start the app: `am start` exited with status 1."),
        )
        self.assertEqual(len(guest.scripts), 1)

    def test_a_device_that_answers_no_more_is_reported_with_its_kernel_log(self):
        class Gone(Adb):
            def shell(self, script: str, timeout: int) -> str:
                raise RuntimeError("adb failed: connection reset")

            def install(self, apk: Path) -> None:
                pass

            def connect(self) -> None:
                pass

        (self.lab / "kernel.log").write_text(
            "[  100.1] init: service 'ot-daemon' requested start\n"
            "[  100.2] servicemanager: Caller(pid=1) Tried to start\n"
            "before\n[  100.3] Unable to handle kernel paging request\n"
            "[  100.9] Kernel panic - not syncing\n"
        )
        run = plugged(Gone(), self.lab).execute(self.apk)
        self.assertEqual((run.output, run.status, run.root, run.escaped), ("", None, False, False))
        self.assertIn("the device did not answer after the exploit ran", run.kernel)
        self.assertIn("Kernel panic - not syncing", run.kernel)
        self.assertIn("Unable to handle kernel paging request", run.kernel)
        self.assertNotIn("servicemanager", run.kernel)
        self.assertNotIn("ot-daemon", run.kernel)


class ShellRunTests(unittest.TestCase):
    """The scripts of a run as the shell user, run by a shell of this host as the guest's runs
    them. The exploit is a shell script here, and what adbd gives a command stays open until
    the script has returned."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.shelf = Path(temporary.name)

    def exploit(self, lines: str) -> None:
        program = self.shelf / "exploit"
        program.write_text(f"#!/bin/sh\n{lines}\n")
        program.chmod(0o755)

    def ran(self, seconds: int) -> tuple[float, str, str]:
        """How long the guest's wait took, what it noted, and what the exploit printed."""
        held = os.pipe()[0]
        self.addCleanup(os.close, held)
        started = time.monotonic()
        script = SHELL_RUN.format(seconds=seconds, shelf=self.shelf)
        subprocess.run(["sh", "-c", script], stdin=held, capture_output=True, check=False)
        took = time.monotonic() - started
        return (
            took,
            (self.shelf / "status").read_text(),
            (self.shelf / "output.txt").read_text(),
        )

    def test_a_run_ends_when_the_exploit_ends_though_it_left_a_child_behind(self):
        self.exploit('sleep 1000 &\necho "left $! behind"\ncat > /dev/null\nexit 7')
        took, noted, printed = self.ran(60)
        self.assertLess(took, 30)
        self.assertEqual(noted, "LPEX: exit 7\n")
        found = re.search(r"^left (\d+) behind$", printed, re.M)
        assert found is not None, printed
        left = int(found[1])
        bystander = subprocess.Popen(["sleep", "1000"])
        self.addCleanup(bystander.kill)
        self.assertTrue(Path(f"/proc/{left}").exists())

        subprocess.run(["sh", "-c", UNSESSION.format(shelf=self.shelf)], check=False)

        for _ in range(50):  # a killed orphan stays until the one that took it in reaps it
            if not Path(f"/proc/{left}").exists():
                break
            time.sleep(0.1)
        self.assertFalse(Path(f"/proc/{left}").exists())
        self.assertIsNone(bystander.poll())

    def test_a_run_stops_an_exploit_that_does_not_end(self):
        self.exploit("sleep 1000")
        took, noted, _ = self.ran(3)
        self.assertGreaterEqual(took, 3)
        self.assertLess(took, 15)
        self.assertRegex(noted, r"LPEX: exit (?!0\n)\d+\n")


class Oracle(Adb):
    """adb to a guest on which the secrets are as they should be, or as ``wrong`` says:
    `app-root` or `app-escaped` for one the app reads, `shell-root` or `shell-escaped` for one
    the shell user reads, `owned` for a root secret that is the app's, `shell` for an escaped
    one that the shell domain cannot read, `labelled` for a secret of the shell user's run that
    has the wrong label."""

    LEVEL = "s0:c124,c256,c512,c768"
    ESCAPED = {
        "app": f"u0_a124 644 u:object_r:trace_data_file:{LEVEL}",
        "shell": "root 644 u:object_r:system_data_file:s0",
    }

    def __init__(self, *wrong: str) -> None:
        super().__init__()
        self.wrong = wrong
        self.rooted = True
        self.planted = ("f" * 32, "e" * 32)
        self.pushed: list[Path] = []
        self.of: Identity = "app"  # whose run was started last

    def install(self, apk: Path) -> None:
        pass

    def push(self, program: Path, where: str) -> None:
        self.pushed.append(program)

    def root(self) -> None:
        self.rooted = True

    def unroot(self) -> None:
        self.rooted = False

    def ready(self, seconds: int) -> None:
        pass

    def shell(self, script: str, timeout: int) -> str:
        if "PLANT-FAILED" in script:  # the script that starts a run, which plants the secrets
            self.planted = re.findall(r"printf '%s' '([0-9a-f]{32})'", script)
            self.of = "shell" if script.startswith("U=0") else "app"
            return f"{Guest.mark(script)}-START 0\n"
        if script.startswith(f"cd {SHELF}"):  # the shell user runs the exploit
            return ""
        if mark := re.search(r"^echo (\w+)-STATUS$", script, re.M):  # the one that collects it
            root, escaped = self.planted
            who = self.of
            what = [
                f"domain: u:r:untrusted_app_34:{self.LEVEL}"
                if who == "app"
                else "domain: u:r:shell:s0",
                f"{SECRETS[who].root}: {root if f'{who}-root' in self.wrong else 'unreadable'}",
                f"{ESCAPED_TOKEN}: {escaped if f'{who}-escaped' in self.wrong else 'unreadable'}",
            ]
            return report(mark[1], "LPEX: exit 0", "\n".join(what) + "\n", "")
        if script.startswith("stat "):
            if ESCAPED_TOKEN in script:
                if "labelled" in self.wrong:
                    said = "root 644 u:object_r:shell_data_file:s0"
                else:
                    said = self.ESCAPED[self.of]
            elif SECRETS["shell"].root in script:
                said = "root 600 u:object_r:shell_data_file:s0"
            else:
                owner = "u0_a124" if "owned" in self.wrong else "root"
                said = f"{owner} 600 u:object_r:app_data_file:{self.LEVEL}"
            return said + "\n"
        assert script.startswith("cat "), script
        if "shell" in self.wrong:
            return f"cat: {ESCAPED_TOKEN}: Permission denied\n"
        return "0" * 32 + "\n"


class Checked(QemuDevice):
    """A device of which only what the self-check touches is there."""

    def __init__(self, guest: Adb, lab: Path) -> None:
        self.adb = guest
        self.lab = lab

    def describe(self) -> str:
        return "a device"

    def _program(self, source: str) -> Path:
        return self.lab / "probe"

    def _package(self, source: str) -> Path:
        return self.lab / "probe.apk"


class CheckTests(unittest.TestCase):
    def test_a_device_on_which_the_secrets_are_what_they_should_be_passes(self):
        oracle = Oracle()
        Checked(oracle, Path("/nowhere")).check()
        self.assertTrue(oracle.rooted, "adbd is root again for the runs")
        self.assertEqual(len(oracle.pushed), 1, "the shell user's probe is pushed once")

    def test_a_device_on_which_the_app_reads_a_secret_is_refused(self):
        for wrong in ("app-root", "app-escaped", "shell-root", "shell-escaped"):
            with self.subTest(wrong=wrong), self.assertRaises(RuntimeError):
                Checked(Oracle(wrong), Path("/nowhere")).check()

    def test_a_device_whose_root_secret_is_not_roots_is_refused(self):
        with self.assertRaises(RuntimeError):
            Checked(Oracle("owned"), Path("/nowhere")).check()

    def test_a_device_on_which_the_secrets_of_the_shell_user_are_not_what_they_should_be_is_refused(
        self,
    ):
        with self.assertRaises(RuntimeError):
            Checked(Oracle("labelled"), Path("/nowhere")).check()

    def test_a_device_on_which_no_other_domain_reads_the_escaped_secret_is_refused(self):
        with self.assertRaises(RuntimeError):
            Checked(Oracle("shell"), Path("/nowhere")).check()


class Clock(Adb):
    """adb to a guest on which clockstress ends with ``last``: its summary of what it found, or
    None where it printed none, on a guest too slow or too broken to come to an end."""

    def __init__(self, last: str | None) -> None:
        super().__init__()
        self.last = last
        self.pushed: list[tuple[Path, str]] = []
        self.asked: list[tuple[str, int]] = []

    def push(self, program: Path, where: str) -> None:
        self.pushed.append((program, where))

    def shell(self, script: str, timeout: int) -> str:
        self.asked.append((script, timeout))
        said = "clockstress: the counter gains 1000.010 ticks a us\n"
        if self.last is None:
            return said
        if "7 violations" in self.last:
            said += "VIOLATED: the counter went backwards on one cpu by 16 ns\n"
            said += "VIOLATED: the counter went backwards on one cpu by 32 ns\n"
        return said + self.last + "\n"


def ended(seconds: float, violations: int = 0) -> str:
    return f"clockstress: {violations} violations; {seconds:.2f} s went by the clock"


class TimeCheckTests(unittest.TestCase):
    def checked(self, clock: Clock) -> None:
        """Check the time of a guest on whose emulator TIME_CHECK and 5 s went by on the host."""
        with patch("lpexpert.qemu.time.monotonic", side_effect=[1000.0, 1000.0 + TIME_CHECK + 5]):
            Checked(clock, Path("/nowhere")).check_time()

    def test_a_device_on_which_the_guest_keeps_its_time_passes(self):
        clock = Clock(ended(TIME_CHECK + 0.01))
        self.checked(clock)
        self.assertEqual(
            (clock.pushed, clock.asked),
            (
                [(Path("/nowhere/probe"), f"{SHELF}/clockstress")],
                [(f"{SHELF}/clockstress {TIME_CHECK}", TIME_CHECK + 300)],
            ),
        )

    def test_a_device_on_which_the_time_of_the_guest_is_not_sound_is_refused(self):
        with self.assertRaises(RuntimeError) as refused:
            self.checked(Clock(ended(TIME_CHECK + 0.01, 7)))
        self.assertEqual(
            str(refused.exception),
            "the time of the guest is not sound on a device: the counter went backwards on one cpu",
        )

    def test_a_device_whose_clock_says_less_went_by_than_was_asked_is_refused(self):
        with self.assertRaises(RuntimeError) as refused:
            self.checked(Clock(ended(TIME_CHECK - 0.5)))
        self.assertIn(f"did not run for {TIME_CHECK} s", str(refused.exception))

    def test_a_device_whose_clock_ran_ahead_of_the_host_is_refused(self):
        with self.assertRaises(RuntimeError) as refused:
            self.checked(Clock(ended(TIME_CHECK + 60)))
        self.assertIn(f"did not run for {TIME_CHECK} s", str(refused.exception))

    def test_a_device_on_which_the_check_of_the_time_never_ended_is_refused(self):
        with self.assertRaises(RuntimeError) as refused:
            self.checked(Clock(None))
        self.assertIn(f"did not run for {TIME_CHECK} s", str(refused.exception))


class FingerprintTests(unittest.TestCase):
    def device(self, tag: str) -> QemuDevice:
        image = Image(Path("/nowhere"), 1)
        splice = Splice(image, tag, 1, Path("/gki"), Path("/splice"))
        return QemuDevice(
            DeviceSettings(),
            splice,
            Path("/lab"),
            Runner(Path("/runner")),
            Toolchain(Path("/toolchain")),
        )

    def test_orchlet_can_tell_a_device_from_another_though_one_holds_a_lock(self):
        self.assertEqual(fingerprint(self.device("b1_r1")), fingerprint(self.device("b1_r1")))
        self.assertNotEqual(fingerprint(self.device("b1_r1")), fingerprint(self.device("b1_r2")))


class TypesTests(unittest.TestCase):
    def test_the_types_of_the_kernel_are_listed_in_the_lab_from_its_image(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            splice = Splice(
                Image(root / "cuttlefish", 1), "b1_r1", 1, root / "gki", root / "splice"
            )
            splice.kernel.parent.mkdir(parents=True)
            # A kernel image starts as every EFI application does.
            splice.kernel.write_bytes(b"MZ" + kernel().bytes())
            device = QemuDevice(
                DeviceSettings(),
                splice,
                root / "lab",
                Runner(root / "runner"),
                Toolchain(root / "toolchain"),
            )
            device.lab.mkdir(parents=True)
            listed = device.types()
            self.assertEqual(listed, root / "lab" / "b1_r1" / "types.h")
            self.assertEqual(listed.read_text(), btf.listing(kernel().bytes()))


if __name__ == "__main__":
    unittest.main()
