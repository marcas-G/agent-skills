---
name: optloop-doctor
description: Run deterministic OptLoop diagnostics for the current repository. Use when the user asks to diagnose OptLoop, check Docker/runtime readiness, verify the worker image/container, or run the former /optloop:doctor command.
---

# OptLoop Doctor

## Action

Use the local shell to run the following command with the installed package's absolute path:

```text
bash <installed-plugin-root>/bin/optloop doctor
```

Resolve `<installed-plugin-root>` from the absolute path of this loaded SKILL.md: it is the directory two levels above the skill directory (`<root>/skills/optloop-doctor/SKILL.md`). For example, use the installed plugin or extension package path provided by the host. Verify that the package's `bin/optloop` and `scripts/optloop.py` exist before calling it. Quote the absolute executable path as a single shell argument. Run from the user's target Git project, not from the plugin directory. If the complete package is missing, report that dependency; do not fetch, install or launch an alternate package automatically.

## Rules

- Do not repair anything automatically.
- Return the diagnostics output only.
