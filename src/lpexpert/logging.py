"""Console output: lpexpert's results on stderr, orchlet's own log next to it."""

import logging

from orchlet import configure_logging
from orchlet.models import RuntimeEvent
from rich.console import Console
from rich.logging import RichHandler


def _duplicate(record: logging.LogRecord) -> bool:
    """A failed agent task, which the analysis reports with the CVE it belongs to."""
    event: RuntimeEvent | None = getattr(record, "orchlet_event", None)
    return (
        event is not None and event.kind == "task_finished" and event.data.get("state") == "failed"
    )


def configure(verbose: bool = False) -> None:
    """Show every verdict; show each agent task of orchlet only with ``verbose``, and its warnings always."""
    console = Console(stderr=True)
    handler = RichHandler(
        console=console,
        show_time=True,
        show_path=False,
        markup=False,
        rich_tracebacks=True,
        log_time_format="%H:%M:%S",
    )
    handler.setFormatter(logging.Formatter("%(message)s"))
    results = logging.getLogger("lpexpert")
    results.addHandler(handler)
    results.setLevel(logging.DEBUG if verbose else logging.INFO)
    results.propagate = False
    orchlet = configure_logging(logging.DEBUG if verbose else logging.WARNING, console=console)
    orchlet.addFilter(_duplicate)
