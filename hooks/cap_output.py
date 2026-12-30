#!/usr/bin/env python3
"""Cap a test or log command's output: keep failure lines with a little context, and the last 100 lines.

Used by the PostToolUse hook cap_test_output.py on a finished command's stdout and stderr; it can also filter stdin.
It only shortens text: the command and its result status are untouched. Standard library only."""
from __future__ import annotations

import re
import sys

TAIL = 100
MAX_FAILURE_LINES = 200  # failure lines and their context together
CONTEXT = 8  # most lines kept after one failure line: enough for an NUnit message with Expected / But was
FAILURE = re.compile(r"\b(FAIL(ED|URE)?|ERROR|Error|error(?=[: ])|Exception|Traceback|AssertionError|assert |"
                     r"Failed |\[FAIL\]|failed|panic)\b")


def cap(lines: list[str], tail: int = TAIL, max_failures: int = MAX_FAILURE_LINES) -> list[str]:
    """Lines unchanged when short; otherwise failures from before the tail, a marker, then the last `tail` lines.

    Each failure line brings up to CONTEXT lines after it, stopping at a blank line or "Stack Trace:". Failure lines
    come first in the max_failures budget, so context never pushes one out."""
    if len(lines) <= tail:
        return lines
    head, last = lines[:-tail], lines[-tail:]
    hits = [i for i, line in enumerate(head) if FAILURE.search(line)][:max_failures]
    keep = set(hits)
    for hit in hits:
        for i in range(hit + 1, min(hit + 1 + CONTEXT, len(head))):
            if len(keep) >= max_failures or head[i].strip() in ("", "Stack Trace:"):
                break
            keep.add(i)
    failures = [head[i] for i in sorted(keep)]
    dropped = len(head) - len(failures)
    marker = f"... [{dropped} lines cut by the gamedev plugin; failures kept, last {tail} lines follow] ..."
    return failures + [marker] + last


def main() -> int:
    data = sys.stdin.buffer.read().decode("utf-8", errors="replace")
    out = cap(data.splitlines())
    sys.stdout.buffer.write(("\n".join(out) + ("\n" if out else "")).encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
