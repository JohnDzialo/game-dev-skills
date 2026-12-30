#!/usr/bin/env python3
"""PostToolUse hook (Bash): shorten what the model sees from test and log commands.

After a simple test or log command (pytest, dotnet test, unity test, cat/tail of a .log file) has run, it replaces
the tool's stdout and stderr with failure lines plus the last 100 lines (cap_output.py), through
`updatedToolOutput`. The command itself is never changed, so permission rules match exactly what was asked for, and
every other field of the result (interrupted, isImage, ...) is passed through. Output Claude Code already saved to a
file (persistedOutputPath: over ~30,000 characters, shown as a preview) is left alone. Short output, other commands, and
anything unexpected print nothing and exit 0 (the output is left as it is). Standard library only."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cap_output import TAIL, cap  # noqa: E402

TEST = re.compile(r"^(uv run (?:--?[\w.=-]+(?: [\w.=-]+)? )*(?:python -m )?pytest|python -m pytest|pytest|dotnet test|unity test)(?: |$)")
LOG = re.compile(r"^(cat|tail(?: -n ?\d+)?) [\w./:-]+\.log$")


def is_capped(command: str) -> bool:
    cmd = command.strip()
    return bool(TEST.match(cmd) or LOG.match(cmd))


def capped_response(event: dict) -> dict | None:
    """The new tool_response, or None to leave the output alone."""
    if event.get("tool_name") != "Bash":
        return None
    command, response = (event.get("tool_input") or {}).get("command"), event.get("tool_response")
    if not isinstance(command, str) or not isinstance(response, dict) or not is_capped(command):
        return None
    if response.get("persistedOutputPath"):
        # Over Claude Code's inline limit (~30,000 characters) the full output is saved to a file, the model sees a
        # short preview, and stdout here is only the first 30,000 characters: its "last lines" aren't the real end.
        return None
    new, changed = dict(response), False
    for key in ("stdout", "stderr"):
        text = response.get(key)
        if isinstance(text, str) and len(text.splitlines()) > TAIL:
            new[key] = "\n".join(cap(text.splitlines())) + "\n"
            changed = True
    return new if changed else None


def main() -> int:
    try:
        new = capped_response(json.loads(sys.stdin.buffer.read().decode("utf-8", errors="replace") or "{}"))
    except (ValueError, AttributeError):
        return 0
    if new is not None:
        sys.stdout.buffer.write(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                                                   "updatedToolOutput": new}}).encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
