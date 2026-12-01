"""CVE announcements from the linux-cve-announce archive on lore."""

import email
import email.policy
import email.utils
import hashlib
import logging
import re
from collections.abc import Iterator, Sequence
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from .git import git, git_bytes, run_git
from .store import Announcement, Fix, Store

logger = logging.getLogger(__name__)


class LoreSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    url: str = "https://lore.kernel.org/linux-cve-announce/0"


_ASSIGNED = re.compile(r"(CVE-\d{4}-\d+):\s*(.+)")
_REJECTED = re.compile(r"REJECTED:\s*(CVE-\d{4}-\d+):\s*(.+)")
_COMMIT = r"([0-9a-f]{7,40})"
_INTRODUCED = re.compile(
    rf"Issue introduced in (\S+) with commit {_COMMIT}"
    rf"(?: and fixed in (\S+) with commit {_COMMIT})?"
)
_FIXED = re.compile(rf"Fixed in (\S+) with commit {_COMMIT}")
_INTRO = re.compile(
    r"^In the Linux kernel, the following vulnerability has been resolved:\n+", re.M
)
_FOOTER = re.compile(r"^The Linux kernel CVE team has assigned .+ to this issue\.\n?", re.M)


def _section(text: str, name: str, *followers: str) -> str:
    """The body of a section, which ends at the next of ``followers`` or at the end."""
    start = re.search(rf"^{name}\n=+\n", text, re.M)
    if start is None:
        return ""
    end = re.search(rf"^(?:{'|'.join(followers)})\n=+\n", text[start.end() :], re.M)
    return text[start.end() : start.end() + end.start()] if end else text[start.end() :]


def parse_announcement(raw: bytes) -> Announcement | None:
    """The CVE record carried by one list message, or None when it announces none."""
    message = email.message_from_bytes(raw, policy=email.policy.default)
    subject = str(message["Subject"] or "")
    assigned, rejected = _ASSIGNED.match(subject), _REJECTED.match(subject)
    if assigned is None and rejected is None:
        return None
    match = assigned or rejected
    assert match is not None
    part = message.get_body(preferencelist=("plain",)) if message.is_multipart() else message
    assert part is not None
    content = part.get_content()
    assert isinstance(content, str)
    text = content.replace("\r\n", "\n")
    title = match[2].strip()
    description = _FOOTER.sub(
        "", _INTRO.sub("", _section(text, "Description", "Affected and fixed versions"))
    )
    description = description.strip().removeprefix(f"{title}\n").strip()
    fixes: list[Fix] = []
    versions = _section(text, "Affected and fixed versions", "Affected files", "Mitigation")
    for line in versions.splitlines():
        if introduced := _INTRODUCED.search(line):
            fixes.append(Fix(introduced[1], introduced[2], introduced[3], introduced[4]))
        elif fixed := _FIXED.search(line):
            fixes.append(Fix(fixed_version=fixed[1], fixed_commit=fixed[2]))
    files = _section(text, "Affected files", "Mitigation").split("are:\n", 1)[-1]
    return Announcement(
        id=match[1],
        rejected=rejected is not None,
        title=title,
        description=description,
        fixes=tuple(fixes),
        files=tuple(line.strip() for line in files.splitlines() if line.strip()),
        message_id=str(message["Message-ID"] or ""),
        date=email.utils.parsedate_to_datetime(str(message["Date"])).date().isoformat(),
        digest=hashlib.sha256(raw).hexdigest(),
    )


def _messages(mirror: Path, commits: Sequence[str]) -> Iterator[bytes]:
    """The list message stored by each commit, in the order given."""
    request = "".join(f"{commit}:m\n" for commit in commits).encode()
    data = git_bytes("cat-file", "--batch", repo=mirror, data=request).stdout
    position = 0
    for _ in commits:
        end_of_header = data.index(b"\n", position)
        header = data[position:end_of_header].split()
        assert header[1] == b"blob", header
        size = int(header[2])
        yield data[end_of_header + 1 : end_of_header + 1 + size]
        position = end_of_header + 1 + size + 1


def sync(mirror: Path, settings: LoreSettings, store: Store) -> int:
    """Update the mirror and load the announcements it gained; return how many there were.

    Every commit of the mirror adds one message, so the new announcements are the
    commits after the head seen last time.
    """
    if (mirror / "HEAD").is_file():
        branch = git("symbolic-ref", "HEAD", repo=mirror).strip()
        git("fetch", "--quiet", "origin", f"+{branch}:{branch}", repo=mirror)
    else:
        git("clone", "--quiet", "--bare", settings.url, str(mirror))
    head = git("rev-parse", "HEAD", repo=mirror).strip()
    previous = store.sync_get("lore_head")
    if previous == head:
        return 0
    rewrote = previous is None or (
        run_git("merge-base", "--is-ancestor", previous, head, repo=mirror).returncode != 0
    )
    commits = git(
        "rev-list", "--reverse", "HEAD" if rewrote else f"{previous}..{head}", repo=mirror
    ).split()
    records = [
        record
        for raw in _messages(mirror, commits)
        if (record := parse_announcement(raw)) is not None
    ]
    store.save_announcements(records)
    store.sync_set("lore_head", head)
    logger.info("Lore mirror %s: %d announcements loaded", head[:12], len(records))
    return len(records)
