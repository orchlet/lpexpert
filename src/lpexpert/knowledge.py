"""The knowledge of the project, in its repository under `knowledge/`: what is known in general
about exploiting kernels, and what agents learned about a device by running code on it. Also the
MCP server through which an agent reads a document as it is and revises it."""

import argparse
import fcntl
import hashlib
import io
import json
import os
import re
import shutil
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, TextIO, cast

ROOT = Path(__file__).resolve().parents[2] / "knowledge"
# The general ways of exploiting kernels, one document to an idea, with an index.
EXPLOIT = Path("exploit")
INDEX = "index.md"
# What agents learned about a device, a directory to a release of the kernel.
DEVICES = Path("devices")
# How a document is named, and the hash that makes one instead of changing it.
NAME = re.compile(r"[a-z0-9][a-z0-9-]*\.md")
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


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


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


class Knowledge:
    """The knowledge tree, at ``root``: that of the repository unless said otherwise."""

    def __init__(self, root: Path = ROOT) -> None:
        self.root = root.resolve()

    def _alone[T](self, write: Callable[[], T]) -> T:
        """What ``write`` comes to, with the knowledge to one writer at a time in whatever
        process: each agent has a server of its own, and lpexpert publishes from its own."""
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
        area = {2: EXPLOIT.as_posix(), 3: DEVICES.as_posix()}.get(len(pure.parts))
        if (
            area is None
            or pure.parts[0] != area
            or not NAME.fullmatch(pure.name)
            or f"{pure.as_posix()}" != path
        ):
            raise Refused(
                f"`{path}` is not a document of the knowledge: that is `exploit/<name>.md` or"
                f" `devices/<release>/<name>.md`, its name lowercase with hyphens"
            )
        place = self.root.joinpath(*pure.parts)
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

    def revise(self, hash: str, diff: str, *writable: str) -> Document:
        """Change the document the ``diff`` names with the diff, and only while the document
        still has the content whose hash is ``hash``; with ``NEW`` for the hash, make it. Only
        what lies under one of ``writable`` is changed, and comparing the hash with writing
        the document is one step: a document revised by another agent in the meantime keeps
        that agent's version, and this one is refused."""
        path, hunks = parsed(diff)
        place = self.place(path)
        if path.rsplit("/", 1)[0] not in writable:
            raise Refused(
                f"`{path}` is not where this agent may write, which is"
                f" {', '.join(f'`{area}`' for area in writable)}"
            )

        def change() -> Document:
            try:
                data = place.read_bytes()
            except FileNotFoundError:
                data = None
            if data is None:
                if hash != NEW:
                    raise Refused(
                        f"there is no document `{path}`: send `{NEW}` as the hash to make it"
                    )
                text = ""
            elif hash == NEW:
                raise Refused(f"`{path}` exists already: read it, and revise it")
            elif _digest(data) != hash:
                raise Refused(
                    f"`{path}` has changed since it was read, and its hash is now"
                    f" {_digest(data)}: read it again, and revise that"
                )
            else:
                text = data.decode()
            revised = applied(text, hunks)
            if not revised.strip():
                raise Refused("the diff would leave the document empty")
            _general(path, revised)
            self._write(place, revised)
            return Document(path, _digest(revised.encode()), revised)

        return self._alone(change)

    def publish(self, document: Path) -> str:
        """Add an evaluator's new document to the exploit knowledge, under the next free name
        of its stem, with a line for it at the end of the index; return the name it got."""

        def add() -> str:
            home = self.root / EXPLOIT
            target = home / document.name
            taken = 1
            while target.exists():
                taken += 1
                target = home / f"{document.stem}-{taken}.md"
            text = document.read_text()
            _general(document.name, text)
            self._write(target, text)
            index = home / INDEX
            numbered = [
                int(line.split(".", 1)[0])
                for line in index.read_text().splitlines()
                if line[:1].isdigit()
            ]
            self._write(
                index,
                index.read_text().rstrip("\n")
                + f"\n{max(numbered, default=0) + 1}. {described(target)}\n",
            )
            return target.name

        return self._alone(add)

    def lend(self, directory: Path) -> None:
        """Put a copy of the knowledge into an agent's working directory, as `knowledge/`."""
        assert self.root.is_dir(), f"{self.root} is not the knowledge"
        lent = directory / "knowledge"
        shutil.rmtree(lent, ignore_errors=True)
        shutil.copytree(self.root, lent)

    def tell(self, tag: str) -> str:
        """What an agent is told of the knowledge for a device on GKI release ``tag``: a
        section of its prompt, saying what is held on the device and on others."""
        devices = self.root / DEVICES
        held = sorted(
            path.name for path in devices.glob("*/") if path.name != tag and any(path.glob("*.md"))
        )
        mine = f"`knowledge/devices/{tag}/`"
        if any((devices / tag).glob("*.md")):
            said = f"{mine} holds what running code showed about this device."
        else:
            said = f"{mine} holds nothing yet: no agent has written about this device."
        if held:
            names = ", ".join(f"`{name}`" for name in held)
            said += (
                f" `knowledge/devices/` also holds what was learned on {names}, which mostly"
                " holds here when the branch of the kernel or the Android image is the same:"
                " check in a run whatever you lean on."
            )
        return KNOWLEDGE.format(held=said)

    @staticmethod
    def device(tag: str) -> str:
        """The area of the knowledge that holds what was learned about the device on GKI
        release ``tag``."""
        return (DEVICES / tag).as_posix()


KNOWLEDGE = """# The knowledge
`knowledge/` in your working directory is a copy of the project's knowledge, as it was when you started. `knowledge/exploit/` holds the general ways of exploiting ACK kernels, one markdown document to an idea, with `knowledge/exploit/index.md` saying what each holds and in which order to read them: read it before you plan, for it is what an exploit writer knows beforehand. {held}

"""

READ = {
    "name": "read",
    "description": (
        "A document of the project's knowledge as it is now, with the hash of its content on its"
        " first line. Take the hash from here to revise the document."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": (
                    "Under `knowledge/`: `exploit/<name>.md` or `devices/<release>/<name>.md`."
                ),
            }
        },
        "required": ["path"],
        "additionalProperties": False,
    },
    "annotations": {"readOnlyHint": True},
}

REVISE = {
    "name": "revise",
    "description": (
        "Apply a unified diff to one document of the knowledge, and only while the document still"
        " has the hash that `read` gave: when another agent revised it first, this fails and says"
        " so, and the document is to be read again. The diff names the document in its `---` and"
        " `+++` lines. Its hunks are placed by their text and not by the numbers in the `@@`"
        " lines: the old lines of a hunk have to be in the document exactly once, as whole lines."
        " With `new` as the hash, the diff makes the document."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "hash": {
                "type": "string",
                "description": "What `read` gave for the document, or `new` to make it.",
            },
            "diff": {
                "type": "string",
                "description": (
                    "The unified diff: `--- a/<path>`, `+++ b/<path>`, then hunks of `@@` lines"
                    " with ` `, `-` and `+` lines."
                ),
            },
        },
        "required": ["hash", "diff"],
        "additionalProperties": False,
    },
}
TOOLS = (READ, REVISE)


def _said(text: str, refused: bool = False) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": text}], "isError": refused}


def answered(
    method: str, params: dict[str, Any] | None, knowledge: Knowledge, *writable: str
) -> dict[str, Any] | None:
    """What one request of MCP is answered with; ``None`` when there is no such method. What
    is refused is a tool's answer and not a protocol error, for the agent to read."""
    params = params or {}
    if method == "initialize":
        return {
            "protocolVersion": params.get("protocolVersion") or PROTOCOL,
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "knowledge", "version": "1"},
            "instructions": "The project's knowledge as it is: `read` a document, `revise` it.",
        }
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": list(TOOLS)}
    if method == "tools/call":
        arguments: dict[str, Any] = params.get("arguments") or {}
        try:
            match params.get("name"):
                case "read":
                    document = knowledge.read(_asked(arguments, "path"))
                    return _said(f"hash: {document.hash}\n\n{document.text}")
                case "revise":
                    made = arguments.get("hash") == NEW
                    document = knowledge.revise(
                        _asked(arguments, "hash"), _asked(arguments, "diff"), *writable
                    )
                    return _said(
                        f"`{document.path}` is {'made' if made else 'revised'}; its hash is now"
                        f" {document.hash}."
                    )
                case _:
                    return _said(f"there is no tool `{params.get('name')}`", True)
        except Refused as refusal:
            return _said(str(refusal), True)
    return None


def _asked(arguments: dict[str, Any], name: str) -> str:
    value = arguments.get(name)
    if not isinstance(value, str) or not value:
        raise Refused(f"the call has no `{name}`")
    return value


def serve(incoming: TextIO, outgoing: TextIO, knowledge: Knowledge, *writable: str) -> None:
    """Answer the MCP requests that come on ``incoming``, one JSON object to a line, on
    ``outgoing``. A notification is not answered, nor is what is not a request."""
    for line in incoming:
        message: object = json.loads(line)
        if not isinstance(message, dict) or "method" not in message or "id" not in message:
            continue
        request = cast(dict[str, Any], message)
        result = answered(request["method"], request.get("params"), knowledge, *writable)
        reply: dict[str, Any] = {"jsonrpc": "2.0", "id": request["id"]}
        if result is None:
            reply["error"] = {"code": -32601, "message": f"no such method: {request['method']}"}
        else:
            reply["result"] = result
        outgoing.write(json.dumps(reply) + "\n")
        outgoing.flush()


def main() -> None:
    """Run the server on the standard streams, started by the CLI for one agent, which may
    revise what lies under each ``--write`` area."""
    command = argparse.ArgumentParser()
    command.add_argument("--write", action="append", default=[], help="an area to write")
    # Whatever the locale of the CLI's environment, the stream is UTF-8 and its lines end once.
    with (
        io.TextIOWrapper(sys.stdin.buffer, encoding="utf-8") as incoming,
        io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", newline="\n") as outgoing,
    ):
        serve(incoming, outgoing, Knowledge(), *command.parse_args().write)


if __name__ == "__main__":
    main()
