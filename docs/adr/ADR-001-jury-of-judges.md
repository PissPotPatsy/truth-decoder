# ADR-001: Offer a jury of judges alongside a single judge

**Status:** Accepted
**Date:** 2026-10-07

## Context
One model grades each claim. Single judges show self-preference and family-specific blind spots, and esoteric claims invite exactly the confident misreadings a single model can share with its training data.

## Decision
Add an optional jury: each juror grades independently from the same advocate and critic arguments.
- **Final grade:** the lower median of the votes.
- **Disagreement:** it lowers confidence and flags the claim for review.
- **Fallback:** if fewer than two jurors answer usably, the single judge decides.

## Options considered
| Option | Bias | Cost per claim | Complexity |
|---|---|---|---|
| A. Single judge (keep) | Highest | 1 call | Low |
| B. Jury, majority vote | Lower | 3 calls | Medium |
| C. Jury, lower median (chosen) | Lower, errs cautious | 3 calls | Medium |
| D. Multi-round debate | Unclear for grading | 6+ calls | High |

## Trade-off analysis
- **Majority vs lower median:** majority vote can't settle a three-way split. The lower median always gives an answer, and when jurors disagree it sides with weaker support, which is the safer error for a truth-finding tool.
- **Debate:** this would multiply cost without published evidence that it improves graded verdicts.

## Consequences
- Easier: spotting genuinely contested claims, and comparing vendors' judgements.
- Harder: cost triples when the jury is on, so it's off by default.
- Revisit: weighting jurors by their `eval_gold` accuracy once the calibration tracker exists.
