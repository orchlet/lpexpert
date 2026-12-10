"""The queue of tasks and the daemon that runs them: one at a time, each in a process of its
own, and none while the quiet hours hold."""

import codecs
import fcntl
import logging
import os
import signal
import sqlite3
import subprocess
import sys
import time
from collections.abc import Callable, Generator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, time as of_day, timedelta, timezone
from json import dumps, loads
from pathlib import Path
from types import FrameType
from typing import Annotated, Protocol, cast

from pydantic import AfterValidator, BaseModel, ConfigDict

logger = logging.getLogger(__name__)

# The daemon's files, in a directory of the data directory: the log, and three locks.
PLACE = "daemon"
LOG = "log"
LIFE = "life.lock"
QUEUE = "queue.lock"
RUNNER = "runner.lock"


def place(data_dir: Path) -> Path:
    """Where the daemon keeps its log and its locks: a directory of the data directory."""
    return data_dir / PLACE


ANALYZE, EXPLOIT = "analyze", "exploit"
WAITING, RUNNING, DONE, FAILED, STOPPED = "waiting", "running", "done", "failed", "stopped"
ENDED = (DONE, FAILED, STOPPED)
# How the command that follows a task exits, by how the task ended.
EXIT = {DONE: 0, FAILED: 1, STOPPED: 130}
TICK = 1.0
# How long an interrupted process of a task has to end before it is killed, in seconds, and
# how long a daemon that was started has to hold its life.
GRACE = 180.0
START = 60.0


@dataclass(frozen=True)
class Quiet:
    """The hours of each day in which no task runs, in one fixed offset from UTC."""

    begin: of_day
    end: of_day

    def _clock(self, now: datetime) -> of_day:
        """The time of day of ``now`` where the hours are kept, to compare them with."""
        return now.astimezone(self.begin.tzinfo).timetz()

    def _day(self, now: datetime) -> date:
        """The day of ``now`` where the hours are kept."""
        return now.astimezone(self.begin.tzinfo).date()

    def holds(self, now: datetime) -> bool:
        """Whether the hours hold ``now``."""
        clock = self._clock(now)
        if self.begin < self.end:
            return self.begin <= clock < self.end
        return clock >= self.begin or clock < self.end

    def over(self, now: datetime) -> datetime:
        """When the hours next change, from now on: they end if they hold ``now``, and begin
        if they do not."""
        day = self._day(now)
        clock = self._clock(now)
        if not self.holds(now):
            begin = datetime.combine(day, self.begin)
            # Outside the hours it is late once their beginning is past: the next one is
            # tomorrow's.
            return begin + timedelta(days=1) if clock >= self.begin else begin
        # They hold. Over midnight, they end the day after when it is late.
        end = datetime.combine(day, self.end)
        if self.end < self.begin and clock >= self.begin:
            end += timedelta(days=1)
        return end


def _in_one_offset(hours: tuple[of_day, of_day]) -> tuple[of_day, of_day]:
    """The quiet hours as they must be given: in one offset from UTC, and not empty."""
    begin, end = hours
    if begin.utcoffset() is None or begin.utcoffset() != end.utcoffset():
        raise ValueError("give each of the quiet hours with its offset from UTC")
    if begin == end:
        raise ValueError("the quiet hours begin and end at the same time")
    return hours


class DaemonSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    # The hours of each day in which no task runs, as tokens cost more then: when they begin
    # and when they end, each with its offset from UTC. The beginning may be the later, for
    # hours over midnight. None by default: tasks run at any hour.
    quiet: Annotated[tuple[of_day, of_day], AfterValidator(_in_one_offset)] | None = None

    def hours(self) -> Quiet | None:
        """The quiet hours as the daemon keeps them."""
        return Quiet(*self.quiet) if self.quiet is not None else None


@dataclass(frozen=True)
class Task:
    """One piece of work handed in, a stage for some CVEs, and how it stands or ended. It is
    run under the configuration file it was handed in with, whichever daemon takes it."""

    id: int
    config: Path
    stage: str
    cves: tuple[str, ...]
    limit: int | None
    verbose: bool
    state: str
    note: str | None
    code: int | None
    log: int | None
    created_at: str
    started_at: str | None
    ended_at: str | None

    def __str__(self) -> str:
        stage = "exploit" if self.stage == EXPLOIT else "analysis"
        named = " and ".join(self.cves) if len(self.cves) == 2 else ", ".join(self.cves)
        return f"the {stage} of {named or 'what is open'}"


TASKS = """
CREATE TABLE IF NOT EXISTS task (
    id INTEGER PRIMARY KEY,
    config TEXT NOT NULL,
    stage TEXT NOT NULL,
    cves TEXT NOT NULL,
    at_most INTEGER,
    verbose INTEGER NOT NULL,
    state TEXT NOT NULL,
    note TEXT,
    code INTEGER,
    log INTEGER,
    created_at TEXT NOT NULL,
    started_at TEXT,
    ended_at TEXT
);
"""

_TASK = (
    "id, config, stage, cves, at_most, verbose, state, note, code, log, created_at, started_at,"
    " ended_at"
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _task(row: tuple[object, ...]) -> Task:
    (
        id,
        config,
        stage,
        cves,
        limit,
        verbose,
        state,
        note,
        code,
        log,
        created_at,
        started_at,
        ended_at,
    ) = row
    return Task(
        cast(int, id),
        Path(cast(str, config)),
        cast(str, stage),
        tuple(cast(list[str], loads(cast(str, cves)))),
        cast(int | None, limit),
        bool(verbose),
        cast(str, state),
        cast(str | None, note),
        cast(int | None, code),
        cast(int | None, log),
        cast(str, created_at),
        cast(str | None, started_at),
        cast(str | None, ended_at),
    )


class Tasks:
    """The queue, in the store's file. A connection is opened per call, so the command that
    hands work in, the daemon and the process of a task use it at once. Every change of a
    state is made on the state it is made from, so that two writers never overwrite each
    other."""

    def __init__(self, path: Path) -> None:
        self.path = path

    @contextmanager
    def _db(self) -> Generator[sqlite3.Connection]:
        db = sqlite3.connect(self.path)
        try:
            with db:
                yield db
        finally:
            db.close()

    def _one(self, db: sqlite3.Connection, id: int) -> Task:
        row = db.execute(f"SELECT {_TASK} FROM task WHERE id = ?", (id,)).fetchone()
        if row is None:
            raise LookupError(f"there is no task {id}")
        return _task(tuple(row))

    def hand_in(
        self, stage: str, cves: Sequence[str], limit: int | None, verbose: bool, config: Path
    ) -> tuple[Task, bool]:
        """Put work in the queue, unless the same work under the same configuration waits
        there or runs; the task, and whether it is new. The configuration is kept by its
        absolute path, so that two names of one file are one."""
        named = str(config.resolve())
        with self._db() as db:
            row = db.execute(
                f"SELECT {_TASK} FROM task WHERE config = ? AND stage = ? AND cves = ?"
                f" AND at_most IS ? AND state IN ('{WAITING}', '{RUNNING}')",
                (named, stage, dumps(list(cves)), limit),
            ).fetchone()
            if row is not None:
                return _task(tuple(row)), False
            done = db.execute(
                "INSERT INTO task (config, stage, cves, at_most, verbose, state, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (named, stage, dumps(list(cves)), limit, verbose, WAITING, _now()),
            )
            assert done.lastrowid is not None, "a row was inserted"
            return self._one(db, int(done.lastrowid)), True

    def task(self, id: int) -> Task:
        """One task, by its id."""
        with self._db() as db:
            return self._one(db, id)

    def unfinished(self) -> list[Task]:
        """The tasks that wait and the one that runs, oldest first."""
        with self._db() as db:
            rows = db.execute(
                f"SELECT {_TASK} FROM task WHERE state IN ('{WAITING}', '{RUNNING}') ORDER BY id"
            ).fetchall()
        return [_task(tuple(row)) for row in rows]

    def ended(self, keep: int) -> list[Task]:
        """The last ``keep`` tasks that ended, oldest first."""
        with self._db() as db:
            rows = db.execute(
                f"SELECT {_TASK} FROM task WHERE state IN ('{DONE}', '{FAILED}', '{STOPPED}')"
                " ORDER BY id DESC LIMIT ?",
                (keep,),
            ).fetchall()
        return [_task(tuple(row)) for row in reversed(rows)]

    def waiting(self) -> list[Task]:
        """The tasks that wait, oldest first."""
        with self._db() as db:
            rows = db.execute(
                f"SELECT {_TASK} FROM task WHERE state = '{WAITING}' ORDER BY id"
            ).fetchall()
        return [_task(tuple(row)) for row in rows]

    def take(self) -> Task | None:
        """The oldest task that waits, now running; none when none waits."""
        with self._db() as db:
            row = db.execute(
                f"SELECT {_TASK} FROM task WHERE state = '{WAITING}' ORDER BY id LIMIT 1"
            ).fetchone()
            if row is None:
                return None
            id = cast(int, row[0])
            db.execute(
                "UPDATE task SET state = ?, started_at = ? WHERE id = ? AND state = ?",
                (RUNNING, _now(), id, WAITING),
            )
            return self._one(db, id)

    def start(self, id: int, log: int) -> None:
        """Say where the output of a task begins in the daemon's log, as its process starts."""
        with self._db() as db:
            db.execute("UPDATE task SET log = ? WHERE id = ?", (log, id))

    def end(self, id: int, state: str, note: str | None = None, code: int = 0) -> bool:
        """Say how a running task ended; false when it was no longer running, stopped or
        ended already."""
        assert state in (DONE, FAILED), state
        with self._db() as db:
            done = db.execute(
                "UPDATE task SET state = ?, note = ?, code = ?, ended_at = ?"
                f" WHERE id = ? AND state = '{RUNNING}'",
                (state, note, code, _now(), id),
            )
        return bool(done.rowcount)

    def stop(self, id: int, note: str) -> bool:
        """Stop a task that waits or runs, and say why; false when it ended already or was
        stopped."""
        with self._db() as db:
            done = db.execute(
                "UPDATE task SET state = ?, note = ?, ended_at = ? WHERE id = ?"
                f" AND state IN ('{WAITING}', '{RUNNING}')",
                (STOPPED, note, _now(), id),
            )
        return bool(done.rowcount)

    def pause(self, id: int) -> bool:
        """Send a running task back to the queue, for the quiet hours; false when it is no
        longer running."""
        with self._db() as db:
            done = db.execute(
                "UPDATE task SET state = ?, note = NULL WHERE id = ? AND state = ?",
                (WAITING, id, RUNNING),
            )
        return bool(done.rowcount)

    def settle(self) -> list[Task]:
        """End as failed every task still said to run, and return them: no process of a task
        is alive, so theirs died without a word."""
        with self._db() as db:
            rows = db.execute(
                f"SELECT {_TASK} FROM task WHERE state = '{RUNNING}' ORDER BY id"
            ).fetchall()
            db.execute(
                "UPDATE task SET state = ?, note = ?, code = ?, ended_at = ?"
                f" WHERE state = '{RUNNING}'",
                (FAILED, "its process died without a word", 1, _now()),
            )
        return [_task(tuple(row)) for row in rows]


class Lock:
    """A file held by ``flock`` until it is let go: the lock dies with the process that holds
    it, so nothing is left locked after a crash or a reboot."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._fd: int | None = None

    def _opened(self) -> int:
        assert self._fd is None, f"{self.path} is held already"
        fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)
        self._fd = fd
        return fd

    def take(self) -> bool:
        """Take the lock without waiting; false when another process holds it."""
        fd = self._opened()
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            self.let_go()
            return False
        return True

    def let_go(self) -> None:
        if self._fd is not None:
            os.close(self._fd)
            self._fd = None

    def __enter__(self) -> None:
        """Hold the lock in the body, after whoever holds it."""
        fcntl.flock(self._opened(), fcntl.LOCK_EX)

    def __exit__(self, *ignored: object) -> None:
        self.let_go()


def lives(where: Path) -> bool:
    """Whether a daemon holds its life in ``where``."""
    if not (where / LIFE).exists():
        return False
    lock = Lock(where / LIFE)
    if lock.take():
        lock.let_go()
        return False
    return True


class Process(Protocol):
    """What the daemon needs of the process of a task; ``subprocess.Popen`` is one."""

    def poll(self) -> int | None: ...

    def wait(self, timeout: float | None = None, /) -> int: ...

    def send_signal(self, sig: int, /) -> None: ...

    def kill(self) -> None: ...


def command(config: Path, *words: str) -> list[str]:
    """The CLI as another process runs it: the module, with its configuration file and
    ``words``."""
    return [sys.executable, "-m", "lpexpert", "--config", str(config), *words]


def runner() -> Callable[[Task], Process]:
    """Starts the process of a task: the CLI's own interpreter running the module under the
    task's own configuration, told the task by its id, with the daemon's output for its own."""

    def started(task: Task) -> Process:
        return subprocess.Popen(
            command(task.config, "task", str(task.id)), stdin=subprocess.DEVNULL
        )

    return started


def detached(where: Path, config: Path) -> Callable[[], Process]:
    """Starts the daemon: in a session of its own, so that the end of no terminal reaches it,
    with the daemon's log for its output and its errors."""

    def started() -> Process:
        where.mkdir(parents=True, exist_ok=True)
        with open(where / LOG, "ab") as log:
            return subprocess.Popen(
                command(config, "daemon"),
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )

    return started


class DaemonError(Exception):
    """A daemon could not be started, or could not be seen to."""


def _last_words(where: Path) -> str:
    """The end of the daemon's log, where a daemon that died says why."""
    try:
        return (where / LOG).read_text(errors="replace")[-600:].rstrip()
    except OSError:
        return "its log says nothing"


def ensure(where: Path, start: Callable[[], Process]) -> None:
    """See to it that a daemon lives: start one when none does, and wait until it holds its
    life, or dies. The queue is held meanwhile, so that no other command starts a daemon
    with it, and no daemon lets its life go between the look and the start."""
    where.mkdir(parents=True, exist_ok=True)
    with Lock(where / QUEUE):
        if lives(where):
            return
        child = start()
        deadline = time.monotonic() + START
        while not lives(where):
            if child.poll() is not None:
                raise DaemonError(f"the daemon could not start. {_last_words(where)}")
            if time.monotonic() > deadline:
                raise DaemonError("the daemon did not start in a minute")
            time.sleep(0.05)


def _pour(log: Path, offset: int, decode: Callable[[bytes], str], until: int | None = None) -> int:
    """Print what ``log`` holds from ``offset`` to ``until``, or to its end, and return where
    the printing stopped. A log made anew, shorter than what was printed of the old one, is
    printed from its start."""
    if not log.exists():
        return offset
    if log.stat().st_size < offset:
        offset = 0
    with log.open("rb") as stream:
        stream.seek(offset)
        data = stream.read() if until is None else stream.read(max(0, until - offset))
    sys.stderr.write(decode(data))
    sys.stderr.flush()
    return offset + len(data)


def follow(
    tasks: Tasks, id: int, where: Path, start: Callable[[], None], tick: float = TICK
) -> int:
    """Show a task's part of the daemon's log as it grows, until the task ends, and return
    how the command that handed the task in exits: from where the output of its last start
    begins, with what the daemon said between two starts of it. A daemon is seen to whenever
    none lives, so that the task is run whatever became of the last one."""
    log = where / LOG
    task = tasks.task(id)
    if task.state == WAITING:
        print(f"Task {id} waits: {task}.", file=sys.stderr)
    # Where the output of the task's last start began, and how much of the log was printed:
    # nothing before the task's first start.
    begun: int | None = None
    offset: int | None = None
    decode: Callable[[bytes], str] = codecs.getincrementaldecoder("utf-8")("replace").decode
    while True:
        task = tasks.task(id)
        if task.log is not None and task.log != begun:
            if offset is not None:
                offset = _pour(log, offset, decode, task.log)
            begun, offset = task.log, task.log
        if offset is not None:
            offset = _pour(log, offset, decode)
        if task.state in ENDED:
            return EXIT[task.state]
        if not lives(where):
            start()
        time.sleep(tick)


def perform(tasks: Tasks, id: int, lock: Path, work: Callable[[], int]) -> int:
    """Run one task in the process the daemon started for it: ``work`` is its stage, and
    returns how many attempts failed. The task is ended here by what the work came to.
    Interrupted, nothing is said of the task: whether it was stopped or paused is for the
    daemon to say, which knows why it was interrupted."""
    with Lock(lock):
        try:
            failed = work()
        except KeyboardInterrupt:
            return 130
        except Exception as error:
            tasks.end(id, FAILED, f"lpexpert: {error}".splitlines()[0][:300], 1)
            raise
    if not failed:
        tasks.end(id, DONE)
        return 0
    note = f"{failed} attempts failed; run again to retry them"
    print(note, file=sys.stderr)
    tasks.end(id, FAILED, note, 1)
    return 1


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def serve(tasks: Tasks, where: Path, quiet: Quiet | None) -> int:
    """Be the daemon of the queue: run its tasks one at a time until none waits."""
    return Daemon(tasks, where, quiet).serve()


class Daemon:
    """Runs the tasks of a queue one at a time, each in a process of its own, and exits when
    none waits. It holds its life from its start to its end, and looks at its task once a
    tick: stopped by a hand, quiet hours that begin, and its own stopping all interrupt the
    process of the task."""

    def __init__(
        self,
        tasks: Tasks,
        where: Path,
        quiet: Quiet | None,
        *,
        spawn: Callable[[Task], Process] | None = None,
        now: Callable[[], datetime] | None = None,
        tick: float = TICK,
        grace: float = GRACE,
    ) -> None:
        self.tasks = tasks
        self.where = where
        self.quiet = quiet
        self.spawn = spawn if spawn is not None else runner()
        self.now = now if now is not None else _utc_now
        self.tick = tick
        self.grace = grace
        self.stopping = False

    def serve(self) -> int:
        """Run until no task waits, or until the daemon is told to stop. A daemon that lives
        already leaves nothing to do, and this one returns at once."""
        where = self.where
        where.mkdir(parents=True, exist_ok=True)
        life = Lock(where / LIFE)
        if not life.take():
            return 0
        logger.info("the daemon starts, pid %d", os.getpid())
        signal.signal(signal.SIGINT, self.told_to_stop)
        signal.signal(signal.SIGTERM, self.told_to_stop)
        try:
            self._take_over()
            while not self.stopping:
                with Lock(where / QUEUE):
                    if not self.tasks.waiting():
                        # Nothing waits: the life goes before the queue does, so that a task
                        # handed in from now on finds no daemon and starts one.
                        life.let_go()
                        break
                if not self._wait_out_quiet():
                    break
                with Lock(where / QUEUE):
                    task = self.tasks.take()
                    if task is None:
                        life.let_go()
                        break
                    if self.stopping:
                        self.tasks.pause(task.id)
                        life.let_go()
                        break
                self._run(task)
        finally:
            life.let_go()
        logger.info("the daemon exits, pid %d", os.getpid())
        return 0

    def told_to_stop(self, signum: int, frame: FrameType | None) -> None:
        self.stopping = True

    def _take_over(self) -> None:
        """Take over from a daemon that died: wait for the process of the task it started if
        that lives still, then end as failed every task said to run, whose process is gone."""
        runner_lock = Lock(self.where / RUNNER)
        waited = False
        while not runner_lock.take():
            if self.stopping:
                return
            if not waited:
                logger.info(
                    "the process of a task runs still, started by a daemon that died:"
                    " the daemon waits for it"
                )
                waited = True
            time.sleep(self.tick)
        runner_lock.let_go()
        for task in self.tasks.settle():
            logger.warning("task %d, %s: its process died without a word", task.id, task)

    def _wait_out_quiet(self) -> bool:
        """Wait while the quiet hours hold, a tick at a time, so that a signal to the daemon
        is noticed at once; false when the daemon is to stop."""
        if self.quiet is None:
            return True
        if self.quiet.holds(self.now()):
            logger.info(
                "the quiet hours hold until %s: the daemon waits", self.quiet.over(self.now())
            )
        while self.quiet.holds(self.now()):
            if self.stopping:
                return False
            time.sleep(self.tick)
        return not self.stopping

    def _interrupt(self, child: Process) -> int:
        """Interrupt the process of a task as Ctrl-C did, and wait for it to end; one that
        has not ended after the grace is killed."""
        child.send_signal(signal.SIGINT)
        try:
            return child.wait(self.grace)
        except subprocess.TimeoutExpired:
            child.kill()
            return child.wait()

    def _run(self, task: Task) -> None:
        """Start the process of a task and watch it until it ends."""
        log = self.where / LOG
        sys.stdout.flush()
        sys.stderr.flush()
        self.tasks.start(task.id, log.stat().st_size if log.exists() else 0)
        logger.info("task %d starts: %s", task.id, task)
        child = self.spawn(task)
        until = None
        if self.quiet is not None:
            # When they begin, if they are to begin while the task runs; when they hold
            # already, though the daemon looked a moment ago, at once.
            begun = self.now()
            until = begun if self.quiet.holds(begun) else self.quiet.over(begun)
        paused = False
        while True:
            try:
                code = child.wait(self.tick)
                break
            except subprocess.TimeoutExpired:
                pass
            if self.tasks.task(task.id).state == STOPPED:
                logger.info("task %d is interrupted: it was stopped, %s", task.id, task)
                code = self._interrupt(child)
                break
            if until is not None and self.now() >= until:
                logger.info(
                    "the quiet hours begin: task %d is interrupted and waits, %s", task.id, task
                )
                code = self._interrupt(child)
                paused = True
                break
            if self.stopping:
                logger.info("the daemon stops: task %d is interrupted, %s", task.id, task)
                code = self._interrupt(child)
                self.tasks.stop(task.id, "the daemon was signalled")
                break
        if paused:
            self.tasks.pause(task.id)
        elif self.tasks.task(task.id).state == RUNNING:
            logger.warning(
                "task %d, %s: its process ended with code %d before it said how",
                task.id,
                task,
                code,
            )
            self.tasks.end(
                task.id, FAILED, f"its process ended with code {code} before it said how", code
            )
