"""The SQLite database: CVE records, GKI releases, verdicts, LPE assessments, what the ACK
history holds, and the raw knowledge."""

import json
import sqlite3
from collections.abc import Generator, Iterable, Sequence
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from os import PathLike
from pathlib import Path
from typing import Literal, cast

from .daemon import TASKS, Tasks
from .knowledge import RAW, Raw

type Status = Literal["affected", "not_affected", "uncertain"]
type Reason = Literal["fixed", "not_introduced", "config_disabled", "not_arm64", "other"]
type Confidence = Literal["high", "medium", "low"]
type Potential = Literal["high", "medium", "low", "none", "unknown"]
type Outcome = Literal["root", "escaped", "none"]

AFFECTED: Status = "affected"
NOT_AFFECTED: Status = "not_affected"
UNCERTAIN: Status = "uncertain"


@dataclass(frozen=True)
class Fix:
    """One line of an announcement's affected and fixed versions."""

    introduced_version: str | None = None
    introduced_commit: str | None = None
    fixed_version: str | None = None
    fixed_commit: str | None = None


@dataclass(frozen=True)
class Announcement:
    id: str
    rejected: bool
    title: str
    description: str
    fixes: tuple[Fix, ...]
    files: tuple[str, ...]
    message_id: str
    date: str
    digest: str


@dataclass(frozen=True)
class Evidence:
    kind: str
    ref: str
    note: str


@dataclass(frozen=True)
class Triage:
    """Whether a kernel carries the bug, and why the agent thinks so."""

    status: Status
    reason: Reason | None
    confidence: Confidence
    summary: str
    evidence: list[Evidence]


@dataclass(frozen=True)
class LpeFindings:
    """What an unprivileged local attacker could make of the bug on one kernel."""

    potential: Potential
    summary: str
    preconditions: str
    mitigations: list[str]
    evidence: list[Evidence]


@dataclass(frozen=True)
class Release:
    """A GKI release: what Google built from a release tag of a branch."""

    tag: str
    date: str
    commit: str
    build: int


@dataclass(frozen=True)
class Judgment:
    """What an agent decided about one CVE on one revision of a branch."""

    cve_id: str
    branch: str
    revision: str
    triage: Triage
    cve_digest: str
    session_id: str | None
    created_at: str


@dataclass(frozen=True)
class VerdictRecord:
    """Whether a branch was ever affected by a CVE, as judged on one revision.

    ``revision`` is the release the verdict was made on. ``last_affected`` is the last release
    that carries the bug and ``fixed`` the first one that does not, which makes the verdict:
    an affected verdict is made on the release it names as the last affected one.
    """

    cve_id: str
    branch: str
    triage: Triage
    revision: str
    last_affected: str | None
    fixed: str | None
    decided_by: str
    cve_digest: str
    session_id: str | None
    created_at: str


@dataclass(frozen=True)
class LpeRecord:
    """An LPE assessment, made for one release of a branch."""

    cve_id: str
    branch: str
    revision: str
    findings: LpeFindings
    session_id: str | None
    created_at: str


type ExploitStatus = Literal["exploited", "unexploitable", "failed"]
type Evaluation = Literal["success", "failure"]
type Reflection = Literal["again", "never"]


@dataclass(frozen=True)
class Exploit:
    """How the work on an exploit for a CVE ended on the last affected release of a branch.

    ``outcome`` is the most a run proved on the device in every round: uid 0, or that and
    leaving the SELinux domain of an app. ``none`` is a crash at most. ``summary`` is the last
    word on it: the evaluator's, the reflection's, or why the rounds were used up.
    ``shell`` is the most a run as the shell user proved, in ``shell_runs`` runs: that is
    development, and it counts for nothing.
    """

    cve_id: str
    branch: str
    revision: str
    status: ExploitStatus
    rounds: int
    outcome: Outcome
    runs: int
    summary: str
    source: str
    materials: str
    ideas: tuple[str, ...]
    created_at: str
    shell_runs: int = 0
    shell: Outcome | None = None


@dataclass(frozen=True)
class Round:
    """One round of the work on an exploit: what its agent started, said, and was told.

    ``claimed`` is what the agent's last word said it achieved, and ``proved`` the most a run
    of the round proved on the device, as an app; ``shell`` is the most a run as the shell
    user proved, in ``shell_runs`` runs, which is development and counts for nothing.
    ``word`` is the agent's summary, or why there is none.
    """

    cve_id: str
    branch: str
    number: int
    starts: int
    closed: bool
    claimed: Outcome | None
    proved: Outcome | None
    runs: int
    word: str
    session_id: str | None
    evaluated: Evaluation | None
    verdict_note: str
    reflected: Reflection | None
    reflection_note: str
    shell_runs: int = 0
    shell: Outcome | None = None


@dataclass(frozen=True)
class ReportRow:
    """One CVE on one branch, as the report lists it."""

    cve_id: str
    title: str
    branch: str
    status: Status
    summary: str
    potential: Potential | None
    last_affected: str | None
    fixed: str | None
    exploit: ExploitStatus | None


_TABLES = """
CREATE TABLE IF NOT EXISTS cve (
    id TEXT PRIMARY KEY,
    rejected INTEGER NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    fixes TEXT NOT NULL,
    files TEXT NOT NULL,
    message_id TEXT NOT NULL,
    date TEXT NOT NULL,
    digest TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS release (
    branch TEXT NOT NULL,
    tag TEXT PRIMARY KEY,
    date TEXT NOT NULL,
    revision TEXT NOT NULL,
    build INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS judgment (
    cve_id TEXT NOT NULL REFERENCES cve(id),
    branch TEXT NOT NULL,
    revision TEXT NOT NULL,
    status TEXT NOT NULL,
    reason TEXT,
    confidence TEXT NOT NULL,
    summary TEXT NOT NULL,
    evidence TEXT NOT NULL,
    cve_digest TEXT NOT NULL,
    session_id TEXT,
    created_at TEXT NOT NULL,
    PRIMARY KEY (cve_id, branch, revision)
);
CREATE TABLE IF NOT EXISTS verdict (
    cve_id TEXT NOT NULL REFERENCES cve(id),
    branch TEXT NOT NULL,
    status TEXT NOT NULL,
    reason TEXT,
    confidence TEXT NOT NULL,
    summary TEXT NOT NULL,
    evidence TEXT NOT NULL,
    revision TEXT NOT NULL,
    last_affected TEXT,
    fixed TEXT,
    decided_by TEXT NOT NULL,
    cve_digest TEXT NOT NULL,
    session_id TEXT,
    created_at TEXT NOT NULL,
    PRIMARY KEY (cve_id, branch)
);
CREATE TABLE IF NOT EXISTS lpe (
    cve_id TEXT NOT NULL,
    branch TEXT NOT NULL,
    revision TEXT NOT NULL,
    potential TEXT NOT NULL,
    summary TEXT NOT NULL,
    preconditions TEXT NOT NULL,
    mitigations TEXT NOT NULL,
    evidence TEXT NOT NULL,
    session_id TEXT,
    created_at TEXT NOT NULL,
    PRIMARY KEY (cve_id, branch)
);
CREATE TABLE IF NOT EXISTS exploit (
    cve_id TEXT NOT NULL,
    branch TEXT NOT NULL,
    revision TEXT NOT NULL,
    status TEXT NOT NULL,
    rounds INTEGER NOT NULL,
    outcome TEXT NOT NULL,
    runs INTEGER NOT NULL,
    summary TEXT NOT NULL,
    source TEXT NOT NULL,
    materials TEXT NOT NULL,
    ideas TEXT NOT NULL,
    created_at TEXT NOT NULL,
    shell_runs INTEGER NOT NULL DEFAULT 0,
    shell TEXT,
    PRIMARY KEY (cve_id, branch)
);
CREATE TABLE IF NOT EXISTS exploit_round (
    cve_id TEXT NOT NULL,
    branch TEXT NOT NULL,
    round INTEGER NOT NULL,
    starts INTEGER NOT NULL,
    closed INTEGER NOT NULL,
    claimed TEXT,
    proved TEXT,
    runs INTEGER NOT NULL,
    word TEXT NOT NULL,
    session_id TEXT,
    evaluated TEXT,
    verdict_note TEXT NOT NULL,
    reflected TEXT,
    reflection_note TEXT NOT NULL,
    shell_runs INTEGER NOT NULL DEFAULT 0,
    shell TEXT,
    PRIMARY KEY (cve_id, branch, round)
);
CREATE TABLE IF NOT EXISTS backport (
    upstream TEXT NOT NULL,
    carrier TEXT NOT NULL,
    backport INTEGER NOT NULL,
    PRIMARY KEY (upstream, carrier)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS sync (
    name TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""
# With the raw knowledge: what agents at work recorded, and the passes of the review.
SCHEMA = _TABLES + RAW + TASKS

_CVE_COLUMNS = "id, rejected, title, description, fixes, files, message_id, date, digest"
_TRIAGE_COLUMNS = "status, reason, confidence, summary, evidence"
_JUDGMENT_COLUMNS = (
    f"cve_id, branch, revision, {_TRIAGE_COLUMNS}, cve_digest, session_id, created_at"
)
_VERDICT_COLUMNS = (
    f"cve_id, branch, {_TRIAGE_COLUMNS}, revision, last_affected, fixed, decided_by, cve_digest,"
    " session_id, created_at"
)
_LPE_COLUMNS = (
    "cve_id, branch, revision, potential, summary, preconditions, mitigations, evidence,"
    " session_id, created_at"
)


def _upsert(
    table: str, columns: Sequence[str], key: Sequence[str], untouched: Sequence[str] = ()
) -> str:
    """A statement that inserts a row into ``table`` or, where its ``key`` columns match one
    that is there, sets every column but those of the key and those in ``untouched``."""
    changed = [column for column in columns if column not in (*key, *untouched)]
    return (
        f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({', '.join('?' for _ in columns)}) "
        f"ON CONFLICT({', '.join(key)}) DO UPDATE SET "
        + ", ".join(f"{column} = excluded.{column}" for column in changed)
    )


def _json(value: object) -> str:
    return json.dumps(value)


def _items(text: object) -> list[Evidence]:
    return [Evidence(**item) for item in cast(list[dict[str, str]], json.loads(cast(str, text)))]


def _fixes(text: object) -> tuple[Fix, ...]:
    return tuple(Fix(**fix) for fix in cast(list[dict[str, str]], json.loads(cast(str, text))))


def _triage(
    status: object, reason: object, confidence: object, summary: object, evidence: object
) -> Triage:
    return Triage(
        cast(Status, status),
        cast(Reason | None, reason),
        cast(Confidence, confidence),
        cast(str, summary),
        _items(evidence),
    )


def _announcement(row: tuple[object, ...]) -> Announcement:
    id_, rejected, title, description, fixes, files, message_id, date, digest = row
    return Announcement(
        id=cast(str, id_),
        rejected=bool(rejected),
        title=cast(str, title),
        description=cast(str, description),
        fixes=_fixes(fixes),
        files=tuple(cast(list[str], json.loads(cast(str, files)))),
        message_id=cast(str, message_id),
        date=cast(str, date),
        digest=cast(str, digest),
    )


def _judgment(row: tuple[object, ...]) -> Judgment:
    cve_id, branch, revision, status, reason, confidence, summary, evidence, digest, session, at = (
        row
    )
    return Judgment(
        cast(str, cve_id),
        cast(str, branch),
        cast(str, revision),
        _triage(status, reason, confidence, summary, evidence),
        cast(str, digest),
        cast(str | None, session),
        cast(str, at),
    )


def _verdict(row: tuple[object, ...]) -> VerdictRecord:
    cve_id, branch, status, reason, confidence, summary, evidence = row[:7]
    revision, last_affected, fixed, by, digest, session, at = row[7:]
    return VerdictRecord(
        cast(str, cve_id),
        cast(str, branch),
        _triage(status, reason, confidence, summary, evidence),
        cast(str, revision),
        cast(str | None, last_affected),
        cast(str | None, fixed),
        cast(str, by),
        cast(str, digest),
        cast(str | None, session),
        cast(str, at),
    )


_EXPLOIT = (
    "cve_id, branch, revision, status, rounds, outcome, runs, summary, source, materials,"
    " ideas, created_at, shell_runs, shell"
)
_ROUND = (
    "cve_id, branch, round, starts, closed, claimed, proved, runs, word, session_id,"
    " evaluated, verdict_note, reflected, reflection_note, shell_runs, shell"
)


def _exploit(row: tuple[object, ...]) -> Exploit:
    (
        cve_id,
        branch,
        revision,
        status,
        rounds,
        outcome,
        runs,
        summary,
        source,
        materials,
        ideas,
        at,
        shell_runs,
        shell,
    ) = row
    return Exploit(
        cast(str, cve_id),
        cast(str, branch),
        cast(str, revision),
        cast(ExploitStatus, status),
        int(cast(int, rounds)),
        cast(Outcome, outcome),
        int(cast(int, runs)),
        cast(str, summary),
        cast(str, source),
        cast(str, materials),
        tuple(cast(list[str], json.loads(cast(str, ideas)))),
        cast(str, at),
        int(cast(int, shell_runs)),
        cast(Outcome | None, shell),
    )


def _values(record: Round) -> tuple[object, ...]:
    return (
        record.cve_id,
        record.branch,
        record.number,
        record.starts,
        record.closed,
        record.claimed,
        record.proved,
        record.runs,
        record.word,
        record.session_id,
        record.evaluated,
        record.verdict_note,
        record.reflected,
        record.reflection_note,
        record.shell_runs,
        record.shell,
    )


def _round(row: tuple[object, ...]) -> Round:
    (
        cve_id,
        branch,
        number,
        starts,
        closed,
        claimed,
        proved,
        runs,
        word,
        session,
        evaluated,
        verdict_note,
        reflected,
        reflection_note,
        shell_runs,
        shell,
    ) = row
    return Round(
        cast(str, cve_id),
        cast(str, branch),
        int(cast(int, number)),
        int(cast(int, starts)),
        bool(closed),
        cast(Outcome | None, claimed),
        cast(Outcome | None, proved),
        int(cast(int, runs)),
        cast(str, word),
        cast(str | None, session),
        cast(Evaluation | None, evaluated),
        cast(str, verdict_note),
        cast(Reflection | None, reflected),
        cast(str, reflection_note),
        int(cast(int, shell_runs)),
        cast(Outcome | None, shell),
    )


def _lpe(row: tuple[object, ...]) -> LpeRecord:
    (
        cve_id,
        branch,
        revision,
        potential,
        summary,
        preconditions,
        mitigations,
        evidence,
        session,
        at,
    ) = row
    return LpeRecord(
        cast(str, cve_id),
        cast(str, branch),
        cast(str, revision),
        LpeFindings(
            cast(Potential, potential),
            cast(str, summary),
            cast(str, preconditions),
            list(cast(list[str], json.loads(cast(str, mitigations)))),
            _items(evidence),
        ),
        cast(str | None, session),
        cast(str, at),
    )


SCHEMA_VERSION = "8"


def number(tag: str) -> int:
    """The N of a release tag, ``<branch>_rN``."""
    return int(tag.rpartition("_r")[2])


class Store:
    def __init__(self, path: str | PathLike[str]) -> None:
        self.path = Path(path)
        # The raw knowledge is reached through the same file, by lpexpert and by the server of
        # every agent.
        self.raw = Raw(self.path)
        # The queue of tasks is reached through the same file, by every command and by the
        # daemon.
        self.tasks = Tasks(self.path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.executescript(SCHEMA)
            # A file from another version of lpexpert has tables this one reads differently.
            version = db.execute("SELECT value FROM sync WHERE name = 'schema'").fetchone()
            if version is not None and version[0] != SCHEMA_VERSION:
                raise RuntimeError(
                    f"{self.path} has schema version {version[0]}, not {SCHEMA_VERSION}: "
                    "move the file away to start over"
                )
            db.execute(
                "INSERT INTO sync (name, value) VALUES ('schema', ?) "
                "ON CONFLICT(name) DO UPDATE SET value = excluded.value",
                (SCHEMA_VERSION,),
            )

    @contextmanager
    def _connect(self) -> Generator[sqlite3.Connection]:
        db = sqlite3.connect(self.path)
        try:
            with db:
                yield db
        finally:
            db.close()

    def sync_get(self, name: str) -> str | None:
        with self._connect() as db:
            row = db.execute("SELECT value FROM sync WHERE name = ?", (name,)).fetchone()
        return cast(str, row[0]) if row is not None else None

    def sync_set(self, name: str, value: str) -> None:
        with self._connect() as db:
            db.execute(
                "INSERT INTO sync (name, value) VALUES (?, ?) "
                "ON CONFLICT(name) DO UPDATE SET value = excluded.value",
                (name, value),
            )

    def save_announcements(self, records: Sequence[Announcement]) -> None:
        """Insert or replace; the latest announcement of a CVE wins."""
        rows = [
            (
                record.id,
                int(record.rejected),
                record.title,
                record.description,
                _json([asdict(fix) for fix in record.fixes]),
                _json(list(record.files)),
                record.message_id,
                record.date,
                record.digest,
            )
            for record in records
        ]
        with self._connect() as db:
            db.executemany(
                f"INSERT INTO cve ({_CVE_COLUMNS}) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET "
                "rejected = excluded.rejected, title = excluded.title, "
                "description = excluded.description, fixes = excluded.fixes, "
                "files = excluded.files, message_id = excluded.message_id, "
                "date = excluded.date, digest = excluded.digest",
                rows,
            )

    def announcement(self, cve_id: str) -> Announcement | None:
        announcements = self.announcements([cve_id])
        return announcements[0] if announcements else None

    def announcements(self, cve_ids: Sequence[str]) -> list[Announcement]:
        """The announcements of ``cve_ids`` that exist, in the order given."""
        found: dict[str, Announcement] = {}
        for at in range(0, len(cve_ids), 500):
            some = cve_ids[at : at + 500]
            marks = ", ".join("?" for _ in some)
            with self._connect() as db:
                rows = db.execute(
                    f"SELECT {_CVE_COLUMNS} FROM cve WHERE id IN ({marks})", some
                ).fetchall()
            found.update((cast(str, row[0]), _announcement(tuple(row))) for row in rows)
        return [found[cve_id] for cve_id in cve_ids if cve_id in found]

    def verdict(self, cve_id: str, branch: str) -> VerdictRecord | None:
        """The current verdict on ``branch``, or None when it has none or the record changed."""
        return self.verdicts(branch).get(cve_id)

    def verdicts(self, branch: str) -> dict[str, VerdictRecord]:
        """The current verdicts on ``branch`` by CVE: the ones whose CVE record is still the one
        they were made from."""
        with self._connect() as db:
            rows = db.execute(
                f"SELECT {_VERDICT_COLUMNS} FROM verdict v JOIN cve c ON c.id = v.cve_id "
                "WHERE v.branch = ? AND v.cve_digest = c.digest",
                (branch,),
            ).fetchall()
        return {cast(str, row[0]): _verdict(tuple(row)) for row in rows}

    def save_verdict(self, record: VerdictRecord) -> None:
        triage = record.triage
        with self._connect() as db:
            db.execute(
                f"INSERT INTO verdict ({_VERDICT_COLUMNS}) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?,"
                " ?, ?, ?, ?) "
                "ON CONFLICT(cve_id, branch) DO UPDATE SET status = excluded.status, "
                "reason = excluded.reason, confidence = excluded.confidence, "
                "summary = excluded.summary, evidence = excluded.evidence, "
                "revision = excluded.revision, last_affected = excluded.last_affected, "
                "fixed = excluded.fixed, decided_by = excluded.decided_by, "
                "cve_digest = excluded.cve_digest, session_id = excluded.session_id, "
                "created_at = excluded.created_at",
                (
                    record.cve_id,
                    record.branch,
                    triage.status,
                    triage.reason,
                    triage.confidence,
                    triage.summary,
                    _json([asdict(item) for item in triage.evidence]),
                    record.revision,
                    record.last_affected,
                    record.fixed,
                    record.decided_by,
                    record.cve_digest,
                    record.session_id,
                    record.created_at,
                ),
            )

    def judgments(self, branch: str) -> dict[tuple[str, str], Judgment]:
        """What agents decided on ``branch``, by CVE and revision, for CVE records that are
        still the ones they were decided on."""
        with self._connect() as db:
            rows = db.execute(
                f"SELECT {_JUDGMENT_COLUMNS} FROM judgment j JOIN cve c ON c.id = j.cve_id "
                "WHERE j.branch = ? AND j.cve_digest = c.digest",
                (branch,),
            ).fetchall()
        return {(cast(str, row[0]), cast(str, row[2])): _judgment(tuple(row)) for row in rows}

    def save_judgment(self, record: Judgment) -> None:
        triage = record.triage
        with self._connect() as db:
            db.execute(
                f"INSERT INTO judgment ({_JUDGMENT_COLUMNS}) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
                " ON CONFLICT(cve_id, branch, revision) DO UPDATE SET status = excluded.status, "
                "reason = excluded.reason, confidence = excluded.confidence, "
                "summary = excluded.summary, evidence = excluded.evidence, "
                "cve_digest = excluded.cve_digest, session_id = excluded.session_id, "
                "created_at = excluded.created_at",
                (
                    record.cve_id,
                    record.branch,
                    record.revision,
                    triage.status,
                    triage.reason,
                    triage.confidence,
                    triage.summary,
                    _json([asdict(item) for item in triage.evidence]),
                    record.cve_digest,
                    record.session_id,
                    record.created_at,
                ),
            )

    def lpe(self, cve_id: str, branch: str) -> LpeRecord | None:
        return self.lpes(branch).get(cve_id)

    def lpes(self, branch: str) -> dict[str, LpeRecord]:
        """The LPE assessments of ``branch`` by CVE."""
        with self._connect() as db:
            rows = db.execute(
                f"SELECT {_LPE_COLUMNS} FROM lpe WHERE branch = ?", (branch,)
            ).fetchall()
        return {cast(str, row[0]): _lpe(tuple(row)) for row in rows}

    def drop_lpe(self, cve_id: str, branch: str) -> None:
        with self._connect() as db:
            db.execute("DELETE FROM lpe WHERE cve_id = ? AND branch = ?", (cve_id, branch))

    def save_lpe(self, record: LpeRecord) -> None:
        findings = record.findings
        with self._connect() as db:
            db.execute(
                f"INSERT INTO lpe ({_LPE_COLUMNS}) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(cve_id, branch) DO UPDATE SET revision = excluded.revision, "
                "potential = excluded.potential, summary = excluded.summary, "
                "preconditions = excluded.preconditions, mitigations = excluded.mitigations, "
                "evidence = excluded.evidence, session_id = excluded.session_id, "
                "created_at = excluded.created_at",
                (
                    record.cve_id,
                    record.branch,
                    record.revision,
                    findings.potential,
                    findings.summary,
                    findings.preconditions,
                    _json(list(findings.mitigations)),
                    _json([asdict(item) for item in findings.evidence]),
                    record.session_id,
                    record.created_at,
                ),
            )

    def exploits(self, branch: str) -> dict[str, Exploit]:
        """What became of the exploit of every CVE tried on ``branch``, by CVE."""
        with self._connect() as db:
            rows = db.execute(
                f"SELECT {_EXPLOIT} FROM exploit WHERE branch = ?", (branch,)
            ).fetchall()
        return {cast(str, row[0]): _exploit(tuple(row)) for row in rows}

    def tried(self, cve_id: str) -> list[Exploit]:
        """How the work on the exploit of one CVE ended on every branch it was tried on, the
        oldest first."""
        with self._connect() as db:
            rows = db.execute(
                f"SELECT {_EXPLOIT} FROM exploit WHERE cve_id = ? ORDER BY created_at, branch",
                (cve_id,),
            ).fetchall()
        return [_exploit(tuple(row)) for row in rows]

    def save_exploit(self, record: Exploit) -> None:
        with self._connect() as db:
            db.execute(
                _upsert("exploit", _EXPLOIT.split(", "), ("cve_id", "branch")),
                (
                    record.cve_id,
                    record.branch,
                    record.revision,
                    record.status,
                    record.rounds,
                    record.outcome,
                    record.runs,
                    record.summary,
                    record.source,
                    record.materials,
                    _json(list(record.ideas)),
                    record.created_at,
                    record.shell_runs,
                    record.shell,
                ),
            )

    def rounds(self, cve_id: str, branch: str) -> list[Round]:
        """The rounds of the work on the exploit of a CVE on a branch, in order."""
        with self._connect() as db:
            rows = db.execute(
                f"SELECT {_ROUND} FROM exploit_round WHERE cve_id = ? AND branch = ?"
                " ORDER BY round",
                (cve_id, branch),
            ).fetchall()
        return [_round(tuple(row)) for row in rows]

    def start_round(self, cve_id: str, branch: str, number: int) -> Round:
        """Note that the agent of round ``number`` was started once more, from scratch: what an
        earlier start left of that round no longer counts."""
        with self._connect() as db:
            db.execute(
                "INSERT INTO exploit_round (cve_id, branch, round, starts, closed, runs, word,"
                " verdict_note, reflection_note)"
                " VALUES (?, ?, ?, 1, 0, 0, '', '', '') "
                "ON CONFLICT(cve_id, branch, round) DO UPDATE SET starts = starts + 1,"
                " closed = 0, claimed = NULL, proved = NULL, runs = 0, shell_runs = 0,"
                " shell = NULL, word = '',"
                " session_id = NULL, evaluated = NULL, verdict_note = '',"
                " reflected = NULL, reflection_note = ''",
                (cve_id, branch, number),
            )
            row = db.execute(
                f"SELECT {_ROUND} FROM exploit_round WHERE cve_id = ? AND branch = ? AND round = ?",
                (cve_id, branch, number),
            ).fetchone()
        return _round(tuple(row))

    def save_round(self, record: Round) -> None:
        """Write what a round came to. How often its agent was started stays as it is."""
        with self._connect() as db:
            db.execute(
                _upsert(
                    "exploit_round", _ROUND.split(", "), ("cve_id", "branch", "round"), ("starts",)
                ),
                _values(record),
            )

    def awaiting_exploit(self, branch: str, potentials: Sequence[Potential]) -> list[str]:
        """The CVEs whose verdict on ``branch`` is affected and assessed at one of
        ``potentials``, and that have no exploit, newest first."""
        marks = ", ".join("?" for _ in potentials)
        with self._connect() as db:
            rows = db.execute(
                "SELECT c.id FROM cve c JOIN verdict v ON v.cve_id = c.id "
                "JOIN lpe l ON l.cve_id = c.id AND l.branch = v.branch "
                "WHERE v.branch = ? AND v.cve_digest = c.digest AND v.status = 'affected' "
                f"AND l.potential IN ({marks}) AND NOT EXISTS ("
                "SELECT 1 FROM exploit e WHERE e.cve_id = c.id AND e.branch = v.branch) "
                "ORDER BY c.date DESC, c.id",
                (branch, *potentials),
            ).fetchall()
        return [cast(str, row[0]) for row in rows]

    def pending(self, branch: str) -> list[Announcement]:
        """Announcements without a verdict for ``branch`` that matches their current record,
        newest first."""
        with self._connect() as db:
            rows = db.execute(
                f"SELECT {_CVE_COLUMNS} FROM cve c WHERE c.rejected = 0 AND NOT EXISTS ("
                "SELECT 1 FROM verdict v "
                "WHERE v.cve_id = c.id AND v.branch = ? AND v.cve_digest = c.digest) "
                "ORDER BY date DESC, id",
                (branch,),
            ).fetchall()
        return [_announcement(tuple(row)) for row in rows]

    def unassessed(self, branch: str) -> list[Announcement]:
        """Announcements whose current verdict for ``branch`` is affected and has no LPE
        assessment, because the run that made the verdict stopped or the assessment failed."""
        with self._connect() as db:
            rows = db.execute(
                f"SELECT {_CVE_COLUMNS} FROM cve c JOIN verdict v ON v.cve_id = c.id "
                "WHERE v.branch = ? AND v.cve_digest = c.digest AND v.status = 'affected' "
                "AND NOT EXISTS (SELECT 1 FROM lpe l WHERE l.cve_id = c.id AND l.branch = ?) "
                "ORDER BY c.date DESC, c.id",
                (branch, branch),
            ).fetchall()
        return [_announcement(tuple(row)) for row in rows]

    def save_backports(self, rows: Iterable[tuple[str, str, bool]]) -> None:
        """Remember the upstream commits that commits of the ACK clone name."""
        with self._connect() as db:
            db.executemany(
                "INSERT INTO backport (upstream, carrier, backport) VALUES (?, ?, ?) "
                "ON CONFLICT(upstream, carrier) DO UPDATE SET "
                "backport = MAX(backport, excluded.backport)",
                tuple((upstream, carrier, int(backport)) for upstream, carrier, backport in rows),
            )

    def backports(self) -> list[tuple[str, str, bool]]:
        """Each upstream commit with a commit of the clone that names it, and whether that
        commit is a backport of it."""
        with self._connect() as db:
            rows = db.execute("SELECT upstream, carrier, backport FROM backport").fetchall()
        return [
            (cast(str, upstream), cast(str, carrier), bool(backport))
            for upstream, carrier, backport in rows
        ]

    def namers(self, prefix: str) -> list[tuple[str, str, bool]]:
        """The commits whose message names a commit spelled ``prefix*``: the commit each
        names, the commit that names it, and whether the latter is a backport of the former."""
        with self._connect() as db:
            rows = db.execute(
                "SELECT upstream, carrier, backport FROM backport WHERE upstream GLOB ?",
                (f"{prefix}*",),
            ).fetchall()
        return [
            (cast(str, upstream), cast(str, carrier), bool(backport))
            for upstream, carrier, backport in rows
        ]

    def watched(self) -> set[str]:
        """Every commit whose place in the history of a branch can be asked about: the commits
        of the clone that name another, the commits they name in full, and the commits the
        announcements list."""
        with self._connect() as db:
            rows = db.execute(
                "SELECT carrier FROM backport UNION SELECT upstream FROM backport "
                "WHERE length(upstream) = 40"
            ).fetchall()
            listed = db.execute("SELECT fixes FROM cve").fetchall()
        watched = {cast(str, row[0]) for row in rows}
        for (fixes,) in listed:
            for fix in cast(list[dict[str, str]], json.loads(cast(str, fixes))):
                watched.update(
                    fix[key] for key in ("introduced_commit", "fixed_commit") if fix.get(key)
                )
        return watched

    def releases(self, branch: str) -> list[Release]:
        """The releases of ``branch``, oldest first."""
        with self._connect() as db:
            rows = db.execute(
                "SELECT tag, date, revision, build FROM release WHERE branch = ?", (branch,)
            ).fetchall()
        found = [
            Release(cast(str, tag), cast(str, date), cast(str, commit), int(build))
            for tag, date, commit, build in rows
        ]
        return sorted(found, key=lambda release: number(release.tag))

    def save_releases(self, branch: str, releases: Sequence[Release]) -> None:
        """Replace the releases of ``branch``."""
        with self._connect() as db:
            db.execute("DELETE FROM release WHERE branch = ?", (branch,))
            db.executemany(
                "INSERT INTO release (branch, tag, date, revision, build) VALUES (?, ?, ?, ?, ?)",
                [(branch, *asdict(release).values()) for release in releases],
            )

    def attention(self, branches: Sequence[str]) -> list[ReportRow]:
        """The CVEs on ``branches`` that need a look, affected or uncertain, newest first."""
        marks = ", ".join("?" for _ in branches)
        with self._connect() as db:
            rows = db.execute(
                "SELECT v.cve_id, c.title, v.branch, v.status, v.summary, l.potential, "
                "v.last_affected, v.fixed, e.status "
                "FROM verdict v JOIN cve c ON c.id = v.cve_id "
                "LEFT JOIN lpe l ON l.cve_id = v.cve_id AND l.branch = v.branch "
                "LEFT JOIN exploit e ON e.cve_id = v.cve_id AND e.branch = v.branch "
                "WHERE v.cve_digest = c.digest AND c.rejected = 0 "
                f"AND v.status IN ('affected', 'uncertain') "
                f"AND v.branch IN ({marks}) ORDER BY c.date DESC, v.cve_id, v.branch",
                tuple(branches),
            ).fetchall()
        return [
            ReportRow(
                cast(str, cve_id),
                cast(str, title),
                cast(str, branch),
                cast(Status, status),
                cast(str, summary),
                cast(Potential | None, potential),
                cast(str | None, last_affected),
                cast(str | None, fixed),
                cast(ExploitStatus | None, tried),
            )
            for cve_id, title, branch, status, summary, potential, last_affected, fixed, tried in rows
        ]

    def counts(self, branches: Sequence[str]) -> dict[tuple[str, str], int]:
        """How many current verdicts each branch has per status."""
        marks = ", ".join("?" for _ in branches)
        with self._connect() as db:
            rows = db.execute(
                "SELECT v.branch, v.status, COUNT(*) FROM verdict v JOIN cve c ON c.id = v.cve_id "
                f"WHERE v.cve_digest = c.digest AND c.rejected = 0 AND v.branch IN ({marks}) "
                "GROUP BY v.branch, v.status",
                tuple(branches),
            ).fetchall()
        return {
            (cast(str, branch), cast(str, status)): int(count) for branch, status, count in rows
        }

    def assigned(self) -> int:
        with self._connect() as db:
            row = db.execute("SELECT COUNT(*) FROM cve WHERE rejected = 0").fetchone()
        return int(cast(tuple[int], row)[0])
