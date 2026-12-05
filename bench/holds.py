"""What a guest thread sees of the emulator, measured by `holds.c` in the guest: how fast a loop
runs on 1, 2, 4 and 7 cpus at once, how long and how often a thread is held from one read of the
counter to the next, and what a syscall, a sleep, a timer and a wake-up from another cpu cost.

    .venv/bin/python bench/holds.py [-c CONFIG] TAG BUILD [QEMU_DIR] [SECONDS]

SECONDS, 3 when left out, is how long the threads of one count of cpus run. The medians over
the threads of each count of cpus come last.
"""

import re
import statistics
import sys
from pathlib import Path

import guest

TURNS = re.compile(r"(\d+) cpus, watched: cpu \d+ ran \d+ turns in [\d.]+ s \(\d+ a s, ([\d.]+) ns")
HOLDS = re.compile(r"([\d.]+)-[\d.]+ us: ([\d.]+) % in (\d+) gaps a s")


def medians(said: str) -> None:
    """What the threads of each count of cpus saw, by the median over them."""
    seen: dict[int, list[tuple[float, ...]]] = {}
    for block in re.split(r"\n(?=\d cpus, watched)", said):
        head = TURNS.match(block)
        if head is None:
            continue
        found = re.search(
            r"time between two reads of the counter:(.*); the longest ([\d.]+) ms", block, re.S
        )
        assert found is not None, block[:200]
        # The ranges, from 0-5 us to 5 ms and more: the share of the time and the gaps a second.
        holds = [(float(share), int(count)) for _, share, count in HOLDS.findall(found[1])]
        assert len(holds) == 8, block[:200]
        irq = re.search(r"irq (\d+) %", block)
        assert irq is not None, block[:200]
        seen.setdefault(int(head[1]), []).append(
            (
                float(head[2]),
                holds[1][0] + holds[2][0],
                holds[1][1] + holds[2][1],
                sum(share for share, _ in holds[3:7]),
                holds[5][1],
                int(irq[1]),
                float(found[2]),
            )
        )
    for count, threads in sorted(seen.items()):
        med = [statistics.median(thread[i] for thread in threads) for i in range(7)]
        print(
            f"{count} cpus: a turn {med[0]:.1f} ns; holds of 5-50 us {med[1]:.1f} % of the time,"
            f" {med[2]:.0f} a s; of 50 us-5 ms {med[3]:.1f} %; of 300-1000 us {med[4]:.0f} a s;"
            f" irq {med[5]:.0f} %; the longest {med[6]:.0f} ms"
        )


def main(argv: list[str]) -> None:
    config, rest = guest.split(argv)
    tag, build, rest = rest[0], int(rest[1]), rest[2:]
    emulator = rest.pop(0) if rest and rest[0].startswith("/") else None
    seconds = rest[0] if rest else "3"
    said = guest.run(
        config,
        tag,
        build,
        Path(__file__).with_suffix(".c"),
        [seconds],
        60 * int(seconds) + 300,
        emulator,
    )
    print(said, end="")
    medians(said)


if __name__ == "__main__":
    main(sys.argv[1:])
