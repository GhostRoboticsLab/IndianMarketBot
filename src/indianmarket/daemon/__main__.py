"""`imbot-daemon` — entry point."""

from __future__ import annotations

import asyncio


def main() -> int:
    from .runner import run
    asyncio.run(run())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
