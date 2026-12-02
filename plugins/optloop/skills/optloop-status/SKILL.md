---
name: optloop-status
description: Show the current OptLoop supervisor status for a repository. Use when the user asks for OptLoop status, loop phase, runtime state, active container, or the former /optloop:status command.
---

# OptLoop Status

## Action

Use the local shell to run the following command with the installed package's absolute path:

```text
bash <installed-plugin-root>/bin/optloop status
```

Resolve `<installed-plugin-root>` from the absolute path of this loaded SKILL.md: it is the directory two levels above the skill directory (`<root>/skills/optloop-status/SKILL.md`). For example, use the installed plugin or extension package path provided by the host. Verify that the package's `bin/optloop` and `scripts/optloop.py` exist before calling it. Quote the absolute executable path as a single shell argument. Run from the user's target Git project, not from the plugin directory. If the complete package is missing, report that dependency; do not fetch, install or launch an alternate package automatically.

## Rules

- Do not infer status from chat history.
- Return the command output only.
