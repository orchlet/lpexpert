"""The queue of tasks, the daemon that runs them one at a time, and what the command that
handed them in sees of them."""

import contextlib
import io
import os
import re
import signal
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import unittest
from collections.abc import Callable
from datetime import datetime, time as of_day, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from pydantic import ValidationError

from lpexpert import cli
from lpexpert.daemon import (
    DONE,
    EXPLOIT,
    FAILED,
    LIFE,
    LOG,
    RUNNING,
    RUNNER,
    STOPPED,
    WAITING,
    Daemon,
    DaemonError,
    DaemonSettings,
    Lock,
    Quiet,
    Task,
    Tasks,
    command,
    ensure,
    follow,
    lives,
    perform,
    runner,
)
from lpexpert.store import Store

UTC8 = timezone(timedelta(hours=8))
AFTERNOON = Quiet(of_day(14, 0, tzinfo=UTC8), of_day(18, 0, tzinfo=UTC8))
NIGHT = Quiet(of_day(22, 0, tzinfo=UTC8), of_day(6, 0, tzinfo=UTC8))


def at(hour: int, minute: int = 0, day: int = 9) -> datetime:
    """A moment of December 2026 where the quiet hours of the tests are kept."""
    return datetime(2026, 12, day, hour, minute, tzinfo=UTC8)


def waited(for_: Callable[[], bool], seconds: float = 10.0) -> bool:
    """Whether ``for_`` came true within ``seconds``, looked at every 20 ms."""
    end = time.monotonic() + seconds
    while not for_():
        if time.monotonic() > end:
            return False
        time.sleep(0.02)
    return True


def holding(where: Path, name: str) -> int | None:
    """The process, other than this one, that has ``where/name`` open, where there is one."""
    for process in Path("/proc").iterdir():
        if not process.name.isdigit() or int(process.name) == os.getpid():
            continue
        try:
            for opened in (process / "fd").iterdir():
                if os.readlink(opened) == str(where / name):
                    return int(process.name)
        except OSError:
            continue
    return None


class Running:
    """Stands in for the process of a task. It ends once the daemon has looked at it ``looks``
    times, and when it is interrupted; what it does of its end is the task's own. ``says`` is
    how it ends its task, or nothing, as one that was interrupted says nothing."""

    def __init__(
        self,
        tasks: Tasks,
        id: int,
        *,
        looks: int = 2,
        code: int = 0,
        says: str | None = DONE,
        deaf: bool = False,
    ) -> None:
        self.tasks = tasks
        self.id = id
        self.looks = looks
        self.code = code
        self.says = says
        self.deaf = deaf
        self.on_look: Callable[[Running], None] | None = None
        self.seen = 0
        self.signals: list[int] = []
        self.killed = False
        self.returncode: int | None = None

    def _end(self, code: int, says: str | None) -> None:
        self.returncode = code
        if says is not None:
            self.tasks.end(self.id, says, None if says == DONE else "it failed", code)

    def poll(self) -> int | None:
        return self.returncode

    def wait(self, timeout: float | None = None, /) -> int:
        if self.returncode is None:
            self.seen += 1
            if self.on_look is not None:
                self.on_look(self)
            if self.seen >= self.looks:
                self._end(self.code, self.says)
        if self.returncode is None:
            # What a process makes of the time it is given: it takes it.
            time.sleep(timeout or 0)
            raise subprocess.TimeoutExpired("the process of a task", timeout or 0.0)
        return self.returncode

    def send_signal(self, sig: int, /) -> None:
        self.signals.append(sig)
        if not self.deaf:
            self._end(130, None)

    def kill(self) -> None:
        self.killed = True
        self._end(-9, None)


class Starter:
    """Stands in for what starts the process of a task: one ``Running`` for each, as ``make``
    makes it, never while another lives. With a clock, it says when each was started."""

    def __init__(self, make: Callable[[Task], Running], clock: Clock | None = None) -> None:
        self.make = make
        self.clock = clock
        self.started: list[tuple[Task, Running]] = []
        self.taken: list[tuple[int, datetime]] = []

    def __call__(self, task: Task) -> Running:
        assert all(running.poll() is not None for _, running in self.started), "two at once"
        running = self.make(task)
        self.started.append((task, running))
        if self.clock is not None:
            self.taken.append((task.id, self.clock.at))
        return running


class Clock:
    """Stands in for time: each reading of it moves it by ``step``. It fails the test after
    ``readings`` of it, so that a daemon waiting for ever is caught."""

    def __init__(
        self, start: datetime, step: timedelta = timedelta(0), readings: int = 100_000
    ) -> None:
        self.at = start
        self.step = step
        self.readings = readings

    def now(self) -> datetime:
        self.at += self.step
        self.readings -= 1
        assert self.readings > 0, "still waiting"
        return self.at


class WithQueue(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.tasks = Store(self.root / "lpexpert.db").tasks
        self.where = self.root / "daemon"
        self.where.mkdir()
        self.config = self.root / "lpexpert.toml"
        self.config.write_text("")

    def handed(self, cve: str = "CVE-2026-5", stage: str = EXPLOIT) -> int:
        task, _ = self.tasks.hand_in(stage, [cve], None, False, self.config)
        return task.id

    def taken(self) -> Task:
        """The task the daemon takes: the oldest that waits."""
        task = self.tasks.take()
        assert task is not None, "nothing waits"
        return task

    def stopped(self, id: int) -> Callable[[], None]:
        """Stop a task, as `lpexpert stop` does."""

        def stop() -> None:
            self.tasks.stop(id, "stopped")

        return stop


class QueueTests(WithQueue):
    def test_work_is_taken_oldest_first_and_ended_by_what_its_process_says(self):
        first, second = self.handed(), self.handed(cve="CVE-2026-6")
        third, _ = self.tasks.hand_in(EXPLOIT, ["CVE-2026-7"], 3, True, self.config)
        self.assertEqual((self.taken().id, self.taken().id), (first, second))
        self.assertIsNone(self.tasks.task(first).ended_at)
        # Ended from running alone: a second word on a task changes nothing.
        self.assertTrue(self.tasks.end(first, DONE))
        self.assertFalse(self.tasks.end(first, FAILED, "late", 1))
        note = "2 attempts failed; run again to retry them"
        self.assertTrue(self.tasks.end(second, FAILED, note, 1))
        done = self.tasks.task(first)
        self.assertEqual(
            (done.state, done.code, done.note, done.ended_at is None), (DONE, 0, None, False)
        )
        failed = self.tasks.task(second)
        self.assertEqual((failed.state, failed.note, failed.code), (FAILED, note, 1))
        self.assertEqual(self.taken().id, third.id)
        self.assertIsNone(self.tasks.take())
        taken = self.tasks.task(third.id)
        self.assertEqual(
            (taken.cves, taken.limit, taken.verbose, taken.started_at is None, taken.state),
            (("CVE-2026-7",), 3, True, False, RUNNING),
        )

    def test_the_same_work_is_not_handed_in_twice_while_it_waits_or_runs(self):
        task, new = self.tasks.hand_in(
            EXPLOIT, ["CVE-2026-5", "CVE-2026-6"], None, False, self.config
        )
        self.assertTrue(new)
        self.assertEqual((task.config, self.taken().id), (self.config.resolve(), task.id))
        again, new = self.tasks.hand_in(
            EXPLOIT, ["CVE-2026-5", "CVE-2026-6"], None, True, self.config
        )
        self.assertEqual((again.id, new), (task.id, False))
        # Other work is handed in, and the same work again once it ended.
        other, new = self.tasks.hand_in(
            EXPLOIT, ["CVE-2026-6", "CVE-2026-5"], None, False, self.config
        )
        self.assertTrue(new)
        self.tasks.end(task.id, DONE)
        self.tasks.take()
        self.tasks.end(other.id, DONE)
        once_more, new = self.tasks.hand_in(
            EXPLOIT, ["CVE-2026-5", "CVE-2026-6"], None, False, self.config
        )
        self.assertEqual((once_more.id, new), (task.id + 2, True))

    def test_the_same_work_under_another_configuration_is_other_work(self):
        task, new = self.tasks.hand_in(EXPLOIT, ["CVE-2026-5"], None, False, self.config)
        self.assertTrue(new)
        other_file = self.root / "another.toml"
        other_file.write_text(self.config.read_text())
        other, new = self.tasks.hand_in(EXPLOIT, ["CVE-2026-5"], None, False, other_file)
        self.assertEqual((other.id, new, other.config), (task.id + 1, True, other_file.resolve()))

    def test_a_task_is_stopped_from_waiting_or_running_alone(self):
        waiting, running = self.handed(), self.handed(cve="CVE-2026-6")
        self.tasks.take()
        self.assertTrue(self.tasks.stop(running, "stopped"))
        self.assertFalse(self.tasks.stop(running, "stopped"))
        self.assertFalse(self.tasks.pause(running))
        self.assertFalse(self.tasks.end(running, DONE))
        stopped = self.tasks.task(running)
        self.assertEqual(
            (stopped.state, stopped.note, stopped.ended_at is None), (STOPPED, "stopped", False)
        )
        self.assertEqual([task.id for task in self.tasks.unfinished()], [waiting])
        self.assertTrue(self.tasks.stop(waiting, "stopped"))
        self.assertEqual(self.tasks.unfinished(), [])
        self.assertEqual([task.id for task in self.tasks.ended(5)], [waiting, running])

    def test_a_task_sent_back_for_the_quiet_hours_is_the_first_taken_again(self):
        first, _second = self.handed(), self.handed(cve="CVE-2026-6")
        self.assertEqual(self.taken().id, first)
        self.assertTrue(self.tasks.pause(first))
        self.assertFalse(self.tasks.pause(first))
        paused = self.tasks.task(first)
        self.assertEqual((paused.state, paused.note), (WAITING, None))
        self.assertEqual(self.taken().id, first)

    def test_tasks_still_said_to_run_whose_process_is_gone_are_ended_as_failed(self):
        gone = self.handed()
        self.handed(cve="CVE-2026-6")
        self.tasks.take()
        self.assertEqual([task.id for task in self.tasks.settle()], [gone])
        task = self.tasks.task(gone)
        self.assertEqual(
            (task.state, task.code, task.note), (FAILED, 1, "its process died without a word")
        )

    def test_a_task_that_is_not_there_is_refused(self):
        with self.assertRaisesRegex(LookupError, "there is no task 1"):
            self.tasks.task(1)

    def test_what_a_task_is_called(self):
        for stage, cves, named in (
            (EXPLOIT, ["CVE-2026-5"], "the exploit of CVE-2026-5"),
            (EXPLOIT, ["CVE-2026-5", "CVE-2026-6"], "the exploit of CVE-2026-5 and CVE-2026-6"),
            (
                "analyze",
                ["CVE-2026-5", "CVE-2026-6", "CVE-2026-7"],
                "the analysis of CVE-2026-5, CVE-2026-6, CVE-2026-7",
            ),
            ("analyze", [], "the analysis of what is open"),
        ):
            with self.subTest(cves=cves):
                task = Task(
                    1,
                    Path("lpexpert.toml"),
                    stage,
                    tuple(cves),
                    None,
                    False,
                    WAITING,
                    None,
                    None,
                    None,
                    "",
                    None,
                    None,
                )
                self.assertEqual(str(task), named)


class QuietTests(unittest.TestCase):
    def test_whether_the_hours_hold_and_when_they_change(self):
        for now, holds, over in (
            (at(13, 59), False, at(14)),
            (at(14), True, at(18)),
            (at(15, 30), True, at(18)),
            (at(17, 59), True, at(18)),
            (at(18), False, at(14, day=10)),
            (at(3), False, at(14)),
        ):
            with self.subTest(now=now):
                self.assertEqual((AFTERNOON.holds(now), AFTERNOON.over(now)), (holds, over))
        # The same hours, read from a moment kept in UTC.
        self.assertTrue(AFTERNOON.holds(datetime(2026, 12, 9, 8, 30, tzinfo=timezone.utc)))

    def test_hours_over_midnight(self):
        for now, holds, over in (
            (at(21, 59), False, at(22)),
            (at(23, 30), True, at(6, day=10)),
            (at(2), True, at(6)),
            (at(5, 59), True, at(6)),
            (at(6), False, at(22)),
            (at(12), False, at(22)),
        ):
            with self.subTest(now=now):
                self.assertEqual((NIGHT.holds(now), NIGHT.over(now)), (holds, over))

    def test_the_hours_are_given_in_one_offset_and_are_not_empty(self):
        settings = DaemonSettings.model_validate({"quiet": ["14:00+08:00", "18:00+08:00"]})
        self.assertEqual(settings.hours(), AFTERNOON)
        self.assertIsNone(DaemonSettings().hours())
        for quiet in (
            ["14:00", "18:00"],
            ["14:00+08:00", "18:00+00:00"],
            ["14:00+08:00", "14:00+08:00"],
        ):
            with self.subTest(quiet=quiet), self.assertRaises(ValidationError):
                DaemonSettings.model_validate({"quiet": quiet})


HOLDING = textwrap.dedent(
    """\
    import fcntl, sys, time
    lock = open(sys.argv[1], "a")
    fcntl.flock(lock, fcntl.LOCK_EX)
    print("held", flush=True)
    time.sleep(60)
    """
)


class LockTests(unittest.TestCase):
    def test_a_lock_is_held_by_one_process_alone_and_dies_with_it(self):
        with tempfile.TemporaryDirectory() as directory:
            where = Path(directory)
            self.assertFalse(lives(where))
            child = subprocess.Popen(
                [sys.executable, "-c", HOLDING, str(where / LIFE)], stdout=subprocess.PIPE
            )
            try:
                assert child.stdout is not None
                self.assertEqual(child.stdout.readline().strip(), b"held")
                self.assertTrue(lives(where))
                lock = Lock(where / LIFE)
                self.assertFalse(lock.take())
                # Held in the body, it waits for the other process to let it go.
                entered: list[float] = []

                def hold() -> None:
                    with lock:
                        entered.append(time.monotonic())

                holder = threading.Thread(target=hold)
                holder.start()
                time.sleep(0.3)
                self.assertEqual(entered, [])
            finally:
                child.kill()
                child.wait()
            holder.join(10)
            self.assertFalse(holder.is_alive())
            self.assertFalse(lives(where))
            self.assertTrue(lock.take())
            lock.let_go()
            self.assertTrue(lock.take())


class DaemonTests(WithQueue):
    def daemon(
        self,
        starter: Starter,
        clock: Clock | None = None,
        quiet: Quiet | None = None,
        tick: float = 0.01,
        grace: float = 0.2,
    ) -> Daemon:
        (self.where / LOG).write_text("another task's output\n")
        return Daemon(
            self.tasks,
            self.where,
            quiet,
            spawn=starter,
            now=(clock or Clock(at(10))).now,
            tick=tick,
            grace=grace,
        )

    def test_tasks_run_one_at_a_time_oldest_first_and_the_daemon_exits_when_none_waits(self):
        ids = [self.handed(cve=f"CVE-2026-{number}") for number in (5, 6, 7)]
        starter = Starter(lambda task: Running(self.tasks, task.id))
        with self.assertLogs("lpexpert.daemon", level="INFO") as logged:
            self.assertEqual(self.daemon(starter).serve(), 0)
        self.assertEqual([task.id for task, _ in starter.started], ids)
        self.assertEqual([task.state for task in self.tasks.ended(3)], [DONE] * 3)
        # Where each task's output began in the log is kept with it.
        self.assertEqual([task.log for task in self.tasks.ended(3)], [22] * 3)
        self.assertFalse(lives(self.where))
        self.assertTrue(any("the daemon exits" in line for line in logged.output))

    def test_a_daemon_while_one_lives_starts_nothing(self):
        self.handed()
        starter = Starter(lambda task: Running(self.tasks, task.id))
        with Lock(self.where / LIFE):
            self.assertEqual(self.daemon(starter).serve(), 0)
        self.assertEqual(starter.started, [])
        self.assertEqual(self.tasks.task(1).state, WAITING)

    def test_a_task_stopped_while_it_runs_is_interrupted_and_the_daemon_goes_on(self):
        first, second = self.handed(), self.handed(cve="CVE-2026-6")

        def make(task: Task) -> Running:
            running = Running(self.tasks, task.id)
            if task.id == first:
                running.on_look = lambda looked: self.stopped(first)()
            return running

        starter = Starter(make)
        self.assertEqual(self.daemon(starter).serve(), 0)
        stopped = starter.started[0][1]
        self.assertEqual((stopped.signals, stopped.seen), ([signal.SIGINT], 1))
        task = self.tasks.task(first)
        self.assertEqual((task.state, task.note, task.code), (STOPPED, "stopped", None))
        self.assertEqual(self.tasks.task(second).state, DONE)

    def test_a_process_that_ignores_the_interrupt_is_killed_after_the_grace(self):
        first, second = self.handed(), self.handed(cve="CVE-2026-6")

        def make(task: Task) -> Running:
            running = Running(self.tasks, task.id, looks=1000)
            if task.id == first:
                running.deaf = True
                running.on_look = lambda looked: self.stopped(first)()
            return running

        starter = Starter(make)
        started = time.monotonic()
        self.assertEqual(self.daemon(starter, grace=0.2).serve(), 0)
        self.assertGreater(time.monotonic() - started, 0.2)
        self.assertTrue(starter.started[0][1].killed)
        self.assertEqual(self.tasks.task(first).state, STOPPED)
        self.assertEqual(self.tasks.task(second).state, DONE)

    def test_a_task_whose_process_ends_without_a_word_is_failed(self):
        id = self.handed()
        starter = Starter(lambda task: Running(self.tasks, task.id, looks=3, code=137, says=None))
        with self.assertLogs("lpexpert.daemon", level="WARNING") as logged:
            self.assertEqual(self.daemon(starter).serve(), 0)
        task = self.tasks.task(id)
        self.assertEqual(
            (task.state, task.code, task.note),
            (FAILED, 137, "its process ended with code 137 before it said how"),
        )
        self.assertTrue(any("before it said how" in line for line in logged.output))

    def test_a_daemon_told_to_stop_interrupts_its_task_and_leaves_the_rest_waiting(self):
        first, second = self.handed(), self.handed(cve="CVE-2026-6")
        daemon: Daemon

        def make(task: Task) -> Running:
            running = Running(self.tasks, task.id, looks=1000)
            running.on_look = lambda looked: daemon.told_to_stop(signal.SIGTERM, None)
            return running

        starter = Starter(make)
        daemon = self.daemon(starter)
        self.assertEqual(daemon.serve(), 0)
        self.assertEqual(starter.started[0][1].signals, [signal.SIGINT])
        task = self.tasks.task(first)
        self.assertEqual((task.state, task.note), (STOPPED, "the daemon was signalled"))
        self.assertEqual(self.tasks.task(second).state, WAITING)
        self.assertFalse(lives(self.where))

    def test_a_daemon_waits_for_what_a_dead_daemon_left_and_ends_what_it_left_running(self):
        orphan, next_ = self.handed(), self.handed(cve="CVE-2026-6")
        self.assertEqual(self.taken().id, orphan)
        left = Lock(self.where / RUNNER)
        self.assertTrue(left.take())
        threading.Timer(0.3, left.let_go).start()
        starter = Starter(lambda task: Running(self.tasks, task.id))
        with self.assertLogs("lpexpert.daemon", level="INFO") as logged:
            self.assertEqual(self.daemon(starter).serve(), 0)
        self.assertTrue(any("started by a daemon that died" in line for line in logged.output))
        task = self.tasks.task(orphan)
        self.assertEqual((task.state, task.note), (FAILED, "its process died without a word"))
        self.assertEqual([task.id for task, _ in starter.started], [next_])

    def test_no_task_is_taken_while_the_quiet_hours_hold(self):
        self.handed()
        # Three in the afternoon: the daemon waits for six, and takes the task then.
        clock = Clock(at(15), timedelta(minutes=20))
        starter = Starter(lambda task: Running(self.tasks, task.id), clock)
        self.assertEqual(self.daemon(starter, clock, AFTERNOON).serve(), 0)
        self.assertEqual([(id, when >= at(18)) for id, when in starter.taken], [(1, True)])
        self.assertEqual(self.tasks.task(1).state, DONE)

    def test_hours_over_midnight_hold_until_the_morning(self):
        self.handed()
        clock = Clock(at(23, 30), timedelta(hours=1))
        starter = Starter(lambda task: Running(self.tasks, task.id), clock)
        self.assertEqual(self.daemon(starter, clock, NIGHT).serve(), 0)
        self.assertEqual([(id, when >= at(6, day=10)) for id, when in starter.taken], [(1, True)])
        self.assertEqual(self.tasks.task(1).state, DONE)

    def test_a_task_that_runs_when_the_quiet_hours_begin_is_interrupted_and_taken_again(self):
        id = self.handed()
        clock = Clock(at(13), timedelta(minutes=15))
        starter = Starter(lambda task: Running(self.tasks, task.id, looks=3), clock)
        self.assertEqual(self.daemon(starter, clock, AFTERNOON).serve(), 0)
        self.assertEqual([task.id for task, _ in starter.started], [id, id])
        self.assertEqual(starter.started[0][1].signals, [signal.SIGINT])
        self.assertEqual(starter.started[1][1].signals, [])
        first, again = (when for _, when in starter.taken)
        self.assertLess(first, at(14))
        self.assertGreaterEqual(again, at(18))
        self.assertEqual(self.tasks.task(id).state, DONE)

    def test_a_daemon_with_nothing_to_do_exits_without_waiting_out_the_quiet_hours(self):
        clock = Clock(at(15), readings=1000)
        starter = Starter(lambda task: Running(self.tasks, task.id), clock)
        self.assertEqual(self.daemon(starter, clock, AFTERNOON).serve(), 0)
        self.assertEqual(starter.started, [])


SLEEPER = textwrap.dedent(
    """\
    import signal, sys, time
    if sys.argv[1] == "deaf":
        signal.signal(signal.SIGINT, signal.SIG_IGN)
    print("up", flush=True)
    time.sleep(float(sys.argv[2]))
    """
)


class ProcessTests(WithQueue):
    """The daemon with processes of its own on the operating system, asleep in place of the
    stages."""

    def sleepers(self, how: str, *seconds: float) -> Callable[[Task], subprocess.Popen[bytes]]:
        """What starts a process for each task in turn: asleep for as many seconds as
        ``seconds`` says for it, the last one for every task after."""
        children: list[subprocess.Popen[bytes]] = []
        self.addCleanup(lambda: [child.kill() for child in children])

        def spawn(task: Task) -> subprocess.Popen[bytes]:
            child = subprocess.Popen(
                [
                    sys.executable,
                    "-c",
                    SLEEPER,
                    how,
                    str(seconds[min(len(children), len(seconds) - 1)]),
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            children.append(child)
            return child

        return spawn

    def told(self, id: int, what: Callable[[], None]) -> threading.Thread:
        """Do ``what`` from a thread once the daemon runs the task and its process had the
        time to lie down to sleep."""

        def run() -> None:
            self.assertTrue(waited(lambda: self.tasks.task(id).log is not None))
            time.sleep(0.5)
            what()

        return threading.Thread(target=run)

    def test_a_process_is_interrupted_when_its_task_is_stopped_and_the_next_task_runs(self):
        first, second = self.handed(), self.handed(cve="CVE-2026-6")
        (self.where / LOG).write_text("")
        daemon = Daemon(
            self.tasks, self.where, None, spawn=self.sleepers("awake", 60, 0.3), tick=0.05
        )
        stopper = self.told(first, self.stopped(first))
        stopper.start()
        started = time.monotonic()
        self.assertEqual(daemon.serve(), 0)
        stopper.join(30)
        self.assertLess(time.monotonic() - started, 30)
        task = self.tasks.task(first)
        self.assertEqual((task.state, task.note), (STOPPED, "stopped"))
        # The process of the second task ends by itself without a word, as a stage that died would.
        again = self.tasks.task(second)
        self.assertEqual(
            (again.state, again.note),
            (FAILED, "its process ended with code 0 before it said how"),
        )
        self.assertFalse(lives(self.where))

    def test_a_process_that_ignores_the_interrupt_is_killed(self):
        first = self.handed()
        (self.where / LOG).write_text("")
        daemon = Daemon(
            self.tasks, self.where, None, spawn=self.sleepers("deaf", 60), tick=0.05, grace=1.0
        )
        stopper = self.told(first, self.stopped(first))
        stopper.start()
        started = time.monotonic()
        self.assertEqual(daemon.serve(), 0)
        stopper.join(30)
        # Not the minute the process meant to sleep.
        self.assertLess(time.monotonic() - started, 30)
        self.assertEqual(self.tasks.task(first).state, STOPPED)

    def test_a_signal_to_the_daemon_interrupts_its_task_and_it_exits(self):
        before = signal.getsignal(signal.SIGINT), signal.getsignal(signal.SIGTERM)
        for number, handler in zip((signal.SIGINT, signal.SIGTERM), before, strict=True):
            self.addCleanup(signal.signal, number, handler)
        first, second = self.handed(), self.handed(cve="CVE-2026-6")
        (self.where / LOG).write_text("")
        daemon = Daemon(self.tasks, self.where, None, spawn=self.sleepers("awake", 60), tick=0.05)
        teller = self.told(first, lambda: os.kill(os.getpid(), signal.SIGTERM))
        teller.start()
        started = time.monotonic()
        self.assertEqual(daemon.serve(), 0)
        teller.join(30)
        self.assertLess(time.monotonic() - started, 30)
        task = self.tasks.task(first)
        self.assertEqual((task.state, task.note), (STOPPED, "the daemon was signalled"))
        self.assertEqual(self.tasks.task(second).state, WAITING)
        self.assertFalse(lives(self.where))


class FollowTests(WithQueue):
    def setUp(self) -> None:
        super().setUp()
        self.log = self.where / LOG
        self.log.write_text("another task's output, before\n")

    def shown(self, id: int, state: str, *lines: str) -> tuple[int, str, int]:
        """Follow a task from where it stands while, from a thread, ``lines`` are printed
        into the log after a moment and it ends as ``state`` says: how following it exited,
        what it showed, and how often it saw to a daemon."""
        seen_to: list[int] = []

        def end() -> None:
            time.sleep(0.1)
            with self.log.open("a") as log:
                log.write("".join(line + "\n" for line in lines))
            if state == STOPPED:
                self.tasks.stop(id, "stopped")
            else:
                self.tasks.end(id, state)

        ending = threading.Thread(target=end)
        ending.start()
        try:
            with contextlib.redirect_stderr(io.StringIO()) as shown:
                code = follow(self.tasks, id, self.where, lambda: seen_to.append(1), tick=0.01)
        finally:
            ending.join()
        return code, shown.getvalue(), len(seen_to)

    def begun(self, cve: str = "CVE-2026-5") -> Task:
        """A task that runs: its output began after what the log held, and it printed a line
        since."""
        task, _ = self.tasks.hand_in(EXPLOIT, [cve], None, False, self.config)
        self.assertEqual(self.taken().id, task.id)
        self.tasks.start(task.id, self.log.stat().st_size)
        with self.log.open("a") as log:
            log.write("its first line\n")
        return task

    def test_the_output_of_a_task_is_shown_from_where_it_begins_until_the_task_ends(self):
        task = self.begun()
        code, shown, seen_to = self.shown(task.id, DONE, "its last line")
        self.assertEqual((code, shown), (0, "its first line\nits last line\n"))
        # No daemon lives: one was seen to.
        self.assertGreater(seen_to, 0)

    def test_how_following_exits_by_how_the_task_ended(self):
        for state, code in ((FAILED, 1), (STOPPED, 130)):
            with self.subTest(state=state):
                task = self.begun(f"CVE-2026-{code}")
                self.assertEqual(self.shown(task.id, state, "its last line")[0], code)

    def test_a_task_that_waits_is_said_to_wait_and_shown_once_it_runs(self):
        task, _ = self.tasks.hand_in(EXPLOIT, ["CVE-2026-5"], None, False, self.config)

        def run() -> None:
            time.sleep(0.2)
            self.tasks.take()
            self.tasks.start(task.id, self.log.stat().st_size)
            with self.log.open("a") as log:
                log.write("at last\n")
            self.tasks.end(task.id, DONE)

        running = threading.Thread(target=run)
        running.start()
        try:
            with contextlib.redirect_stderr(io.StringIO()) as shown:
                code = follow(self.tasks, task.id, self.where, lambda: None, tick=0.01)
        finally:
            running.join()
        self.assertEqual(code, 0)
        self.assertEqual(shown.getvalue(), "Task 1 waits: the exploit of CVE-2026-5.\nat last\n")

    def test_a_task_taken_again_is_shown_from_its_new_start(self):
        task, _ = self.tasks.hand_in(EXPLOIT, ["CVE-2026-5"], None, False, self.config)

        def run() -> None:
            self.tasks.take()
            self.tasks.start(task.id, self.log.stat().st_size)
            with self.log.open("a") as log:
                log.write("the first try\n")
                self.tasks.pause(task.id)
                time.sleep(0.2)
                log.write("what the daemon said in between\n")
            self.tasks.take()
            self.tasks.start(task.id, self.log.stat().st_size)
            with self.log.open("a") as log:
                log.write("the second try\n")
            self.tasks.end(task.id, DONE)

        running = threading.Thread(target=run)
        running.start()
        try:
            with contextlib.redirect_stderr(io.StringIO()) as shown:
                code = follow(self.tasks, task.id, self.where, lambda: None, tick=0.01)
        finally:
            running.join()
        self.assertEqual(code, 0)
        self.assertEqual(
            shown.getvalue(),
            "Task 1 waits: the exploit of CVE-2026-5.\nthe first try\nwhat the daemon said in"
            " between\nthe second try\n",
        )

    def test_a_character_cut_between_two_reads_is_shown_whole(self):
        task = self.begun()

        def cut() -> None:
            for part in ("时".encode()[:1], "时".encode()[1:]):
                with self.log.open("ab") as log:
                    log.write(part)
                time.sleep(0.1)
            self.tasks.end(task.id, DONE)

        cutting = threading.Thread(target=cut)
        cutting.start()
        try:
            with contextlib.redirect_stderr(io.StringIO()) as shown:
                code = follow(self.tasks, task.id, self.where, lambda: None, tick=0.01)
        finally:
            cutting.join()
        self.assertEqual((code, shown.getvalue()), (0, "its first line\n时"))

    def test_a_daemon_that_lives_is_left_alone(self):
        task = self.begun()
        with Lock(self.where / LIFE):
            code, _, seen_to = self.shown(task.id, DONE, "its last line")
        self.assertEqual((code, seen_to), (0, 0))


class PerformTests(WithQueue):
    def lock(self) -> Path:
        return self.where / RUNNER

    def free(self) -> bool:
        """Whether the lock of a task's process is free now."""
        lock = Lock(self.lock())
        if lock.take():
            lock.let_go()
            return True
        return False

    def test_a_task_ends_by_what_its_work_came_to(self):
        for failed, code, state, note in (
            (0, 0, DONE, None),
            (3, 1, FAILED, "3 attempts failed; run again to retry them"),
        ):
            with self.subTest(failed=failed):
                id = self.handed()
                self.tasks.take()
                with contextlib.redirect_stderr(io.StringIO()) as said:
                    self.assertEqual(perform(self.tasks, id, self.lock(), lambda: failed), code)
                task = self.tasks.task(id)
                self.assertEqual((task.state, task.code, task.note), (state, code, note))
                self.assertEqual(said.getvalue(), "" if not failed else f"{note}\n")
                self.assertTrue(self.free())

    def test_the_lock_is_held_while_the_work_runs(self):
        id = self.handed()
        self.tasks.take()
        held: list[bool] = []

        def work() -> int:
            lock = Lock(self.lock())
            held.append(not lock.take())
            return 0

        self.assertEqual(perform(self.tasks, id, self.lock(), work), 0)
        self.assertEqual(held, [True])

    def test_an_interrupted_task_says_nothing_of_itself(self):
        id = self.handed()
        self.tasks.take()

        def interrupted() -> int:
            raise KeyboardInterrupt

        self.assertEqual(perform(self.tasks, id, self.lock(), interrupted), 130)
        self.assertEqual(self.tasks.task(id).state, RUNNING)
        self.assertTrue(self.free())

    def test_a_task_whose_work_raises_is_failed_and_the_error_rises(self):
        id = self.handed()
        self.tasks.take()

        def broken() -> int:
            raise RuntimeError("the device did not come up\nand more")

        with self.assertRaisesRegex(RuntimeError, "did not come up"):
            perform(self.tasks, id, self.lock(), broken)
        task = self.tasks.task(id)
        self.assertEqual(
            (task.state, task.code, task.note), (FAILED, 1, "lpexpert: the device did not come up")
        )


class EnsureTests(WithQueue):
    def test_a_daemon_is_started_when_none_lives_and_waited_for_until_it_holds_its_life(self):
        children: list[subprocess.Popen[bytes]] = []
        self.addCleanup(lambda: [child.kill() for child in children])

        def start() -> subprocess.Popen[bytes]:
            child = subprocess.Popen(
                [sys.executable, "-c", HOLDING, str(self.where / LIFE)], stdout=subprocess.DEVNULL
            )
            children.append(child)
            return child

        ensure(self.where, start)
        self.assertEqual(len(children), 1)
        self.assertTrue(lives(self.where))
        # One that lives is left alone.
        ensure(self.where, start)
        self.assertEqual(len(children), 1)
        children[0].kill()
        children[0].wait()
        self.assertFalse(lives(self.where))

    def test_a_daemon_that_dies_on_its_start_is_told_of_by_the_end_of_the_log(self):
        self.where.mkdir(parents=True, exist_ok=True)

        def start() -> subprocess.Popen[bytes]:
            with open(self.where / LOG, "ab") as log:
                return subprocess.Popen(
                    [sys.executable, "-c", "print('broken'); raise SystemExit(1)"], stdout=log
                )

        with self.assertRaisesRegex(DaemonError, "could not start.*broken"):
            ensure(self.where, start)
        self.assertFalse(lives(self.where))


class RunnerTests(WithQueue):
    def test_the_process_of_a_task_is_started_under_its_own_configuration(self):
        id = self.handed()
        with patch.object(subprocess, "Popen") as started:
            runner()(self.tasks.task(id))
        started.assert_called_once_with(
            command(self.config.resolve(), "task", str(id)), stdin=subprocess.DEVNULL
        )


class WholeTests(unittest.TestCase):
    """The command that hands work in, the daemon and the process of a task, each a process of
    its own. The work fails at once in them, since the configuration names no repository:
    what runs is the machinery around the stages."""

    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.where = self.root / "data" / "daemon"
        self.tasks = Store(self.root / "data" / "lpexpert.db").tasks
        self.configs = 0
        self.addCleanup(self.quiet_down)

    def quiet_down(self) -> None:
        """End what a test may have left: every task stopped, so that no daemon has work."""
        for task in self.tasks.unfinished():
            self.tasks.stop(task.id, "stopped")
        if not waited(lambda: not lives(self.where), 30):
            for found in re.finditer(
                r"the daemon starts, pid (\d+)", (self.where / LOG).read_text()
            ):
                with open(f"/proc/{found[1]}/cmdline", "rb") as cmdline:
                    if b"lpexpert" in cmdline.read():
                        os.kill(int(found[1]), signal.SIGTERM)

    def configured(self, quiet: timedelta | None) -> Path:
        """A configuration of this test's data directory that names no repository. With
        ``quiet``, the quiet hours hold now: they began an hour ago and end that long from
        now."""
        now = datetime.now(timezone.utc)
        self.configs += 1
        data = self.root / "data"
        config = self.root / f"lpexpert-{self.configs}.toml"
        lore, common = self.root / "nowhere" / "lore", self.root / "nowhere" / "common"
        config.write_text(
            f'data_dir = "{data}"\n\n[lore]\nurl = "{lore}"\n\n'
            f'[kernel]\nurl = "{common}"\nbranches = ["b1"]\n'
        )
        if quiet is not None:
            hours = [
                moment.strftime("%H:%M:%S+00:00")
                for moment in (now - timedelta(hours=1), now + quiet)
            ]
            with config.open("a") as stream:
                stream.write(f'\n[daemon]\nquiet = ["{hours[0]}", "{hours[1]}"]\n')
        return config

    def follows(self, config: Path, *words: str) -> tuple[list[int], threading.Thread]:
        """The command that hands work in and follows it, from a thread: what it answers."""
        answers: list[int] = []
        follower = threading.Thread(
            target=lambda: answers.append(cli.main(["-c", str(config), *words]))
        )
        return answers, follower

    def test_work_handed_in_is_run_by_a_daemon_the_command_starts_and_shown_to_it(self):
        config = self.configured(None)
        with contextlib.redirect_stderr(io.StringIO()) as shown:
            code = cli.main(["-c", str(config), "exploit", "--cve", "CVE-2026-5"])
        self.assertEqual(code, 1)
        self.assertIn("task 1 starts: the exploit of CVE-2026-5", shown.getvalue())
        task = self.tasks.task(1)
        self.assertEqual((task.state, task.code, task.ended_at is None), (FAILED, 1, False))
        self.assertTrue((task.note or "").startswith("lpexpert: "), task.note)
        self.assertIn(task.note or "", shown.getvalue())
        self.assertTrue(waited(lambda: not lives(self.where)))
        listed = io.StringIO()
        with contextlib.redirect_stdout(listed):
            self.assertEqual(cli.main(["-c", str(config), "tasks"]), 0)
        self.assertIn("No daemon runs.", listed.getvalue())
        self.assertIn("failed", listed.getvalue())
        # Said in a table, which breaks a line where its column ends.
        listed = " ".join(listed.getvalue().split())
        self.assertIn("the exploit of", listed)
        self.assertIn("CVE-2026-5", listed)
        self.assertIn("git clone", listed)
        self.assertEqual(len(self.tasks.ended(5)), 1)

    def test_a_task_runs_under_the_configuration_it_was_handed_in_with(self):
        # Handed in through another file, waiting for the daemon that the first file starts.
        first = self.configured(None)
        other = self.configured(None)
        other_task, new = self.tasks.hand_in(EXPLOIT, ["CVE-2026-6"], None, False, other)
        self.assertTrue(new)
        with contextlib.redirect_stderr(io.StringIO()):
            code = cli.main(["-c", str(first), "exploit", "--cve", "CVE-2026-5"])
        self.assertEqual(code, 1)
        own, late = self.tasks.task(other_task.id), self.tasks.task(2)
        self.assertEqual(
            (own.config, late.config, own.state, late.state),
            (other.resolve(), first.resolve(), FAILED, FAILED),
        )
        # Both met the same missing repository: neither was refused its configuration.
        self.assertEqual(own.note, late.note)
        self.assertIn("git clone", own.note or "")

    def test_a_task_is_refused_to_a_process_started_under_another_configuration(self):
        config = self.configured(None)
        task, _ = self.tasks.hand_in(EXPLOIT, ["CVE-2026-5"], None, False, config)
        taken = self.tasks.take()
        assert taken is not None
        self.assertEqual(taken.id, task.id)
        other = self.configured(None)
        with self.assertRaises(AssertionError):
            cli.main(["-c", str(other), "task", str(task.id)])
        self.assertEqual(self.tasks.task(task.id).state, RUNNING)

    def test_a_task_is_stopped_while_its_process_waits_and_the_daemon_exits(self):
        # The quiet hours hold for a few seconds: the daemon waits them out before it takes
        # the task, so the lock it looked for at its start can be taken behind it.
        config = self.configured(timedelta(seconds=4))
        answers, follower = self.follows(config, "exploit", "--cve", "CVE-2026-5")
        with contextlib.redirect_stderr(io.StringIO()):
            follower.start()
            log = self.where / LOG
            self.assertTrue(
                waited(lambda: log.exists() and "the quiet hours hold" in log.read_text())
            )
            with Lock(self.where / RUNNER):
                # The process of the task waits for this lock.
                self.assertTrue(waited(lambda: holding(self.where, RUNNER) is not None, 30))
                said = io.StringIO()
                with contextlib.redirect_stdout(said):
                    self.assertEqual(cli.main(["-c", str(config), "stop"]), 0)
            self.assertIn("Task 1, the exploit of CVE-2026-5, is stopped.", said.getvalue())
            follower.join(60)
        self.assertEqual(answers, [130])
        task = self.tasks.task(1)
        self.assertEqual((task.state, task.note), (STOPPED, "stopped"))
        self.assertTrue(waited(lambda: not lives(self.where)))

    def test_a_daemon_told_to_stop_by_a_signal_exits_and_leaves_what_waits(self):
        # The quiet hours hold for an hour: the daemon the command starts only waits.
        config = self.configured(timedelta(hours=1))
        answers, follower = self.follows(config, "analyze", "--cve", "CVE-2026-5")
        with contextlib.redirect_stderr(io.StringIO()):
            follower.start()
            log = self.where / LOG
            self.assertTrue(
                waited(lambda: log.exists() and "the quiet hours hold" in log.read_text())
            )
            found = re.search(r"the daemon starts, pid (\d+)", log.read_text())
            assert found is not None
            pid = int(found[1])
            with open(f"/proc/{pid}/cmdline", "rb") as cmdline:
                self.assertIn(b"lpexpert", cmdline.read())
            os.kill(pid, signal.SIGTERM)
            self.assertTrue(waited(lambda: "the daemon exits" in log.read_text()))
            self.assertEqual(self.tasks.task(1).state, WAITING)
            # The command that follows sees to a daemon again: the task is stopped, and that one has nothing left to do.
            said = io.StringIO()
            with contextlib.redirect_stdout(said):
                self.assertEqual(cli.main(["-c", str(config), "stop"]), 0)
            follower.join(60)
        self.assertEqual(answers, [130])
        task = self.tasks.task(1)
        self.assertEqual((task.state, task.note), (STOPPED, "stopped"))
        self.assertTrue(waited(lambda: not lives(self.where)))


if __name__ == "__main__":
    unittest.main()
