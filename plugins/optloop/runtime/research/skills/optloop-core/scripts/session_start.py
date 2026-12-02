#!/usr/bin/env python3
from __future__ import annotations

import os
from pathlib import Path

from ensure_runtime_layout import ensure_layout
from research_context import render_context


def main() -> int:
    root = Path((os.environ.get("OPTLOOP_PROJECT_DIR") or os.environ.get("CLAUDE_PROJECT_DIR")) or Path.cwd()).resolve()
    ensure_layout(root)
    print(render_context(root, limit=6))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
