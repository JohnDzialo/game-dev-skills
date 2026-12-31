"""Start programs from PATH only. Import this before starting any program.

Windows looks for a program in the working directory before PATH, so a pull request that adds a git.exe to the project's root
would get it run by our own checks. Setting this variable turns that off, here and in every program we start."""
from __future__ import annotations

import os
import shutil
import sys

os.environ["NoDefaultCurrentDirectoryInExePath"] = "1"


def find_program(name: str) -> str | None:
    """shutil.which without the working directory: Python 3.11's looks there first on Windows, whatever the variable says."""
    if sys.platform != "win32" or os.path.dirname(name):
        return shutil.which(name)  # a name with a folder, like ./build.cmd, means that file
    endings = os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD").split(";")
    names = [name] if name.lower().endswith(tuple(e.lower() for e in endings if e)) else [name + e for e in endings if e]
    folders = [f.strip('"') for f in os.environ.get("PATH", "").split(os.pathsep)]
    paths = (os.path.join(folder, n) for folder in folders if os.path.isabs(folder) for n in names)
    return next((p for p in paths if os.path.isfile(p)), None)
