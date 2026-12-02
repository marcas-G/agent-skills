---
name: optloop-logs
description: Read recent OptLoop supervisor logs for the current repository without changing runtime state. Use when the user asks for OptLoop logs, recent controller output, or the former /optloop:logs command.
---

# OptLoop Logs

## Action

Use the local shell to run the following command with the installed package's absolute path:

```text
bash <installed-plugin-root>/bin/optloop logs latest
```

Resolve `<installed-plugin-root>` from the absolute path of this loaded SKILL.md: it is the directory two levels above the skill directory (`<root>/skills/optloop-logs/SKILL.md`). For example, use the installed plugin or extension package path provided by the host. Verify that the package's `bin/optloop` and `scripts/optloop.py` exist before calling it. Quote the absolute executable path as a single shell argument. Run from the user's target Git project, not from the plugin directory. If the complete package is missing, report that dependency; do not fetch, install or launch an alternate package automatically.

## Rules

- This is a read-only terminal action.
- Do not tail indefinitely unless the user explicitly asks for live logs.
- Do not run any additional command after the logs command.
- Do not run init, doctor, start, stop, reset, repair, or cleanup commands in the same turn.
- Do not diagnose or fix errors shown in the logs unless the user separately asks for that.
- Return the log command output only, then stop.
