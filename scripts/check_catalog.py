#!/usr/bin/env python3
"""Validate Shim's catalog, Agent Skills metadata and published mirrors."""
from __future__ import annotations

import json
from pathlib import Path
import re
import sys

import yaml

from install import discover_skills, RUNTIME

ROOT = Path(__file__).resolve().parents[1]
SKILL_NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
CATEGORIES = {"reasoning", "requirements", "engineering", "automation"}


def validate(root=ROOT):
    errors = []

    def require(condition, message):
        if not condition:
            errors.append(message)

    catalog = yaml.safe_load((root / "catalog.yaml").read_text(encoding="utf-8"))
    require(catalog.get("schema_version") == 1, "Unsupported catalog schema")
    records = catalog.get("skills", [])
    ids = [row["id"] for row in records]
    require(len(ids) == len(set(ids)), "Duplicate skill IDs")
    require(set(ids) == set(discover_skills(root)), "Catalog and skill directories differ")

    market = json.loads((root / ".claude-plugin/marketplace.json").read_text(encoding="utf-8"))
    require(market.get("name") == "shim", "Marketplace ID must be shim")
    entries = market.get("plugins", [])
    names = [entry["name"] for entry in entries]
    require(len(names) == len(set(names)), "Duplicate plugin names")
    require(set(names) == {Path(row["native_plugin_path"]).name for row in records},
            "Catalog and marketplace plugins differ")
    require(set(names) == {p.parent.parent.name for p in
            (root / "plugins").glob("*/.claude-plugin/plugin.json")},
            "Plugin directories and marketplace differ")
    for entry in entries:
        name = entry["name"]
        require(entry.get("source") == f"./plugins/{name}", f"{name}: invalid source")
        manifest = root / "plugins" / name / ".claude-plugin/plugin.json"
        require(manifest.is_file(), f"{name}: missing plugin manifest")
        if manifest.is_file():
            require(json.loads(manifest.read_text(encoding="utf-8")).get("name") == name,
                    f"{name}: manifest name mismatch")

    thinking = set()
    for row in records:
        name = row["id"]
        source = root / "skills" / name
        require(len(name) <= 64 and SKILL_NAME.fullmatch(name), f"{name}: invalid skill name")
        require(row.get("repository") == "marcas-G/shim", f"{name}: wrong repository")
        require(row.get("category") in CATEGORIES, f"{name}: invalid category")
        require(row.get("source_path") == f"skills/{name}/SKILL.md", f"{name}: invalid source")
        require(bool(row.get("triggers")), f"{name}: no discovery triggers")
        require(row.get("status") == "bundled-not-runtime-verified",
                f"{name}: unsupported verification claim")
        try:
            body = (source / "SKILL.md").read_text(encoding="utf-8")
            if not body.startswith("---\n"):
                raise ValueError("missing YAML frontmatter")
            _, header, instructions = body.split("---\n", 2)
            front = yaml.safe_load(header)
            require(front.get("name") == name, f"{name}: frontmatter name mismatch")
            desc = front.get("description")
            require(isinstance(desc, str) and 0 < len(desc) <= 1024,
                    f"{name}: invalid description")
            require(bool(instructions.strip()), f"{name}: empty instructions")
        except (OSError, ValueError, AttributeError, yaml.YAMLError) as exc:
            errors.append(f"{name}: invalid SKILL.md: {exc}")

        if row["kind"] == "skill":
            thinking.add(name)
            require(row["native_plugin_path"] == "plugins/thinking", f"{name}: wrong plugin")
            native = root / "plugins/thinking/skills" / name
            portable_files = {p.relative_to(source): p for p in source.rglob("*") if p.is_file()}
            native_files = {p.relative_to(native): p for p in native.rglob("*") if p.is_file()}
            require(portable_files.keys() == native_files.keys(), f"{name}: mirror file list differs")
            for rel, path in portable_files.items():
                require(not path.is_symlink() and
                        (path.suffix == ".md" or path.name == "LICENSE"),
                        f"{name}: unexpected non-document asset {rel}")
                if rel in native_files:
                    require(path.read_bytes() == native_files[rel].read_bytes(),
                            f"{name}: mirror content differs: {rel}")
        elif row["kind"] == "plugin-suite":
            require(name in RUNTIME, f"{name}: runtime missing from installer")
            require(row["native_plugin_path"] == f"plugins/{RUNTIME.get(name)}",
                    f"{name}: runtime path mismatch")
        else:
            errors.append(f"{name}: unknown skill kind")

    require(set(ids) - thinking == set(RUNTIME), "Catalog and installer runtime map differ")
    require(thinking == {p.parent.name for p in
            (root / "plugins/thinking/skills").glob("*/SKILL.md")}, "Thinking skill set differs")
    for path in (root / "plugins/thinking").rglob("*"):
        if path.is_file():
            rel = path.relative_to(root / "plugins/thinking")
            require(not any(part in {"scripts", "hooks", "commands", "agents"} for part in rel.parts)
                    and (path.suffix == ".md" or path.name in {"LICENSE", "plugin.json"}),
                    f"Unexpected runtime asset: {rel}")
    for path in ("plugins/optloop/scripts/optloop.py", "plugins/optloop/bin/optloop",
                 "plugins/optloop/runtime/claude-home/CLAUDE.md"):
        require((root / path).is_file(), f"Missing OptLoop asset: {path}")
    for category in CATEGORIES:
        require((root / "categories" / f"{category}.md").is_file(), f"Missing category {category}")
    for path in ("README.md", "README.en.md", "SOURCES.md", "CONTRIBUTING.md",
                 "docs/compatibility.md", "docs/evaluation.md"):
        require((root / path).is_file(), f"Missing documentation: {path}")
    return errors


if __name__ == "__main__":
    failures = validate()
    for failure in failures:
        print("FAIL:", failure, file=sys.stderr)
    if failures:
        raise SystemExit(1)
    print("PASS: catalog, metadata, Markdown-only thinking skills, mirrors and marketplace")
    print("This is structural validation, not model-effect or runtime validation.")
