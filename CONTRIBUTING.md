# Contributing to Shim

Shim addresses recurring gaps in agent behavior through the smallest useful intervention.

## Skill design

A new thinking skill should identify a concrete failure mode, offer a distinct way of seeing or judging the problem, and leave execution to the agent. Do not turn ordinary planning, search, implementation or testing into mandatory procedures. Avoid fixed phases, question counts, state schemas and compulsory output formats.

Use a descriptive lowercase hyphenated ID, matching its directory. The description should explain what the skill changes and when it applies. Keep the entry concise; put optional theory, examples and templates in references/. References are not hidden mandatory instructions.

OptLoop is a separate runtime exception. Runtime changes need independent review and validation.

## Repository maintenance

The authoritative thinking skills are in `skills/`. The corresponding directories under `plugins/thinking/skills/` are distribution mirrors; change both in the same commit. Use `catalog.yaml` to describe capabilities, not to prescribe an agent workflow. The installer discovers the actual skill directories. Update documentation and tests when the public interface changes.

Run:

```bash
python -m pip install "PyYAML>=6,<7"
python scripts/check_catalog.py
python -m unittest discover -s tests -v
```

## Evidence and removal

See [evaluation](docs/evaluation.md). Do not claim an improvement without a matched comparison. Remove or simplify guidance that is redundant or degrades capable agents.

Preserve attribution and existing license notices. A public repository is not itself an unrestricted license grant; confirm permissions for new materials.
