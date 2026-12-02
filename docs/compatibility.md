# Cross-agent compatibility matrix

Portable skills follow the `SKILL.md` directory convention, while the Claude Code Marketplace installs complete native plugins. These are **different installation methods**.

| Agent | User skill directory | Project skill directory | Mode |
|---|---|---|---|
| Claude Code | `~/.claude/skills` | `.claude/skills` | 5 portable skills; also 2 native Marketplace plugins |
| Codex | `~/.agents/skills` | `.agents/skills` | 5 portable skills |
| Cursor | `~/.cursor/skills` | `.cursor/skills` | 5 portable skills; `.agents/skills` also recognized |
| OpenCode | `~/.config/opencode/skills` | `.opencode/skills` | 5 portable skills; `.agents/skills` also recognized |
| Gemini CLI | `~/.gemini/skills` | `.gemini/skills` | 5 portable skills; `.agents/skills` also recognized |
| GitHub Copilot CLI | `~/.copilot/skills` | `.github/skills` | 5 portable skills; `.agents/skills` also recognized |

`python3 scripts/install.py --agent universal` puts portable skills at `~/.agents/skills`, using the shared location. When in doubt, select the agent-specific target; discovery depends on the agent version and configuration. For Claude Code's native plugin commands/hooks, install through the Marketplace instead. To install into project workspace, use `--scope project`, or add `--target /path/to/project`.

**Portable limitations:** Claude-specific hooks, commands, subagent registration and stateful enforcement do not automatically work in another agent. Only `optloop` includes a runtime payload in `_plugin/` unless `--no-runtime` is specified. The other four skills are self-contained Markdown guidance and optional references, with no native hooks or scripts. Runtime existence does not imply execution or agent integration. OptLoop also requires Docker/Claude CLI credentials.

## Source documentation

- [Agent Skills specification](https://agentskills.io/specification)

- [Codex Agent Skills](https://learn.chatgpt.com/docs/build-skills)
- [Cursor Agent Skills](https://cursor.com/docs/skills)
- [OpenCode Skills](https://opencode.ai/docs/skills)
- [Gemini CLI Skills](https://geminicli.com/docs/cli/skills/)
- [GitHub Copilot Skills](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-skills)
- [Claude Code plugin marketplaces](https://code.claude.com/docs/en/plugin-marketplaces)
