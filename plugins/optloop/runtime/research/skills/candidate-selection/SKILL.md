---
name: candidate-selection
description: Choose informative optimization hypotheses from system understanding, measurements, research evidence and prior attempts; avoid repeated low-information experiments.
---

The aim is not to propose as many edits as possible, but to reduce uncertainty about mechanisms that matter to the objective. An optimization hypothesis should explain why a change would affect the desired outcome under relevant conditions.

Use evidence such as profiles, data flow, architecture, tests, real usage, prior experiments, and analogous mechanisms from other domains. Consider alternative explanations for measured behavior. Prefer hypotheses whose outcomes can distinguish among those explanations; don't force every investigation into an immediate code patch.

Review similar past attempts before retrying a direction. A failed implementation does not prove the mechanism impossible, and an inconclusive measurement is not a negative result. Separate failure causes: incorrect premise, implementation defect, correctness regression, inadequate experiment, insufficient effect, or changed conditions. Revisit an idea only when there is a reason to expect new information.

Scope the intervention to allow meaningful attribution. The next useful action may be a measurement improvement, an investigation of unexplained results, a simpler design, or a different hypothesis. Record why the action matters and what observation would change your mind.

See [candidate search record](examples/candidate-search-record.md) for an optional example.
