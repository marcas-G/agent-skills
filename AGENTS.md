# Maintaining Shim

Shim is a lightweight collection of skills and plugins, not a skill-management framework.

- `skills/` contains independent, portable thinking skills. Each directory has a single authoritative SKILL.md. Use descriptive, lowercase, hyphen-separated IDs and a description that states what the skill changes and when it is useful.
- `plugins/` contains self-contained integrations. A plugin may contain its own skills, tools and runtime. Do not duplicate a plugin as a standalone skill or extract its internal skills without a concrete need.
- Keep thinking skills focused on a recurring agent limitation and the smallest useful cognitive intervention. Do not impose fixed steps, mandatory output formats, question counts, hooks or state machines. Put optional theory and examples in references/.
- Use standard Agent Skills discovery and the existing ecosystem installer. Claude's thinking marketplace entry directly references the standalone directories. Update the native marketplace manifests and both READMEs when public entries change; do not create distribution mirrors or a custom installer. Keep OptLoop's native manifests version-aligned and its portable CLI usable independently.
- Keep OptLoop changes scoped to its plugin. Do not alter its implementation as part of collection maintenance.
- Add auxiliary files only for a demonstrated maintenance or user need. Keep existing attribution and component license notices. Do not infer a new license from public visibility.

## Evidence

When evaluating a thinking skill, compare the same model and harness with and without it under matched tasks, context, tools, budgets and criteria. Distinguish explicit invocation from automatic discovery. Record quality, latency, cost and unwanted interference. Include negative controls and repeat variable runs. Useful dimensions are mechanism fidelity and reader understanding, novelty and groundedness of cross-domain findings, intent fidelity and question usefulness, and cross-level system consistency. Prefer independent evaluation; report uncertainty rather than assuming improvement. Simplify or retire redundant guidance.

CI checks metadata, layout, installation contracts and credential-free runtime behavior. Do not claim model improvements or plugin runtime validation without actual evidence. Add evaluation artifacts when real evaluations exist, not as empty scaffolding.
