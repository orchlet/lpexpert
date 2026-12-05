"""What one operation costs in the guest, measured by `costs.c`: syscalls, a page fault, a
context switch, a wake-up from another cpu, a store seen by another cpu, an exec and a flush of
the address space.

    .venv/bin/python bench/costs.py [-c CONFIG] TAG BUILD [QEMU_DIR]

The emulator is the one the configuration names, or the one built in QEMU_DIR.
"""

import sys
from pathlib import Path

import guest


def main(argv: list[str]) -> None:
    config, rest = guest.split(argv)
    print(
        guest.run(
            config,
            rest[0],
            int(rest[1]),
            Path(__file__).with_suffix(".c"),
            [],
            900,
            rest[2] if len(rest) > 2 else None,
        )
    )


if __name__ == "__main__":
    main(sys.argv[1:])
