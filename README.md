# Shim

[简体中文](README.zh-CN.md)

**Small additions. Essential capabilities.**

Shim is a collection of agent skills and plugins that address recurring limitations in agent behavior. The thinking skills offer perspectives and judgment principles rather than prescribed workflows.

## Skills

| Skill | When it helps |
|---|---|
| [explain-clearly](skills/explain-clearly/SKILL.md) | An explanation is technically correct but does not connect to the reader's existing knowledge. |
| [cross-domain-research](skills/cross-domain-research/SKILL.md) | Research is stuck within the original domain or converges too early. |
| [clarify-requirements](skills/clarify-requirements/SKILL.md) | User intent is ambiguous, conflicting, or silently replaced by assumptions. |
| [recursive-system-design](skills/recursive-system-design/SKILL.md) | A complex system needs decomposition without losing consistency between the whole and its parts. |

Each skill is self-contained. Its `SKILL.md` describes the core idea; `references/` contains optional background and examples. No dedicated runtime, hooks or state machine is required.

## Plugins

| Plugin | Purpose |
|---|---|
| [OptLoop](plugins/optloop/README.md) | A Docker-isolated supervisor for iterative optimization, measurement and rollback. It contains its own skills, scripts and runtime. |

## Install

For agents supporting [Agent Skills](https://agentskills.io/specification), use the [skills CLI](https://github.com/vercel-labs/skills) to install a selected skill:

```sh
npx skills add marcas-G/shim --skill cross-domain-research
```

Or select all four standalone skills explicitly:

```sh
npx skills add marcas-G/shim --skill explain-clearly --skill cross-domain-research --skill clarify-requirements --skill recursive-system-design
```

You can also copy a selected directory from `skills/` into your agent's skill directory. Preserve its reference files.

### Claude Code

Run these commands inside Claude Code:

```text
/plugin marketplace add marcas-G/shim
/plugin install thinking@shim
```

The thinking entry references the four standalone skill directories directly; it is a distribution group, not another implementation.

OptLoop is installed separately:

```text
/plugin install optloop@shim
```

See [OptLoop's README](plugins/optloop/README.md) for its prerequisites and runtime instructions. Installing a standalone skill does not install or start OptLoop.

### Migration

If you installed an earlier version, remove the old `agent-skills` marketplace and its plugins before adding `shim`. Refresh `shim` if already installed. Remove obsolete standalone copies (plain, cross-domain-exploration, req-collect, fractal, optloop) manually when appropriate; preserve any personal data. The custom Python installer is retired in favor of standard skill installation.

## Repository

```text
skills/                   # Standalone thinking skills
plugins/optloop/          # Self-contained plugin
.claude-plugin/           # Claude marketplace
.github/                  # Repository validation
AGENTS.md                 # Maintenance principles
```

CI checks structure and metadata, not capability gains or runtime integration. See [AGENTS.md](AGENTS.md) for maintenance and evaluation principles. Existing component license notices remain in their respective directories; there is no blanket repository-wide license yet.
