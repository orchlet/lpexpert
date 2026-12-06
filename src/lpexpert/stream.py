"""stream.py COMMAND...: run COMMAND and copy its stdout through, without the CLI's
per-token ``thinking_tokens`` frames, which are noise to a reader of the log: one system
event a token, ten thousand a turn. Everything else passes as it is; the exit code is the
child's."""

import json
import subprocess
import sys
from typing import Any, cast

child = subprocess.Popen[bytes](sys.argv[1:], stdout=subprocess.PIPE)
assert child.stdout is not None
for raw in child.stdout:
    try:
        event = json.loads(raw)
    except ValueError:
        pass
    else:
        if isinstance(event, dict):
            frame = cast(dict[str, Any], event)
            if frame.get("type") == "system" and frame.get("subtype") == "thinking_tokens":
                continue
    sys.stdout.buffer.write(raw)
    sys.stdout.buffer.flush()
raise SystemExit(child.wait())
