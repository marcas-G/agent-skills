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

### Standalone skills (all compatible agents)

Use [skills CLI](https://github.com/vercel-labs/skills) (Node.js 22.20+) from the project that should receive the skills. Select only the four public standalone skills; the OptLoop runtime contains internal skills that must not be installed independently.

```sh
npx skills add marcas-G/shim --skill explain-clearly cross-domain-research clarify-requirements recursive-system-design
```

Add `-a <agent>` to target a specific agent, or multiple agent IDs to install into several clients. Add `-g` for user-wide installation. See the [supported agents list](https://github.com/vercel-labs/skills/blob/main/docs/agents.md).

| Agent | skills CLI ID | OptLoop host installation | OptLoop worker adapter |
|---|---|---|---|
| Claude Code | `claude-code` | Native marketplace or CLI | Claude |
| Codex | `codex` | Native marketplace or CLI | Codex |
| Gemini CLI | `gemini-cli` | Local extension or CLI | Gemini |
| OpenCode | `opencode` | Standalone CLI | OpenCode |
| Cursor | `cursor` | Standalone CLI | Not implemented |
| GitHub Copilot | `github-copilot` | Standalone CLI | Not implemented |
| Other Agent Skills clients | See upstream list | CLI if local shell is available | Not implied |

For example, install the four skills into Codex and OpenCode:

```sh
npx skills add marcas-G/shim --skill explain-clearly cross-domain-research clarify-requirements recursive-system-design -a codex opencode
```

Alternatively copy a selected `skills/<name>/` folder into the client's supported skill directory, including its references. Do not install both the native thinking group and separate copies of the same skills in one client.

### OptLoop plugin

OptLoop needs a complete package, including its scripts and runtime. Installing its individual control skills alone is not sufficient. A host agent that can execute a local shell may control OptLoop; the agent running inside Docker is independently selected.

**Claude Code** — in Claude Code:

```text
/plugin marketplace add marcas-G/shim
/plugin install thinking@shim
/plugin install optloop@shim
```

The thinking entry directly references the four standalone skills; it is a distribution group, not another implementation.

**Codex** — add the marketplace from the terminal:

```sh
codex plugin marketplace add marcas-G/shim
```

Install OptLoop from the Shim marketplace in a supported local Codex plugin interface. The four independent skills use the standard installer above. See [local plugin installation](https://developers.openai.com/plugins/build/plugins).

**Gemini CLI** — install OptLoop as an extension from a complete checkout:

```sh
git clone https://github.com/marcas-G/shim.git
gemini extensions install ./shim/plugins/optloop
```

Restart Gemini CLI after installation. See [extension reference](https://geminicli.com/docs/extensions/reference/).

**OpenCode, Cursor, Copilot and other local shell-capable clients** — use the complete checkout and the portable CLI:

```sh
git clone https://github.com/marcas-G/shim.git
```

From the target Git project, run `bash /absolute/path/to/shim/plugins/optloop/bin/optloop agent codex` (or `claude`, `gemini`, `opencode`), then `goal`, `launch`, `status` and `stop` with that same entrypoint. See [OptLoop's README](plugins/optloop/README.md). Local shell permissions and Docker are required. Native packages do not imply authenticated execution, and the standalone CLI does not install a native plugin in those clients.

### Migration

If you installed an earlier version, remove the old `agent-skills` marketplace and its plugins before adding `shim`. Refresh `shim` if already installed. Remove obsolete standalone copies (plain, cross-domain-exploration, req-collect, fractal, optloop) manually when appropriate; preserve any personal data. The custom Python installer is retired in favor of standard skill installation.

## Repository

```text
skills/                   # Standalone thinking skills
plugins/optloop/          # Self-contained plugin
.claude-plugin/           # Claude marketplace
.agents/plugins/          # Codex marketplace
.github/                  # Repository validation
AGENTS.md                 # Maintenance principles
```

CI checks structure, installation contracts and credential-free OptLoop Docker lifecycle; it does not establish model capability gains or authenticated model execution. See [AGENTS.md](AGENTS.md) for maintenance and evaluation principles. Existing component license notices remain in their respective directories; there is no blanket repository-wide license yet.
