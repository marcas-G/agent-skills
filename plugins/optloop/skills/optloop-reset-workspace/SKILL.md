---
name: optloop-reset-workspace
description: Reset OptLoop outer supervisor state for the current repository. Use when the user asks to reset OptLoop, clear OptLoop state, reset workspace state, recover from a bad OptLoop run, or run the former /optloop:reset-workspace command.
---

# OptLoop Reset Workspace

## Action

Use the local shell to run the following command with the installed package's absolute path:

```text
bash <installed-plugin-root>/bin/optloop reset
```

Resolve `<installed-plugin-root>` from the absolute path of this loaded SKILL.md: it is the directory two levels above the skill directory (`<root>/skills/optloop-reset-workspace/SKILL.md`). For example, use the installed plugin or extension package path provided by the host. Verify that the package's `bin/optloop` and `scripts/optloop.py` exist before calling it. Quote the absolute executable path as a single shell argument. Run from the user's target Git project, not from the plugin directory. If the complete package is missing, report that dependency; do not fetch, install or launch an alternate package automatically.

## Rules

- Do not inspect repository files before resetting.
- Do not manually delete project files.
- Explain that reset deletes outer logs and copied runtime home, not .optloop-runtime research evidence or Git changes. Return the actual command result.
