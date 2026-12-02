---
name: optloop-start-loop
description: Start the OptLoop background runner for the current repository. Use when the user asks to start OptLoop, launch the optimization work, start the background runner, or run the former /optloop:start-loop command.
---

# OptLoop Start Loop

## Action

Run one Bash command using the installed plugin root absolute path:

```text
bash <installed-plugin-root>/bin/optloop-launch
```

Before calling Bash, replace `<installed-plugin-root>` with the absolute path
of this installed plugin directory. The final Bash command must not contain
shell expansion, command substitution, fallback probing, globs, or environment
variable references.

If the user specifies an optimization goal or constraints, first persist them with `bash <installed-plugin-root>/bin/optloop goal '<user objective>'`, passing the actual user intent as one safely shell-quoted argument. Do not invent constraints or silently replace an existing goal. If setting the goal fails, report the error rather than launching with a different goal.

## Rules

- Do not impose a benchmark or method on the worker before launch.
- Report whether the supervisor acquired its lock. Initialization and worker readiness are separate; use status to check them.
