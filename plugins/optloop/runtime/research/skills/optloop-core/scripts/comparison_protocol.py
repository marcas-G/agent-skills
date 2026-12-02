#!/usr/bin/env python3
"""Fingerprint declared evaluation inputs; does not judge optimization outcomes."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys


def capture(root: Path, paths: list[str], scope: str):
    root = root.resolve()
    if not paths:
        raise ValueError("Declare at least one protocol file")
    if not scope.strip():
        raise ValueError("Declare an objective/protocol scope label")
    files = {}
    for name in paths:
        path = (root / name).resolve()
        try:
            relative = path.relative_to(root).as_posix()
        except ValueError as exc:
            raise ValueError(f"Protocol input is outside the evaluation root: {name}") from exc
        if not path.is_file():
            raise ValueError(f"Protocol input is not a file: {name}")
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        files[relative] = digest.hexdigest()
    return {"version": 1, "scope": scope, "files": files}


def validate_snapshot(value):
    if not isinstance(value, dict) or value.get("version") != 1:
        raise ValueError("Invalid snapshot version")
    scope = value.get("scope")
    files = value.get("files")
    if not isinstance(scope, str) or not scope.strip() or not isinstance(files, dict) or not files:
        raise ValueError("Invalid snapshot scope or files")
    for name, digest in files.items():
        if not isinstance(name, str) or not isinstance(digest, str) or len(digest) != 64:
            raise ValueError("Invalid snapshot file digest")
        int(digest, 16)
    return value


def compare(baseline, candidate):
    baseline = validate_snapshot(baseline)
    candidate = validate_snapshot(candidate)
    a, b = baseline["files"], candidate["files"]
    changed = sorted(k for k in a.keys() & b.keys() if a[k] != b[k])
    missing = sorted(a.keys() - b.keys())
    added = sorted(b.keys() - a.keys())
    same_scope = baseline["scope"] == candidate["scope"]
    return {"compatible_declared_inputs": same_scope and not (changed or missing or added),
            "same_scope": same_scope, "changed": changed, "missing": missing, "added": added,
            "limitations": "Only declared file bytes and scope are compared; execution conditions and correctness are not verified."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    c = sub.add_parser("capture")
    c.add_argument("--root", type=Path, default=Path.cwd())
    c.add_argument("--scope", required=True)
    c.add_argument("files", nargs="+")
    v = sub.add_parser("compare")
    v.add_argument("baseline", type=Path)
    v.add_argument("candidate", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "capture":
            result = capture(args.root, args.files, args.scope)
            status = 0
        else:
            result = compare(json.loads(args.baseline.read_text(encoding="utf-8")),
                             json.loads(args.candidate.read_text(encoding="utf-8")))
            status = 0 if result["compatible_declared_inputs"] else 1
        print(json.dumps(result, indent=2, sort_keys=True))
        return status
    except (OSError, ValueError) as exc:
        print(f"Protocol error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
