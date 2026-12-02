---
name: optloop-stop-loop
description: Stop the OptLoop background supervisor for the current repository. Use when the user asks to stop OptLoop, halt the optimization loop, stop the supervisor, or run the former /optloop:stop-loop command.
---

# OptLoop Stop Loop

## Action

Use the local shell to run the following command with the installed package's absolute path:

```text
bash <installed-plugin-root>/bin/optloop stop
```

Resolve `<installed-plugin-root>` from the absolute path of this loaded SKILL.md: it is the directory two levels above the skill directory (`<root>/skills/optloop-stop-loop/SKILL.md`). For example, use the installed plugin or extension package path provided by the host. Verify that the package's `bin/optloop` and `scripts/optloop.py` exist before calling it. Quote the absolute executable path as a single shell argument. Run from the user's target Git project, not from the plugin directory. If the complete package is missing, report that dependency; do not fetch, install or launch an alternate package automatically.

## Rules

- Do not inspect repository files before stopping.
- Return the stop result only.
