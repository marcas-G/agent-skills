#!/usr/bin/env python3
"""Install portable Shim skills without activating plugins or running their code."""
from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = {"optloop": "optloop"}
PROJECT_LOCATIONS = {
    "universal": ".agents/skills",
    "codex": ".agents/skills",
    "cursor": ".cursor/skills",
    "opencode": ".opencode/skills",
    "gemini": ".gemini/skills",
    "copilot": ".github/skills",
    "claude": ".claude/skills",
}
USER_LOCATIONS = {
    **PROJECT_LOCATIONS,
    "opencode": ".config/opencode/skills",
    "copilot": ".copilot/skills",
}


def discover_skills(root=ROOT):
    return tuple(sorted(p.parent.name for p in (root / "skills").glob("*/SKILL.md")
                        if p.is_file() and not p.parent.is_symlink()))


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--agent", choices=PROJECT_LOCATIONS, default="universal")
    parser.add_argument("--scope", choices=("user", "project"), default="user")
    parser.add_argument("--target", type=Path, help="Override home/project base directory")
    parser.add_argument("--only", nargs="+", choices=discover_skills(),
                        help="Install only selected skills (default: all)")
    parser.add_argument("--no-runtime", action="store_true",
                        help="Omit the OptLoop runtime payload")
    parser.add_argument("--force", action="store_true",
                        help="Replace selected existing skill directories")
    parser.add_argument("--dry-run", action="store_true", help="Preview without writing")
    parser.add_argument("--list", action="store_true", help="Print available skill IDs")
    return parser.parse_args(argv)


def preflight(skill_root, chosen, args):
    errors = []
    for name in chosen:
        source = ROOT / "skills" / name
        destination = skill_root / name
        if not (source / "SKILL.md").is_file():
            errors.append(f"MISSING SOURCE: {source}")
        if destination.is_symlink() or (destination.exists() and not destination.is_dir()):
            errors.append(f"UNSAFE TARGET: {destination}")
        elif destination.exists() and not args.force:
            errors.append(f"EXISTS: {destination} (use --force to replace)")
        if destination.resolve() == source.resolve() or source.resolve() in destination.resolve().parents:
            errors.append(f"TARGET OVERLAPS SOURCE: {destination}")
        if name in RUNTIME and not args.no_runtime:
            payload = ROOT / "plugins" / RUNTIME[name]
            if not (payload / ".claude-plugin/plugin.json").is_file():
                errors.append(f"MISSING RUNTIME: {payload}")
    return errors


def install_one(skill_root, name, no_runtime):
    """Stage a complete copy before replacing a skill; restore on rename failure."""
    destination = skill_root / name
    with tempfile.TemporaryDirectory(prefix=".shim-", dir=skill_root) as work:
        stage = Path(work) / "new"
        backup = Path(work) / "previous"
        shutil.copytree(ROOT / "skills" / name, stage)
        if name in RUNTIME and not no_runtime:
            shutil.copytree(ROOT / "plugins" / RUNTIME[name], stage / "_plugin")
        if destination.exists():
            destination.rename(backup)
        try:
            stage.rename(destination)
        except OSError:
            if backup.exists():
                backup.rename(destination)
            raise


def install(args):
    if args.list:
        print("\n".join(discover_skills()))
        return 0
    root = args.target or (Path.home() if args.scope == "user" else Path.cwd())
    locations = USER_LOCATIONS if args.scope == "user" else PROJECT_LOCATIONS
    skill_root = root.expanduser().resolve() / locations[args.agent]
    chosen = tuple(dict.fromkeys(args.only or discover_skills()))
    errors = preflight(skill_root, chosen, args)
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    for name in chosen:
        print(f"{'PLAN' if args.dry_run else 'INSTALL'} {name} -> {skill_root / name}")
    if args.dry_run:
        return 0
    try:
        skill_root.mkdir(parents=True, exist_ok=True)
        for name in chosen:
            install_one(skill_root, name, args.no_runtime)
    except OSError as exc:
        print(f"INSTALL FAILED: {exc}", file=sys.stderr)
        return 1
    print(f"OK: {len(chosen)} portable skill(s). Native plugins are not activated.")
    return 0


if __name__ == "__main__":
    raise SystemExit(install(parse_args()))
