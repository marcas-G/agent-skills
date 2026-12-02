---
name: optloop-start-loop
description: Start the OptLoop background runner for the current repository. Use when the user asks to start OptLoop, launch the optimization work, start the background runner, or run the former /optloop:start-loop command.
---

# OptLoop Start Loop

## Action

Use the local shell to run the following command with the installed package's absolute path:

```text
bash <installed-plugin-root>/bin/optloop-launch
```

Resolve `<installed-plugin-root>` from the absolute path of this loaded SKILL.md: it is the directory two levels above the skill directory (`<root>/skills/optloop-start-loop/SKILL.md`). For example, use the installed plugin or extension package path provided by the host. Verify that the package's `bin/optloop` and `scripts/optloop.py` exist before calling it. Quote the absolute executable path as a single shell argument. Run from the user's target Git project, not from the plugin directory. If the complete package is missing, report that dependency; do not fetch, install or launch an alternate package automatically.

If the user specifies an optimization goal or constraints, first persist them with `bash <installed-plugin-root>/bin/optloop goal '<user objective>'`, passing the actual user intent as one safely shell-quoted argument. Do not invent constraints or silently replace an existing goal. If setting the goal fails, report the error rather than launching with a different goal.

If the user explicitly selects a runtime, first call the installed CLI with `agent claude|codex|gemini|opencode` using the selected name (while the supervisor is stopped). Do not change the platform silently.

## Rules

- Do not impose a benchmark or method on the worker before launch.
- Report whether the supervisor acquired its lock. Initialization and worker readiness are separate; use status to check them.
