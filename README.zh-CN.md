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

对于支持 [Agent Skills](https://agentskills.io/specification) 的 Agent，可以通过 [skills CLI](https://github.com/vercel-labs/skills) 安装指定 Skill：

```sh
npx skills add marcas-G/shim --skill cross-domain-research
```

或者明确选择全部四个独立 Skill：

```sh
npx skills add marcas-G/shim --skill explain-clearly --skill cross-domain-research --skill clarify-requirements --skill recursive-system-design
```

也可直接将 `skills/` 下所需的目录复制到目标 Agent 的 Skill 目录，保留参考资料。

### Claude Code

在 Claude Code 中执行：

```text
/plugin marketplace add marcas-G/shim
/plugin install thinking@shim
```

thinking 仅是四个独立 Skill 的分发集合，直接引用主源码，不存在重复实现。

OptLoop 单独安装：

```text
/plugin install optloop@shim
```

运行环境和配置见 [OptLoop 文档](plugins/optloop/README.md)。安装独立 Skill 不会安装或启动 OptLoop。

### 旧版迁移

如果安装过旧版，请先移除 agent-skills Marketplace 及其插件，再添加 shim；已添加 shim 的用户更新 Marketplace 即可。旧的独立 Skill（plain、cross-domain-exploration、req-collect、fractal、optloop）按需手动清理，不删除个人数据。原 Python 安装器已退役，由标准安装方式替代。

## 仓库结构

```text
skills/                   # 独立思想型 Skill
plugins/optloop/          # 完整插件
.claude-plugin/           # Claude Marketplace
.github/                  # 仓库校验
AGENTS.md                 # 维护原则
```

CI 验证文件结构和元数据，不代表实际能力增益或运行时集成通过。维护及评估原则见 [AGENTS.md](AGENTS.md)。各组件原有许可证保留在相应目录，暂不设统一仓库许可证。
