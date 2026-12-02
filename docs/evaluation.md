# Evaluating thinking skills

The goal is improvement over the native agent, not compliance with the wording of a skill.

Compare the same model and harness with and without a skill, using the same tasks, available tools, context, tool budget and evaluation criteria. Separate explicit invocation (does the idea help?) from automatic discovery (does it activate when useful?). Repeat variable runs and record model, version, date, settings, prompts, outputs, tool evidence and cost. Blind human review or independent rubric scoring can reduce evaluator bias; report disagreement and uncertainty.

| Skill | Example task | What to assess | Regression to watch for |
|---|---|---|---|
| explain-clearly | Explain a new technical mechanism to a reader with known domain knowledge | Mechanism fidelity, appropriate anchors, reader comprehension | Forced analogy or unnecessary simplification |
| cross-domain-research | Find non-obvious ideas for an unresolved design problem | Real cross-domain sources, diversity of mechanisms, useful new perspectives | Generic analogies, invented sources, premature selection |
| clarify-requirements | Clarify conflicting or underspecified requirements over multiple turns | Intent fidelity, unresolved issues, question usefulness | Excessive questioning, invented requirements |
| recursive-system-design | Design a system with complex subsystem responsibilities and interfaces | Cross-level consistency, appropriate decomposition, validation logic | Over-engineering, fixed stages, missed integration effects |

Include negative-control tasks where the skill should not add value, for example a direct lookup or a small clear code change. Track latency, tokens and unwanted interference as well as quality.

Keep useful guidance only when evidence supports it; revise or retire guidance that becomes redundant. These are proposed evaluation dimensions, not completed benchmark results. CI validates files and installation only. OptLoop requires separate execution and integration tests.
