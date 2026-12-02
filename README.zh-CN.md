# Shim

[English](README.md)

**Small additions. Essential capabilities.**

Shim 是一个轻量级 Agent Skills 与 Plugins 集合，针对 Agent 反复出现的能力缺陷，提供必要的思想补充，而非规定执行流程。

## Skills

| Skill | 适用场景 |
|---|---|
| [explain-clearly](skills/explain-clearly/SKILL.md) | 解释虽正确，却没有进入用户已有的认知空间。 |
| [cross-domain-research](skills/cross-domain-research/SKILL.md) | 研究局限于原有领域，过早收敛。 |
| [clarify-requirements](skills/clarify-requirements/SKILL.md) | 需求存在歧义、矛盾，或 Agent 将推断当作用户意图。 |
| [recursive-system-design](skills/recursive-system-design/SKILL.md) | 复杂系统需要分解，同时保持整体与局部的一致性。 |

每个 Skill 独立维护：`SKILL.md` 提供核心思想，`references/` 提供可选理论、方法和案例。无需专用运行时、Hook 或状态机。

## Plugins

| Plugin | 用途 |
|---|---|
| [OptLoop](plugins/optloop/README.md) | Docker 隔离的持续优化监督器，集成自身的 Skill、脚本和运行时。 |

## 安装

### 独立 Skill（兼容 Agent Skills 的平台）

在需要安装 Skill 的项目中使用 [skills CLI](https://github.com/vercel-labs/skills)（需要 Node.js 22.20 或更高版本）。仅选择四个公开的独立 Skill；OptLoop 的内部研究 Skill 不应单独安装。

```sh
npx skills add marcas-G/shim --skill explain-clearly cross-domain-research clarify-requirements recursive-system-design
```

使用 `-a <agent>` 指定平台，也可以同时指定多个平台；使用 `-g` 安装至用户级目录。更多平台见 [支持列表](https://github.com/vercel-labs/skills/blob/main/docs/agents.md)。

| Agent 平台 | skills CLI 标识 | OptLoop 宿主安装 | OptLoop Worker 适配 |
|---|---|---|---|
| Claude Code | `claude-code` | 原生 Marketplace 或 CLI | Claude |
| Codex | `codex` | 原生 Marketplace 或 CLI | Codex |
| Gemini CLI | `gemini-cli` | 本地 Extension 或 CLI | Gemini |
| OpenCode | `opencode` | 独立 CLI | OpenCode |
| Cursor | `cursor` | 独立 CLI | 未实现 |
| GitHub Copilot | `github-copilot` | 独立 CLI | 未实现 |
| 其他 Agent Skills 客户端 | 参见上游列表 | 具备本地 Shell 时可用 CLI | 不代表支持 Worker |

例如，同时向 Codex 和 OpenCode 安装四个 Skill：

```sh
npx skills add marcas-G/shim --skill explain-clearly cross-domain-research clarify-requirements recursive-system-design -a codex opencode
```

也可直接将 `skills/<name>/` 完整目录复制至对应客户端的 Skill 目录。不要在同一客户端重复安装 thinking 插件集合与同名独立 Skill。

### OptLoop Plugin

OptLoop 需要包含脚本、运行时等资源的完整插件包，不能仅安装其操作 Skill。能够调用本地 Shell 的宿主 Agent 可以控制 OptLoop；Docker 内的研究 Agent 则独立选择。

**Claude Code**：在 Claude Code 内执行：

```text
/plugin marketplace add marcas-G/shim
/plugin install thinking@shim
/plugin install optloop@shim
```

thinking 仅是四个独立 Skill 的分发集合，直接引用主源码。

**Codex**：在终端添加 Marketplace：

```sh
codex plugin marketplace add marcas-G/shim
```

在支持本地插件的 Codex 插件界面中选择 Shim 下的 OptLoop。四个独立 Skill 使用前述标准安装方式。参见 [本地插件安装文档](https://developers.openai.com/plugins/build/plugins)。

**Gemini CLI**：从完整仓库安装 Extension：

```sh
git clone https://github.com/marcas-G/shim.git
gemini extensions install ./shim/plugins/optloop
```

安装后重启 Gemini CLI。参见 [扩展参考文档](https://geminicli.com/docs/extensions/reference/)。

**OpenCode、Cursor、Copilot 等支持本地 Shell 的客户端**：使用完整仓库与独立 CLI：

```sh
git clone https://github.com/marcas-G/shim.git
```

在目标 Git 项目中调用 `bash /absolute/path/to/shim/plugins/optloop/bin/optloop agent codex`（也可选择 `claude`、`gemini`、`opencode`），随后通过同一个入口运行 `goal`、`launch`、`status`、`stop`。具体见 [OptLoop 文档](plugins/optloop/README.md)。需要本地 Shell 权限及 Docker。CLI 方式不等于在宿主平台安装原生插件，原生安装也不等于已验证模型授权执行。

### 旧版迁移

如果安装过旧版，请先移除 agent-skills Marketplace 及其插件，再添加 shim；已添加 shim 的用户更新 Marketplace 即可。旧的独立 Skill（plain、cross-domain-exploration、req-collect、fractal、optloop）按需手动清理，不删除个人数据。原 Python 安装器已退役，由标准安装方式替代。

## 仓库结构

```text
skills/                   # 独立思想型 Skill
plugins/optloop/          # 完整插件
.claude-plugin/           # Claude Marketplace
.agents/plugins/          # Codex Marketplace
.github/                  # 仓库校验
AGENTS.md                 # 维护原则
```

CI 验证结构、安装契约及不调用模型的 OptLoop Docker 生命周期，不代表实际模型能力增益或已验证授权模型执行。维护及评估原则见 [AGENTS.md](AGENTS.md)。各组件原有许可证保留在相应目录，暂不设统一仓库许可证。
