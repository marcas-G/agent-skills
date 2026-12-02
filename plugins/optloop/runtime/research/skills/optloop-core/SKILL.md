---
name: optloop-core
description: Guide a bounded autonomous optimization research session, with objective fidelity, evidence-based decisions, durable continuity and recovery.
---

A session is a unit of research progress, not a required sequence of operations. Reconstruct what is known, what is uncertain, and what is worth investigating next. Use the operator's objective as the criterion for usefulness.

Keep the accepted state distinct from experiments. Preserve comparison validity, correctness constraints, provenance and evidence. The coordinating worker owns promotion and primary state. Persist important discoveries and decisions before leaving the session, including negative results, their limitations, and the next research direction.

The runtime state schema and existing phases are a vocabulary for observability, not a workflow that must be followed in order. Reuse them when useful. Do not invent a successful outcome because a session ended normally. If a run was interrupted, reconcile the evidence and Git state first.

## Optional tools

Tools are under the installed skill's `scripts/` directory (normally `$HOME/.optloop/skills/optloop-core/scripts/`):

- `ensure_runtime_layout.py`: initialize missing runtime layout without discarding existing state.
- `render_runtime_status.py`: inspect current durable state.
- `research_context.py --limit 8`: bounded recent-attempt context; use `--query 'cache'` to retrieve matching older evidence.
- `comparison_protocol.py capture ...` / `compare ...`: fingerprint explicitly declared evaluation inputs to detect protocol drift.

See [handoff](references/work-session-handoff.md) and [state examples](examples/state-transitions.md). These are support tools and references, not an alternative to project-specific research judgment.
