#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import tempfile
from pathlib import Path

REQUIRED_DIRS = [
    "attempts",
    "accepted",
    "rejected",
    "baseline",
    "locks",
    "worktrees",
    "benchmarks",
    "results",
    "blockers",
]


def detect_repo_root() -> Path:
    env_root = (os.environ.get("OPTLOOP_PROJECT_DIR") or os.environ.get("CLAUDE_PROJECT_DIR"))
    if env_root:
        return Path(env_root).resolve()
    return Path.cwd().resolve()


def default_state(root: Path) -> dict:
    template = Path(__file__).resolve().parents[1] / "templates" / "default_state.json"
    return json.loads(template.read_text(encoding="utf-8"))


def ensure_layout(root: Path, create: bool = True) -> Path:
    runtime = root / ".optloop-runtime"
    if not runtime.exists() and not create:
        return runtime

    if create:
        runtime.mkdir(parents=True, exist_ok=True)
        for rel in REQUIRED_DIRS:
            (runtime / rel).mkdir(parents=True, exist_ok=True)

        state_path = runtime / "state.json"
        if not state_path.exists():
            # Publish a complete initial state without overwriting a concurrent initializer.
            fd, name = tempfile.mkstemp(prefix=".initial-state-", dir=runtime)
            tmp = Path(name)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as stream:
                    json.dump(default_state(root), stream, indent=2)
                    stream.write("\n")
                    stream.flush()
                    os.fsync(stream.fileno())
                try:
                    os.link(tmp, state_path)
                except FileExistsError:
                    pass
            finally:
                tmp.unlink(missing_ok=True)

        events_path = runtime / "events.jsonl"
        events_path.touch(exist_ok=True)

    return runtime


def main() -> int:
    parser = argparse.ArgumentParser(description="Ensure .optloop-runtime exists and has required files.")
    parser.add_argument("--root", type=Path, default=None)
    parser.add_argument("--no-create", action="store_true")
    args = parser.parse_args()

    root = args.root.resolve() if args.root else detect_repo_root()
    ensure_layout(root, create=not args.no_create)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
