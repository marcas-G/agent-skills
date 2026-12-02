---
name: statistical-acceptance
description: Provide optional statistical tools for repository optimization work when judging repeated benchmark samples; use when the project-specific evidence fits numeric repeated measurements, but do not treat this script as the only valid judgment method.
---

## Bundled Tool

Use when it fits the evidence:

- `scripts/metric_gate.py`

The script accepts JSON files containing either a bare list of samples or an
object with a `samples` list.

## Default Numeric Policy

When the benchmark manifest does not specify otherwise:

- confidence: `0.95`
- minimum relative improvement: `0.03`
- decision set: `ACCEPT`, `REJECT`, `RERUN`

## Freedom

If the project metric is not compatible with repeated numeric samples, use a
project-appropriate method and write the reasoning to attempt evidence. Make the final accept/reject/rerun/block judgment from all available evidence.

## Fixtures

Use the JSON fixtures in `fixtures/` to sanity-check the script or understand
accepted and rejected sample patterns.

## Statistical assumptions

The bundled gate uses independent, unpaired bootstrap resampling by default. Use `--paired` only for genuinely matched observations in the same input order; the script checks equal lengths but cannot verify pairing semantics. Use `--min-absolute-improvement VALUE` for an absolute threshold, including zero or negative baselines; relative thresholds require strictly positive baseline samples. Neither mode handles dependent time-series observations, repeated peeking, or selection bias automatically. Select an appropriate evaluation design before examining candidate results. `INVALID` means invalid inputs; `RERUN` means insufficient evidence or an unsupported relative metric. Neither is acceptance. The gate is optional evidence, not authority to bypass project correctness checks.
