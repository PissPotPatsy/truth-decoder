# ADR-006: Agent skills file analyses beside claims; only evidence moves verdicts

**Status:** Accepted
**Date:** 2026-10-08

## Context
Four agent skills (esoteric-truth-decoder, archaeoastronomy-verifier, memetic-epidemiologist, webgl-state-machine-architect) work alongside the app. Their directives differ from the app's grading rules, and their outputs are long reports, graphs and computations.

## Decision
- Skills read through stable endpoints: a claim brief, the archive graph (with a JSON Schema contract), the sky engine and the coincidence CLI.
- Skill output is filed as an analysis attached to a claim or anomaly. It is shown as context and never changes a verdict.
- The app checks what it can: the decoder's graph is validated and clamped, and the archaeoastronomy verifier's alignments are recomputed with the app's own sky engine and shown beside the skill's figures.
- To move a verdict, a skill files evidence through the normal evidence API, with an evidence type, and a person can review it.
- Other local apps (such as a Tauri app) may read through CORS; nothing outside the app can write.

## Consequences
- The skills keep their own voice and directives; the archive keeps its rules. Disagreements between them are visible side by side rather than resolved silently.
- A skill's findings need one extra step (filing a source) to count as evidence.
