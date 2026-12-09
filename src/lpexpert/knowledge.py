"""The knowledge of the project, in its repository under `knowledge/`: what is known in general
about exploiting kernels, and what agents learned about kernels, images and machines by running
code on them. Also the raw knowledge, in the store, which the agents at work record through the
MCP server here: an agent reads a document as it is and proposes a change, and the review alone
writes the knowledge, through the same server."""

import argparse
import difflib
import fcntl
import hashlib
import io
import json
import os
import re
import shutil
import sqlite3
import sys
from collections.abc import Callable, Generator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any, TextIO, cast

from pydantic import BaseModel, ConfigDict, Field

ROOT = Path(__file__).resolve().parents[2] / "knowledge"
# The layers of the knowledge: the general ways of exploiting kernels, one document to an idea,
# with an index; and what running code showed about the kernel of one release, about one Android
# image, and about one machine, one directory to a release, an image and a machine.
EXPLOIT = Path("exploit")
KERNEL = Path("kernel")
ANDROID = Path("android")
DEVICE = Path("device")
LAYERS = (EXPLOIT, KERNEL, ANDROID, DEVICE)
INDEX = "index.md"
# How a document is named, how a directory of the tree is named, and the hash that makes a
# document instead of changing it.
NAME = re.compile(r"[a-z0-9][a-z0-9-]*\.md")
PLACE = re.compile(r"[a-z0-9][a-z0-9._-]*")
NEW = "new"
PROTOCOL = "2025-06-18"
# What a document of the knowledge never says, because it is read by the agents of other
# CVEs and of other runs: a CVE, and a run or a round by its number. The rest of what stays
# out (an exploit's roles, its stages, a chain) takes judgement and is in the prompts.
# `runs 2.1 s` and `runs 50 %` are measurements, not the work's numbers. `runs 3 threads` is
# caught too: the refusal quotes the line, and "has 3 threads" says it as well. `3 of 4 runs`
# is a count of the work's runs: how often something came off is said as a rate.
WORK = re.compile(
    r"CVE-\d{4}-\d+"
    r"|\b[Rr]uns? \d+(?![.\d]|\s*(?:%|percent|us\b|ms\b|ns\b|s\b))(?: (?:to|and|through) \d+)?"
    r"|\b\d+ (?:of \d+ )?[Rr]uns?\b"
    r"|\b[Rr]ounds? \d+\b"
    r"|\bthe \d+(?:st|nd|rd|th) run\b"
)
# The roles of the agents that record entries of the raw knowledge, and the states an entry is
# in: open while the step that wrote it is at work, queued for the review, reviewed.
ROLES = ("exploit agent", "evaluator", "reflection")
# What the file naming an agent holds as words: the CVE, the branch, and the three places.
NAMED = ("cve_id", "branch", "tag", "image", "device")
OPEN, QUEUED, REVIEWED = "open", "queued", "reviewed"


REVIEW, LOOK = "review", "look"
WRITTEN, DROPPED = "written", "dropped"


class KnowledgeSettings(BaseModel):
    """The `[knowledge]` section of the configuration."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    # The machine the knowledge is kept for: its directory under `knowledge/device/`.
    device: str = Field(
        default="emulator/lpexpert", pattern=rf"^{PLACE.pattern}(?:/{PLACE.pattern})*$"
    )
    # After this many documents of the knowledge are made or revised, the review reads them
    # again whole.
    check: int = Field(default=10, ge=1)


class Refused(Exception):
    """What is wrong with what an agent asked of the knowledge; for the agent to read."""


@dataclass(frozen=True)
class Document:
    """A document of the knowledge: where it lies under the root, and as it is."""

    path: str
    hash: str
    text: str


@dataclass(frozen=True)
class Hunk:
    """One hunk of a diff: the lines it takes out and the lines it puts in their place, without
    their markers; and where the diff says the first of the old ones lies, when it says."""

    old: list[str]
    new: list[str]
    at: int | None


@dataclass(frozen=True)
class Proposal:
    """A change an agent at work proposes to a document: the document, the hash of its content
    when the proposal was made, the diff, and what the diff comes to."""

    path: str
    base: str
    diff: str
    text: str


@dataclass(frozen=True)
class Author:
    """Who recorded an entry of the raw knowledge: the role of the agent, the case and the
    round it worked in, and the kernel release, the Android image and the machine it worked
    on, which name where in the knowledge what it recorded belongs. The runs behind what it
    recorded are with the materials of that round."""

    role: str
    cve_id: str
    branch: str
    round: int
    tag: str
    image: str
    device: str

    def __str__(self) -> str:
        return f"the {self.role} of {self.cve_id} on {self.branch}, round {self.round}"

    def places(self) -> str:
        """The three directories of the knowledge the facts of this author's case belong to."""
        return f"`kernel/{self.tag}/`, `android/{self.image}/` and `device/{self.device}/`"


@dataclass(frozen=True)
class Change:
    """An amendment of an entry: who made it, when, and the diff from the text before."""

    author: Author
    at: str
    diff: str


@dataclass(frozen=True)
class Entry:
    """One entry of the raw knowledge: what an agent recorded, with its author and its time,
    and what the review made of it. ``text`` is None once reviewed, since an entry leaves the
    raw knowledge then; ``path``, ``base`` and ``diff`` are set for a proposal alone."""

    id: int
    author: Author
    subject: str
    layer: str | None
    path: str | None
    base: str | None
    diff: str | None
    text: str | None
    changes: tuple[Change, ...]
    state: str
    review: int | None
    outcome: str | None
    documents: tuple[str, ...]
    note: str | None
    created_at: str
    reviewed_at: str | None


@dataclass(frozen=True)
class Verdict:
    """What the review made of one entry: written into the documents named, or dropped, and
    why."""

    outcome: str
    documents: Sequence[str] = ()
    note: str = ""


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _general(path: str, text: str) -> None:
    """Refuse a document that speaks of a CVE or of a run or a round by its number: the
    knowledge is read by the agents of other CVEs, and what one of them did is not its
    subject. Says what was found, and how to say it instead."""
    for number, line in enumerate(text.splitlines(), start=1):
        found = WORK.search(line)
        if found is not None:
            raise Refused(
                f'`{path}` line {number} says "{found[0]}": a document of the knowledge'
                " names no CVE and no run or round by its number. Say what was measured, as"
                " what, with what, and what it came to, and leave out the work that showed"
                " it; what belongs to one CVE alone stays in the notes of that CVE."
            )


def described(document: Path) -> str:
    """The line the index holds for a document: its title, a link, and its first paragraph."""
    lines = document.read_text().splitlines()
    title = lines[0].removeprefix("# ").strip() if lines else document.stem
    paragraph: list[str] = []
    for line in lines[1:]:
        if not line.strip():
            if paragraph:
                break
            continue
        paragraph.append(line.strip())
    after = f": {' '.join(paragraph)}" if paragraph else ""
    return f"[{title}]({document.name}){after}"


def _next(index: Path) -> int:
    """The number the index gives its next line: one more than its last."""
    numbered = [
        int(line.split(".", 1)[0]) for line in index.read_text().splitlines() if line[:1].isdigit()
    ]
    return max(numbered, default=0) + 1


def parsed(diff: str) -> tuple[str, list[Hunk]]:
    """The document a unified diff names, and its hunks. A hunk's lines are those after its
    `@@` line; the numbers of that line are a hint alone."""
    lines = diff.splitlines()
    while lines and not lines[-1].strip():
        lines.pop()
    path: str | None = None
    hunks: list[Hunk] = []
    old: list[str] | None = None
    new: list[str] = []
    at: int | None = None
    for line in lines:
        line = line.removesuffix("\r")
        if line.startswith(("--- ", "+++ ")):
            named = re.sub(r"^[ab]/", "", line[4:].split("\t")[0].strip())
            if named == "/dev/null":
                continue
            if path is not None and path != named:
                raise Refused(f"the diff names two documents, `{path}` and `{named}`")
            path = named
        elif line.startswith("@@"):
            if old is not None:
                hunks.append(Hunk(old, new, at))
            old, new = [], []
            found = re.match(r"@@ -(\d+)", line)
            at = int(found[1]) - 1 if found else None
        elif old is not None and line[:1] in (" ", "", "-", "+"):
            if line[:1] in (" ", ""):
                old.append(line[1:])
                new.append(line[1:])
            elif line[0] == "-":
                old.append(line[1:])
            else:
                new.append(line[1:])
        elif line.startswith(("\\", "diff ", "index ", "new file mode", "deleted file mode")):
            continue
        else:
            raise Refused(f"this line of the diff belongs to no hunk: `{line[:80]}`")
    if old is not None:
        hunks.append(Hunk(old, new, at))
    if path is None:
        raise Refused(
            "the diff names no document: it begins with `--- a/<path>` and `+++ b/<path>`"
        )
    return path, hunks


def applied(text: str, hunks: Sequence[Hunk]) -> str:
    """``text`` with the ``hunks`` applied, each where its old lines are found as whole lines
    and not where the diff says they lie: a document changes between a diff's being written
    and its being applied. A hunk is found once, or of many places the nearest to where the
    diff says; one that is not found changes nothing."""
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    after = 0
    for number, hunk in enumerate(hunks, start=1):
        old, new = hunk.old, hunk.new
        if not old and lines:
            raise Refused(f"hunk {number} only adds lines: say where, with the lines around them")
        found = [
            at for at in range(after, len(lines) - len(old) + 1) if lines[at : at + len(old)] == old
        ]
        if not found:
            where = f", starting with `{old[0][:80]}`" if old else ""
            raise Refused(f"hunk {number}: its lines are not in the document{where}")
        if len(found) > 1:
            if hunk.at is None:
                raise Refused(
                    f"hunk {number}: its lines are in the document {len(found)} times, and the"
                    " diff does not say where: give more of the lines around them"
                )
            hinted = hunk.at
            found.sort(key=lambda place: abs(place - hinted))
        lines[found[0] : found[0] + len(old)] = new
        after = found[0] + len(new)
    return "\n".join(lines) + "\n"


def _difference(before: str, after: str) -> str:
    """The unified diff of two texts, its hunks alone."""
    lines = difflib.unified_diff(before.splitlines(), after.splitlines(), lineterm="", n=3)
    return "".join(f"{line}\n" for line in list(lines)[2:])


class Knowledge:
    """The knowledge tree, at ``root``: that of the repository unless said otherwise."""

    def __init__(self, root: Path = ROOT) -> None:
        self.root = root.resolve()

    def _alone[T](self, write: Callable[[], T]) -> T:
        """What ``write`` comes to, with the knowledge to one writer at a time in whatever
        process: the review's server and a hand edit do not know of each other."""
        held = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY)
        try:
            fcntl.flock(held, fcntl.LOCK_EX)
            return write()
        finally:
            os.close(held)

    @staticmethod
    def _write(place: Path, text: str) -> None:
        """Put ``text`` at ``place`` in one step, by a new file renamed over the old: a reader
        never sees half of a document."""
        place.parent.mkdir(parents=True, exist_ok=True)
        temporary = place.with_name(f".{place.name}.new")
        temporary.write_text(text)
        temporary.chmod(0o644)
        temporary.replace(place)

    def place(self, path: str) -> Path:
        """Where the document an agent names lies, or ``Refused`` when that is no document of
        the knowledge, or a link is in the way."""
        pure = PurePosixPath(path)
        parts = pure.parts
        layers = tuple(layer.as_posix() for layer in LAYERS)
        named = (
            len(parts) >= 2
            and parts[0] in layers
            and NAME.fullmatch(parts[-1]) is not None
            and all(PLACE.fullmatch(part) for part in parts[1:-1])
            and (len(parts) == 2 if parts[0] == EXPLOIT.as_posix() else len(parts) >= 3)
            and pure.as_posix() == path
        )
        if not named:
            raise Refused(
                f"`{path}` is not a document of the knowledge: that is `exploit/<name>.md`,"
                " `kernel/<release>/<name>.md`, `android/<image>/<name>.md` or"
                " `device/<device>/<name>.md`, its name lowercase with hyphens"
            )
        place = self.root.joinpath(*parts)
        if place.resolve() != place:
            raise Refused(f"`{path}` is reached through a link, and is not written")
        return place

    def read(self, path: str) -> Document:
        """A document as it is, with the hash of its content."""
        place = self.place(path)
        try:
            data = place.read_bytes()
        except FileNotFoundError:
            raise Refused(f"there is no document `{path}`") from None
        return Document(path, _digest(data), data.decode())

    def hashes(self) -> dict[str, str]:
        """Every document of the tree with the hash of its content, by its path under the
        root: what tells whether a document changed while an agent worked."""
        return {
            path.relative_to(self.root).as_posix(): _digest(path.read_bytes())
            for path in sorted(self.root.rglob("*.md"))
        }

    def _changed(self, hash: str, diff: str) -> tuple[str, str, str, bool]:
        """The document a ``diff`` names, the hash of its content as it is, what the diff makes
        of it, and whether it makes the document. Refused when the hash is not the document's,
        when a hunk is not found, or when nothing would be left; the gate is not applied here."""
        path, hunks = parsed(diff)
        try:
            data = self.place(path).read_bytes()
        except FileNotFoundError:
            data = None
        if data is None:
            if hash != NEW:
                raise Refused(f"there is no document `{path}`: send `{NEW}` as the hash to make it")
            revised, base, made = applied("", hunks), NEW, True
        else:
            if hash == NEW:
                raise Refused(f"`{path}` exists already: read it, and revise it")
            digest = _digest(data)
            if digest != hash:
                raise Refused(
                    f"`{path}` has changed since it was read, and its hash is now {digest}:"
                    " read it again, and revise that"
                )
            revised, base, made = applied(data.decode(), hunks), hash, False
        if not revised.strip():
            raise Refused("the diff would leave the document empty")
        return path, base, revised, made

    def revise(self, hash: str, diff: str) -> Document:
        """Change the document the ``diff`` names with the diff, and only while the document
        still has the content whose hash is ``hash``; with ``NEW`` for the hash, make it. This is
        the one way the knowledge changes: comparing the hash with writing the document is one
        step, a document that names a CVE or a run by its number is refused, and a document
        made under `exploit/` gets its line in the index."""

        def change() -> Document:
            path, _, revised, made = self._changed(hash, diff)
            _general(path, revised)
            place = self.place(path)
            self._write(place, revised)
            index = place.parent / INDEX
            if made and place.parent == self.root / EXPLOIT and place.name != INDEX:
                assert index.is_file(), f"{EXPLOIT / INDEX} is the knowledge's index"
                self._write(
                    index,
                    f"{index.read_text().rstrip()}\n{_next(index)}. {described(place)}\n",
                )
            return Document(path, _digest(revised.encode()), revised)

        return self._alone(change)

    def proposal(self, hash: str, diff: str) -> Proposal:
        """What an agent at work would change in a document: the diff is placed against the
        document as it is, and nothing is written. What the knowledge lacks altogether is not
        proposed: an agent records it, and the review makes the document."""
        if hash == NEW:
            raise Refused(
                "an agent at work makes no document: record what a run showed as an entry, and"
                " the review makes the document from it"
            )
        path, base, text, _ = self._alone(lambda: self._changed(hash, diff))
        return Proposal(path, base, diff, text)

    def remove(self, path: str) -> None:
        """Take a document out of the knowledge; a document of `exploit/` takes its line of
        the index with it."""

        def take() -> None:
            place = self.place(path)
            if place == self.root / EXPLOIT / INDEX:
                raise Refused(f"`{path}` is the index of the exploit knowledge, and stays")
            if not place.is_file():
                raise Refused(f"there is no document `{path}`")
            place.unlink()
            index = place.parent / INDEX
            if place.parent == self.root / EXPLOIT and place.name != INDEX:
                assert index.is_file(), f"{EXPLOIT / INDEX} is the knowledge's index"
                kept = [
                    line
                    for line in index.read_text().splitlines()
                    if f"]({place.name})" not in line
                ]
                self._write(index, "".join(f"{line}\n" for line in kept))

        self._alone(take)

    def lend(self, directory: Path) -> None:
        """Put a copy of the knowledge into an agent's working directory, as `knowledge/`."""
        assert self.root.is_dir(), f"{self.root} is not the knowledge"
        lent = directory / "knowledge"
        shutil.rmtree(lent, ignore_errors=True)
        shutil.copytree(self.root, lent)

    def tell(self, tag: str, image: str, device: str) -> str:
        """What an agent is told of the knowledge for a case: a section of its prompt naming
        the directories of the case, saying what each holds, and pointing at the other releases
        of the branch."""
        held = [
            f"- `knowledge/{area.as_posix()}/` holds what running code showed about the {what}."
            f" It {self._held(area)}."
            for area, what in (
                (KERNEL / tag, "GKI kernel of this release"),
                (ANDROID / image, "Android image every release of this branch runs in"),
                (
                    DEVICE / device,
                    "machine the two run on, an emulator: how long things take on it, how often"
                    " a race is won on it, and what the test bed gives away",
                ),
            )
        ]
        branch = tag.rsplit("_r", 1)[0]
        others = sorted(
            path.name
            for path in (self.root / KERNEL).glob("*/")
            if path.name != tag
            and path.name.rsplit("_r", 1)[0] == branch
            and any(path.glob("*.md"))
        )
        if others:
            names = ", ".join(f"`knowledge/kernel/{name}/`" for name in others)
            verb = "holds" if len(others) == 1 else "hold"
            held.append(
                f"- {names} {verb} what was learned on other releases of this branch. A release"
                " changes little, so what was measured there mostly holds on this one: check in"
                " a run whatever you lean on."
            )
        return KNOWLEDGE.format(held="\n".join(held))

    def _held(self, area: Path) -> str:
        """What a directory of the tree holds, for the prompt."""
        count = len(list((self.root / area).glob("*.md")))
        if not count:
            return "holds nothing yet: no agent has written about it"
        return f"holds {count} document{'s' if count != 1 else ''}"


RAW = """
CREATE TABLE IF NOT EXISTS knowledge_entry (
    id INTEGER PRIMARY KEY,
    role TEXT NOT NULL,
    cve_id TEXT NOT NULL,
    branch TEXT NOT NULL,
    round INTEGER NOT NULL,
    tag TEXT NOT NULL,
    image TEXT NOT NULL,
    device TEXT NOT NULL,
    subject TEXT NOT NULL,
    layer TEXT,
    path TEXT,
    base TEXT,
    diff TEXT,
    text TEXT,
    changes TEXT NOT NULL,
    state TEXT NOT NULL,
    review INTEGER,
    outcome TEXT,
    documents TEXT NOT NULL,
    note TEXT,
    created_at TEXT NOT NULL,
    reviewed_at TEXT
);
CREATE TABLE IF NOT EXISTS knowledge_review (
    id INTEGER PRIMARY KEY,
    session_id TEXT,
    kind TEXT NOT NULL,
    taken TEXT NOT NULL,
    started_at TEXT NOT NULL,
    ended_at TEXT
);
"""

_ENTRY = (
    "id, role, cve_id, branch, round, tag, image, device, subject, layer, path, base, diff,"
    " text, changes, state, review, outcome, documents, note, created_at, reviewed_at"
)


def _author(
    role: object,
    cve_id: object,
    branch: object,
    number: object,
    tag: object,
    image: object,
    device: object,
) -> Author:
    return Author(
        cast(str, role),
        cast(str, cve_id),
        cast(str, branch),
        cast(int, number),
        cast(str, tag),
        cast(str, image),
        cast(str, device),
    )


def _of(found: Mapping[str, Any]) -> Author:
    """The author a JSON object holds: of an amendment, or of the file lpexpert writes."""
    return _author(
        found["role"],
        found["cve_id"],
        found["branch"],
        found["round"],
        found["tag"],
        found["image"],
        found["device"],
    )


def _change(item: object) -> Change:
    found = cast(dict[str, Any], item)
    return Change(_of(found), cast(str, found["at"]), cast(str, found["diff"]))


def _as_json(change: Change) -> dict[str, object]:
    return {**asdict(change.author), "at": change.at, "diff": change.diff}


def _entry(row: tuple[object, ...]) -> Entry:
    (
        id,
        role,
        cve_id,
        branch,
        number,
        tag,
        image,
        device,
        subject,
        layer,
        path,
        base,
        diff,
        text,
        changes,
        state,
        review,
        outcome,
        documents,
        note,
        created_at,
        reviewed_at,
    ) = row
    return Entry(
        cast(int, id),
        _author(role, cve_id, branch, number, tag, image, device),
        cast(str, subject),
        cast(str | None, layer),
        cast(str | None, path),
        cast(str | None, base),
        cast(str | None, diff),
        cast(str | None, text),
        tuple(_change(item) for item in cast(list[object], json.loads(cast(str, changes)))),
        cast(str, state),
        cast(int | None, review),
        cast(str | None, outcome),
        tuple(cast(list[str], json.loads(cast(str, documents)))),
        cast(str | None, note),
        cast(str, created_at),
        cast(str | None, reviewed_at),
    )


class Raw:
    """The raw knowledge, a row per entry in the store's file. A connection is opened per
    call, so the server of any agent and lpexpert itself use it at once."""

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

    def record(
        self,
        author: Author,
        subject: str,
        text: str,
        layer: str | None,
        proposal: Proposal | None = None,
    ) -> int:
        """A new entry, open while the step that wrote it is at work; return its id. A
        proposal is an entry on a document, with the hash it was made from and the diff, and
        the document's layer for its own."""
        with self._db() as db:
            done = db.execute(
                "INSERT INTO knowledge_entry (role, cve_id, branch, round, tag, image, device,"
                " subject, layer, path, base, diff, text, changes, state, documents,"
                " created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '[]', ?, '[]', ?)",
                (
                    author.role,
                    author.cve_id,
                    author.branch,
                    author.round,
                    author.tag,
                    author.image,
                    author.device,
                    subject,
                    proposal.path.split("/")[0] if proposal else layer,
                    proposal.path if proposal else None,
                    proposal.base if proposal else None,
                    proposal.diff if proposal else None,
                    proposal.text if proposal else text,
                    OPEN,
                    _now(),
                ),
            )
        assert done.lastrowid is not None, "a row was inserted"
        return int(done.lastrowid)

    def entry(self, id: int) -> Entry:
        """One entry, by its id."""
        with self._db() as db:
            row = db.execute(f"SELECT {_ENTRY} FROM knowledge_entry WHERE id = ?", (id,)).fetchone()
        if row is None:
            raise Refused(f"there is no entry {id}")
        return _entry(tuple(row))

    def entries(self, cve_id: str, branch: str) -> list[Entry]:
        """The entries of one case, oldest first: whatever the review made of them."""
        with self._db() as db:
            rows = db.execute(
                f"SELECT {_ENTRY} FROM knowledge_entry WHERE cve_id = ? AND branch = ? ORDER BY id",
                (cve_id, branch),
            ).fetchall()
        return [_entry(tuple(row)) for row in rows]

    def amend(self, id: int, text: str, who: Author) -> Entry:
        """A new text for an entry of ``who``'s case. The diff from the text before is kept
        with who amended it, so that the review reads who made the entry what it is."""
        entry = self.entry(id)
        if (entry.author.cve_id, entry.author.branch) != (who.cve_id, who.branch):
            raise Refused(f"entry {id} was recorded for another CVE, or on another branch")
        if entry.text is None:
            raise Refused(
                f"entry {id} was reviewed already and its text is gone: record what a run"
                " showed since as a new entry"
            )
        changes = (*entry.changes, Change(who, _now(), _difference(entry.text, text)))
        with self._db() as db:
            db.execute(
                "UPDATE knowledge_entry SET text = ?, changes = ? WHERE id = ?",
                (text, json.dumps([_as_json(change) for change in changes]), id),
            )
        return replace(entry, text=text, changes=changes)

    def queue(self, cve_id: str, branch: str) -> int:
        """Put the open entries of a case in the queue: no agent of the case is at work.
        Return how many were put there."""
        with self._db() as db:
            done = db.execute(
                "UPDATE knowledge_entry SET state = ? WHERE cve_id = ? AND branch = ?"
                " AND state = ?",
                (QUEUED, cve_id, branch, OPEN),
            )
        return int(done.rowcount)

    def queued(self) -> list[Entry]:
        """The entries waiting for a review, oldest first."""
        with self._db() as db:
            rows = db.execute(
                f"SELECT {_ENTRY} FROM knowledge_entry WHERE state = '{QUEUED}' ORDER BY id"
            ).fetchall()
        return [_entry(tuple(row)) for row in rows]

    def begin(self, kind: str, taken: Sequence[int | str]) -> int:
        """A pass of the review begins, over the entries or the documents ``taken``; return
        its id. The session that ran it is written when it ends."""
        with self._db() as db:
            done = db.execute(
                "INSERT INTO knowledge_review (kind, taken, started_at) VALUES (?, ?, ?)",
                (kind, json.dumps(list(taken)), _now()),
            )
        assert done.lastrowid is not None, "a row was inserted"
        return int(done.lastrowid)

    def end(self, review: int, session: str | None, made: Mapping[int, Verdict]) -> None:
        """Take down a pass that ended with the review's last word: the session that ran it,
        and what it made of its entries, each of which loses its text and keeps its line, with
        the documents it went into and the review's note. A look ends with no entry made. A
        pass that failed is not ended: its entries stay in the queue, and the next pass goes on
        with the session of the last that ended."""
        now = _now()
        with self._db() as db:
            for id, verdict in made.items():
                db.execute(
                    "UPDATE knowledge_entry SET state = ?, review = ?, outcome = ?, documents = ?,"
                    " note = ?, text = NULL, diff = NULL, changes = '[]', reviewed_at = ?"
                    " WHERE id = ?",
                    (
                        REVIEWED,
                        review,
                        verdict.outcome,
                        json.dumps(list(verdict.documents)),
                        verdict.note,
                        now,
                        id,
                    ),
                )
            db.execute(
                "UPDATE knowledge_review SET session_id = ?, ended_at = ? WHERE id = ?",
                (session, now, review),
            )

    def session(self) -> str | None:
        """The session of the last pass that had one, which the next goes on with."""
        with self._db() as db:
            row = db.execute(
                "SELECT session_id FROM knowledge_review WHERE session_id IS NOT NULL"
                " ORDER BY id DESC LIMIT 1"
            ).fetchone()
        return cast(str | None, row[0]) if row is not None else None

    def last_look(self) -> int:
        """The pass that last looked again at the documents written and ended, or 0 when
        none did."""
        with self._db() as db:
            row = db.execute(
                f"SELECT id FROM knowledge_review WHERE kind = '{LOOK}' AND ended_at IS NOT NULL"
                " ORDER BY id DESC LIMIT 1"
            ).fetchone()
        return int(cast(int, row[0])) if row is not None else 0

    def written(self, since: int) -> list[tuple[str, Entry]]:
        """Each document the entries reviewed after pass ``since`` went into, with the entry,
        in the order they were written."""
        with self._db() as db:
            rows = db.execute(
                f"SELECT {_ENTRY}, documents FROM knowledge_entry WHERE review > ? ORDER BY id",
                (since,),
            ).fetchall()
        return [
            (path, _entry(tuple(row[:-1])))
            for row in rows
            for path in cast(list[str], json.loads(cast(str, row[-1])))
        ]

    def changed(self, since: int) -> list[str]:
        """The documents the entries reviewed after pass ``since`` went into, in the order
        they were first written."""
        return list(dict.fromkeys(path for path, _ in self.written(since)))

    def documents(self, cve_id: str, branch: str) -> tuple[str, ...]:
        """The documents of the exploit knowledge that entries of a case went into."""
        with self._db() as db:
            rows = db.execute(
                "SELECT documents FROM knowledge_entry WHERE cve_id = ? AND branch = ?"
                " AND outcome = ? ORDER BY id",
                (cve_id, branch, WRITTEN),
            ).fetchall()
        named: list[str] = []
        for (documents,) in rows:
            for path in cast(list[str], json.loads(cast(str, documents))):
                if path not in named and path.startswith(f"{EXPLOIT.as_posix()}/"):
                    named.append(path)
        return tuple(named)


KNOWLEDGE = """# The knowledge
`knowledge/` in your working directory is a copy of the project's knowledge, as it was when you started.
- `knowledge/exploit/` holds the general ways of exploiting ACK kernels, one markdown document to an idea, with `knowledge/exploit/index.md` saying what each holds and in which order to read them: read it before you plan, for it is what an exploit writer knows beforehand.
{held}

"""

_PATH: dict[str, Any] = {
    "type": "string",
    "description": (
        "Under `knowledge/`: `exploit/<name>.md`, `kernel/<release>/<name>.md`,"
        " `android/<image>/<name>.md` or `device/<device>/<name>.md`."
    ),
}
_HASH: dict[str, Any] = {
    "type": "string",
    "description": "What `read` gave for the document, or `new` to make it.",
}
_DIFF: dict[str, Any] = {
    "type": "string",
    "description": (
        "The unified diff: `--- a/<path>`, `+++ b/<path>`, then hunks of `@@` lines with ` `, `-`"
        " and `+` lines."
    ),
}
_ID: dict[str, Any] = {
    "type": "integer",
    "description": "The entry's number, as `entries` gives it.",
}

READ: dict[str, Any] = {
    "name": "read",
    "description": (
        "A document of the project's knowledge as it is now, with the hash of its content on its"
        " first line. Take the hash from here to revise the document."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {"path": _PATH},
        "required": ["path"],
        "additionalProperties": False,
    },
    "annotations": {"readOnlyHint": True},
}

REVISE: dict[str, Any] = {
    "name": "revise",
    "description": (
        "Apply a unified diff to one document of the knowledge, and only while the document still"
        " has the hash that `read` gave: when it changed since, this fails and says so, and the"
        " document is to be read again. The diff names the document in its `---` and `+++` lines."
        " Its hunks are placed by their text and not by the numbers in their `@@` lines: the old"
        " lines of a hunk have to be in the document exactly once, as whole lines. With `new` as"
        " the hash, the diff makes the document; one made under `exploit/` gets its line in the"
        " index. A document that names a CVE, or a run or a round by its number, is refused."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {"hash": _HASH, "diff": _DIFF},
        "required": ["hash", "diff"],
        "additionalProperties": False,
    },
}

PROPOSE: dict[str, Any] = {
    "name": "revise",
    "description": (
        "Propose a change to one document of the knowledge, and change nothing yourself: the"
        " review reads the proposal and applies it. Send the hash `read` gave and a unified diff"
        " whose hunks are placed by their text. It fails when the document changed since or when"
        " its lines are not found. What the knowledge lacks altogether is `record`ed as an"
        " entry, not made here."
    ),
    "inputSchema": REVISE["inputSchema"],
}

RECORD: dict[str, Any] = {
    "name": "record",
    "description": (
        "Put what a run showed into the raw knowledge of this CVE, for the review to write into"
        " the project's knowledge. Record as you learn it, and only what a run showed. The entry"
        " is read by the agents of this CVE and by the review alone, so it may name the CVE, the"
        " exploit and the runs. Say what was measured, as what, with what, and what it came to,"
        " so that another agent could measure it again."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "subject": {"type": "string", "description": "What the entry holds, in one line."},
            "text": {"type": "string", "description": "The entry, in markdown."},
            "layer": {
                "type": "string",
                "enum": [layer.as_posix() for layer in LAYERS],
                "description": (
                    "The layer you take it for: `exploit` for a way of exploiting in general;"
                    " `kernel` for what the kernel's code, configuration or layout fixes;"
                    " `android` for what the Android image ships or enforces; `device` for what"
                    " the machine fixes, such as a time or a rate on the emulator. The review"
                    " decides."
                ),
            },
        },
        "required": ["subject", "text", "layer"],
        "additionalProperties": False,
    },
}

ENTRIES: dict[str, Any] = {
    "name": "entries",
    "description": (
        "What the agents of this CVE on this branch recorded so far, oldest first, with what the"
        " review made of each. Read it before you plan and before you record, so that nothing is"
        " recorded twice and what a run showed wrong is amended."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {},
        "required": [],
        "additionalProperties": False,
    },
    "annotations": {"readOnlyHint": True},
}

ENTRY: dict[str, Any] = {
    "name": "entry",
    "description": (
        "One entry in full: its text, and for a proposal on a document the diff and what it comes"
        " to. An agent at work reads the entries of its own CVE on this branch; the review reads"
        " any."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {"id": _ID},
        "required": ["id"],
        "additionalProperties": False,
    },
    "annotations": {"readOnlyHint": True},
}

AMEND: dict[str, Any] = {
    "name": "amend",
    "description": (
        "A new text for an entry of this CVE on this branch: one that a run showed wrong or"
        " incomplete. Who amended it and what changed are kept beside it."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "id": _ID,
            "text": {"type": "string", "description": "The entry as it is to stand."},
        },
        "required": ["id", "text"],
        "additionalProperties": False,
    },
}

REMOVE: dict[str, Any] = {
    "name": "remove",
    "description": (
        "Take a document out of the knowledge; one of `exploit/` takes its line of the index with"
        " it. Two documents merged into one leave one behind."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {"path": _PATH},
        "required": ["path"],
        "additionalProperties": False,
    },
}

AT_WORK = (READ, RECORD, PROPOSE, ENTRIES, ENTRY, AMEND)
OF_REVIEW = (READ, REVISE, REMOVE, ENTRY)


def _said(text: str, refused: bool = False) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": text}], "isError": refused}


def _asked(arguments: dict[str, Any], name: str) -> str:
    value = arguments.get(name)
    if not isinstance(value, str) or not value:
        raise Refused(f"the call has no `{name}`")
    return value


def _number(arguments: dict[str, Any], name: str) -> int:
    value = arguments.get(name)
    if not isinstance(value, int) or isinstance(value, bool):
        raise Refused(f"the call has no `{name}`")
    return value


def who(path: Path) -> Author:
    """Whose entries a server records, from the file lpexpert writes before every step of an
    agent: the role, the case and the round, and the release, the image and the machine."""
    try:
        found: object = json.loads(path.read_text())
    except OSError, ValueError:
        found = None
    if not isinstance(found, dict):
        raise Refused("lpexpert has not said whose entry is recorded here: record nothing")
    read = cast(dict[str, Any], found)
    if (
        read.get("role") not in ROLES
        or not isinstance(read.get("round"), int)
        or not all(isinstance(read.get(word), str) and read[word] for word in NAMED)
    ):
        raise Refused("lpexpert has not said whose entry is recorded here: record nothing")
    return _of(read)


def _fenced(text: str, what: str) -> str:
    """A text in a fence, under a line saying what it is."""
    return f"{what}:\n\n```text\n{text.rstrip()}\n```\n"


def _listed(entries: Sequence[Entry]) -> str:
    """The entries of a case, for an agent at work."""
    if not entries:
        return "Nothing was recorded for this CVE on this branch yet."
    lines: list[str] = []
    for entry in entries:
        taken = f", taken for `{entry.layer}`" if entry.layer else ""
        line = f"Entry {entry.id}, {entry.state}: {entry.author}{taken}: {entry.subject}."
        if entry.changes:
            line += " Amended since it was recorded."
        if entry.state == REVIEWED:
            if entry.outcome == WRITTEN:
                named = ", ".join(f"`{path}`" for path in entry.documents)
                line += f" The review wrote it into {named}."
            else:
                line += f" The review dropped it: {entry.note}"
        lines.append(line)
    return "\n".join(lines)


def _shown(entry: Entry) -> str:
    """One entry in full: its text, and for a proposal the diff and what it comes to."""
    lines = [
        f"entry: {entry.id}",
        f"recorded by: {entry.author}, at {entry.created_at}",
        f"seen on: the kernel of release `{entry.author.tag}`, the image"
        f" `{entry.author.image}`, the machine `{entry.author.device}`; its places:"
        f" {entry.author.places()}",
        f"state: {entry.state}",
        f"subject: {entry.subject}",
    ]
    if entry.layer:
        lines.append(f"layer taken for: `{entry.layer}`")
    if entry.path is not None:
        lines += [
            "",
            f"a proposal on `{entry.path}`, made from hash {entry.base}:",
            _fenced(entry.diff or "", "the diff"),
        ]
    if entry.text is not None:
        what = "what it comes to" if entry.path is not None else "the entry"
        lines += ["", _fenced(entry.text, what)]
    for change in entry.changes:
        lines += [
            "",
            f"amended by {change.author}, at {change.at}:",
            _fenced(change.diff, "what changed"),
        ]
    if entry.state == REVIEWED:
        lines += ["", f"what the review made of it: {entry.outcome}."]
        if entry.documents:
            lines.append("documents: " + ", ".join(f"`{path}`" for path in entry.documents))
        if entry.note:
            lines.append(f"note: {entry.note}")
    return "\n".join(lines) + "\n"


def _done(
    name: object,
    arguments: dict[str, Any],
    knowledge: Knowledge,
    raw: Raw,
    author: Path | None,
) -> dict[str, Any]:
    """What one call of a tool is answered with. An agent at work records and proposes; with
    ``author`` None it is the review, which writes."""
    if name == "read":
        document = knowledge.read(_asked(arguments, "path"))
        return _said(f"hash: {document.hash}\n\n{document.text}")
    if name == "entry":
        entry = raw.entry(_number(arguments, "id"))
        if author is not None:
            mine = who(author)
            if (entry.author.cve_id, entry.author.branch) != (mine.cve_id, mine.branch):
                raise Refused(
                    f"entry {entry.id} was recorded for another CVE, or on another branch"
                )
        return _said(_shown(entry))
    if author is None:
        if name == "revise":
            document = knowledge.revise(_asked(arguments, "hash"), _asked(arguments, "diff"))
            return _said(f"`{document.path}` is changed; its hash is now {document.hash}.")
        if name == "remove":
            path = _asked(arguments, "path")
            knowledge.remove(path)
            return _said(f"`{path}` is out of the knowledge.")
    else:
        mine = who(author)
        if name == "record":
            layer = _asked(arguments, "layer")
            if layer not in tuple(layer_.as_posix() for layer_ in LAYERS):
                raise Refused(
                    "the layer is one of"
                    f" {', '.join(f'`{layer_.as_posix()}`' for layer_ in LAYERS)}"
                )
            id = raw.record(mine, _asked(arguments, "subject"), _asked(arguments, "text"), layer)
            return _said(f"Entry {id} is recorded.")
        if name == "revise":
            proposal = knowledge.proposal(_asked(arguments, "hash"), _asked(arguments, "diff"))
            id = raw.record(mine, f"a proposal on `{proposal.path}`", proposal.text, None, proposal)
            return _said(
                f"Entry {id} records the proposal on `{proposal.path}`. The document is as it"
                " was: the review reads the proposal when the round is judged."
            )
        if name == "entries":
            return _said(_listed(raw.entries(mine.cve_id, mine.branch)))
        if name == "amend":
            entry = raw.amend(_number(arguments, "id"), _asked(arguments, "text"), mine)
            return _said(f"Entry {entry.id} stands as you wrote it; what it was is kept.")
    return _said(f"there is no tool `{name}`", True)


def answered(
    method: str,
    params: dict[str, Any] | None,
    knowledge: Knowledge,
    raw: Raw,
    author: Path | None,
) -> dict[str, Any] | None:
    """What one request of MCP is answered with; ``None`` when there is no such method. What
    is refused is a tool's answer and not a protocol error, for the agent to read."""
    params = params or {}
    if method == "initialize":
        return {
            "protocolVersion": params.get("protocolVersion") or PROTOCOL,
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "knowledge", "version": "2"},
            "instructions": (
                "The project's knowledge as it is, and its raw knowledge: `record` what a run"
                " showed, `revise` to propose a change to a document."
                if author is not None
                else "The project's knowledge as it is: `read` a document, `revise` it, `remove`"
                " it; `entry` gives what an agent recorded."
            ),
        }
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": list(AT_WORK if author is not None else OF_REVIEW)}
    if method == "tools/call":
        try:
            return _done(
                params.get("name"),
                cast(dict[str, Any], params.get("arguments") or {}),
                knowledge,
                raw,
                author,
            )
        except Refused as refusal:
            return _said(str(refusal), True)
    return None


def serve(
    incoming: TextIO,
    outgoing: TextIO,
    knowledge: Knowledge,
    raw: Raw,
    author: Path | None,
) -> None:
    """Answer the MCP requests that come on ``incoming``, one JSON object to a line, on
    ``outgoing``. A notification is not answered, nor is what is not a request."""
    for line in incoming:
        message: object = json.loads(line)
        if not isinstance(message, dict) or "method" not in message or "id" not in message:
            continue
        request = cast(dict[str, Any], message)
        result = answered(request["method"], request.get("params"), knowledge, raw, author)
        reply: dict[str, Any] = {"jsonrpc": "2.0", "id": request["id"]}
        if result is None:
            reply["error"] = {"code": -32601, "message": f"no such method: {request['method']}"}
        else:
            reply["result"] = result
        outgoing.write(json.dumps(reply) + "\n")
        outgoing.flush()


def main() -> None:
    """Run the server on the standard streams, started by the CLI for one agent: one at work,
    whose entries are the file ``--author`` names, or the review with ``--review``, which
    writes the knowledge."""
    command = argparse.ArgumentParser()
    command.add_argument("--store", required=True, type=Path)
    whose = command.add_mutually_exclusive_group(required=True)
    whose.add_argument("--author", type=Path, help="the file saying whose entry is recorded")
    whose.add_argument("--review", action="store_true", help="the review, which writes")
    args = command.parse_args()
    # Whatever the locale of the CLI's environment, the stream is UTF-8 and its lines end once.
    with (
        io.TextIOWrapper(sys.stdin.buffer, encoding="utf-8") as incoming,
        io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", newline="\n") as outgoing,
    ):
        serve(incoming, outgoing, Knowledge(), Raw(args.store), args.author)


if __name__ == "__main__":
    main()
