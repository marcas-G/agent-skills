# Origins, provenance and portability

This repository consolidates **general-purpose** skills and Claude Code plugins originally developed in separate repositories. Original project repositories are left untouched. Sources were copied from their default branches on 2026-11-16, and project-specific artifacts, examples containing user project state, generated binary caches, and engineering process documents were deliberately excluded.

| Bundled directory | Original source | Mode |
|---|---|---|
| `plugins/plainkit/` | https://github.com/marcas-G/plainkit (main) | Source plugin, originally 3 skills; plain and termcard consolidated into plain on 2026-12-02 |
| `plugins/req-collector/` | https://github.com/marcas-G/req-collector (main) | Runtime and instruction files only |
| `plugins/fractal/` | https://github.com/marcas-G/fractal (main) | Runtime, 10 stage skills, hooks, tests; no cached bytecode |
| `plugins/optloop/` | https://github.com/marcas-G/optloop (master; original `plugins/optloop/` subfolder) | Full plugin runtime |

Portable `skills/plain`, `skills/cross-domain-exploration`, and `skills/req-collect` mirror the bundled plugin instructions and supporting files. On 2026-12-02, `plain` and `termcard` were consolidated; both original example sets are retained in `plain`. The `req-collect` YAML description was normalized to a folded scalar in both mirrored copies so strict YAML-based agent loaders can parse it; its workflow body is unchanged. Other top-level skill entrypoints are cross-agent adapters and **must not be confused with full enforcement or hooks**.

The private original repository `req-collector` was selectively copied into this **public** consolidated distribution at the repository owner's request. No engineering notes or project-specific state were copied. The previously bundled `refactor-agent` and `test-enforcer` were removed from the active distribution on 2026-12-02; Git history and original repositories are unchanged.

The original `plainkit` and `fractal` license files are kept beside their code. Do not assume all components share the same license; check origin and ownership before external redistribution.

## Capability differences

- **Claude Code Marketplace**: original hooks, command files, scripts and agents distributed as 4 complete native plugins.
- **Codex, Cursor, OpenCode, Gemini CLI, GitHub Copilot**: 5 standard Agent Skills with optional bundled runtime files. The `SKILL.md` frontmatter and folder conventions are portable; Claude-specific hook/command registration is *not* portable.
- An individual skill being discovered does not prove every corresponding runtime dependency or CLI is available.
