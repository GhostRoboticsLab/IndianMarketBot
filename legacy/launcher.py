"""Legacy launcher shim — `python legacy/launcher.py` now runs `imbot menu`.

The original Rich-based picker lived here through the v3.0 / v4.0 era; it has
been replaced by the unified Typer CLI. This shim is kept for a transitional
release so muscle memory keeps working.
"""

from __future__ import annotations

import os
import shutil
import sys


def main() -> int:
    imbot = shutil.which("imbot")
    if imbot:
        os.execvp(imbot, [imbot, "menu"])

    # Fallback: run via the current interpreter
    os.execvp(sys.executable, [sys.executable, "-m", "indianmarket", "menu"])


if __name__ == "__main__":
    raise SystemExit(main())
