# Shim

[English](README.en.md)

**Small additions. Essential capabilities.**

Shim 为 Agent 提供微小而关键的思想补充：不替 Agent 规定执行程序，而是改变它认识问题的方式。

| Skill | 思想 |
|---|---|
| [explain-clearly](skills/explain-clearly/SKILL.md) | 认知适配与术语解构 |
| [cross-domain-research](skills/cross-domain-research/SKILL.md) | 跨领域调研，扩大可能性空间 |
| [clarify-requirements](skills/clarify-requirements/SKILL.md) | 理解真实意图，保留歧义与未决 |
| [recursive-system-design](skills/recursive-system-design/SKILL.md) | 递归系统观与整体局部一致性 |
| [optloop](skills/optloop/SKILL.md) | Docker 隔离的持续优化运行时 |

前四个 Skill 只有核心思想、判断原则及可选参考资料，不依赖脚本、Hook、状态机或固定文档格式。Agent 自主决定如何应用。optloop 是需要真实运行时的例外。

## 安装

Claude Code：

```text
/plugin marketplace add marcas-G/agent-skills
/plugin install thinking@agent-skills
/plugin install optloop@agent-skills
```

thinking 包含四个彼此独立的思想型 Skill。optloop 可按需单独安装。

Codex、Cursor、OpenCode、Gemini CLI、Copilot 等：

```bash
git clone https://github.com/marcas-G/agent-skills.git
cd agent-skills
python3 scripts/install.py --agent universal
python3 scripts/install.py --agent codex --only cross-domain-research
```

也可以选择 `--scope project`、`--agent opencode` 等。使用 `--no-runtime` 时不复制 optloop 的运行包。[兼容性说明](docs/compatibility.md)。

## 升级

旧 ID plain、cross-domain-exploration、req-collect、fractal 分别对应上表前四个新 ID。原 plainkit、req-collector、fractal Claude 插件已由 thinking 替代；更新 Marketplace 后可按需卸载旧插件再安装 thinking，避免旧 Hook 生效。此前单独安装的旧 Skill 目录需要用户自行清理，安装器不会自动删除个人数据或旧目录。optloop 的实现和安装 ID 不变。

## 结构

```text
skills/                     # 五个通用 Skill
plugins/thinking/           # 四个思想型 Skill 的 Claude 镜像
plugins/optloop/            # 完整优化运行时
catalog.yaml                # 能力注册表
scripts/                    # 安装与仓库结构验证
```

每个思想型 Skill 的 references/ 都是可选阅读，不是强制工作流。来源见 [SOURCES.md](SOURCES.md)。

## 验证

```bash
python3 -m pip install "PyYAML>=6,<7"
python3 scripts/check_catalog.py
python3 -m unittest discover -s tests -v
```

结构验证与安装器测试不代表模型能力增益或 optloop 实际运行已验证。
