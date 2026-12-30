from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def rules() -> dict[str, Any]:
    """The rules file that setup copies into a project."""
    return json.loads((ROOT / "templates/docs/process/process.json").read_text(encoding="utf-8"))
