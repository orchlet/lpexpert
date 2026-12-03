"""The knowledge of the project, in its repository under `knowledge/`: what is known in general
about exploiting kernels, and what agents learned about a device by running code on it."""

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "knowledge"
# The general ways of exploiting kernels, one document to an idea, with an index.
EXPLOIT = Path("exploit")
INDEX = "index.md"
# What agents learned about a device, a directory to a release of the kernel.
DEVICES = Path("devices")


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


class Knowledge:
    """The knowledge tree, at ``root``: that of the repository unless said otherwise."""

    def __init__(self, root: Path = ROOT) -> None:
        self.root = root

    def lend(self, directory: Path) -> None:
        """Put a copy of the knowledge into an agent's working directory, as `knowledge/`."""
        assert self.root.is_dir(), f"{self.root} is not the knowledge"
        lent = directory / "knowledge"
        shutil.rmtree(lent, ignore_errors=True)
        shutil.copytree(self.root, lent)

    def publish(self, document: Path) -> str:
        """Add an evaluator's new document to the exploit knowledge, under the next free name
        of its stem, with a line for it at the end of the index; return the name it got."""
        home = self.root / EXPLOIT
        target = home / document.name
        taken = 1
        while target.exists():
            taken += 1
            target = home / f"{document.stem}-{taken}.md"
        shutil.copy(document, target)
        index = home / INDEX
        numbered = [
            int(line.split(".", 1)[0])
            for line in index.read_text().splitlines()
            if line[:1].isdigit()
        ]
        line = f"{max(numbered, default=0) + 1}. {described(target)}"
        text = index.read_text()
        index.write_text(text.rstrip("\n") + f"\n{line}\n")
        return target.name

    @staticmethod
    def device(tag: str) -> Path:
        """Where the documents of the device on GKI release ``tag`` are, under the knowledge."""
        return DEVICES / tag
