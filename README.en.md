# Shim

[简体中文](README.md)

**Small additions. Essential capabilities.**

Shim gives agents complementary ways of thinking rather than prescribing execution procedures.

| Skill | Purpose |
|---|---|
| [explain-clearly](skills/explain-clearly/SKILL.md) | Reconstruct unfamiliar concepts in the reader's existing conceptual space |
| [cross-domain-research](skills/cross-domain-research/SKILL.md) | Expand the possibility space through research across disciplines |
| [clarify-requirements](skills/clarify-requirements/SKILL.md) | Preserve user intent, ambiguity, and unresolved decisions |
| [recursive-system-design](skills/recursive-system-design/SKILL.md) | Reason recursively about systems and cross-level consistency |
| [optloop](skills/optloop/SKILL.md) | Docker-isolated iterative optimization supervisor |

The first four contain only principles and optional references, not mandatory workflows, scripts, hooks, or state machines. OptLoop retains its independent runtime.

## Install

Claude Code:

```text
/plugin marketplace add marcas-G/agent-skills
/plugin install thinking@agent-skills
/plugin install optloop@agent-skills
```

Other compatible agents:

```bash
git clone https://github.com/marcas-G/agent-skills.git
cd agent-skills
python3 scripts/install.py --agent universal
python3 scripts/install.py --agent codex --only cross-domain-research
```

Use `--scope project` or an agent-specific location as needed. `--no-runtime` omits OptLoop's runtime payload. See [compatibility](docs/compatibility.md).

## Migration

The old IDs plain, cross-domain-exploration, req-collect, and fractal correspond to the first four skills above. The thinking plugin replaces plainkit, req-collector, and fractal. Refresh the marketplace and uninstall old plugins as appropriate to avoid retaining old hooks. Remove separately installed old skill directories manually; the installer does not delete old directories or personal state. OptLoop's implementation and installation ID are unchanged.

## Structure and validation

Portable skills live in `skills/`. The thinking plugin mirrors the four Markdown-only skills; `plugins/optloop/` retains the complete runtime. References are optional. See [SOURCES.md](SOURCES.md) for attribution.

```bash
python3 -m pip install "PyYAML>=6,<7"
python3 scripts/check_catalog.py
python3 -m unittest discover -s tests -v
```

Structural checks and installer tests do not establish model capability gains or runtime integration.
