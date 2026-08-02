"""Console entry point: resolve the nearest openspec root and launch the TUI."""

from __future__ import annotations

import sys
from pathlib import Path

from openspec_ui.app import OpenSpecUIApp
from openspec_ui.client import OpenSpecClient


def main(argv: list[str] | None = None) -> int:
    client = OpenSpecClient()
    root = OpenSpecClient.find_root()
    if root is None:
        print(
            "openspec-ui: no `openspec/` root found in the current directory or any parent.",
            file=sys.stderr,
        )
        print(
            "Run `openspec-ui` from inside an OpenSpec project, or create one with "
            "`openspec init`.",
            file=sys.stderr,
        )
        return 2

    app = OpenSpecUIApp(client=client, root=Path(root))
    app.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
