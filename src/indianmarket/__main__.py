"""Allow `python -m indianmarket <subcommand>` to work the same as `imbot ...`.

The CLI's Typer app lives in `indianmarket.cli.__main__` — this top-level
shim simply forwards.
"""

from __future__ import annotations


def main() -> int:
    from .cli.__main__ import main as cli_main
    return cli_main()


if __name__ == "__main__":
    raise SystemExit(main())
