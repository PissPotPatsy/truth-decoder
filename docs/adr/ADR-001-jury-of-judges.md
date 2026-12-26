# ADR-001: Offer a jury of judges alongside a single judge

**Status:** Accepted
**Date:** 2026-10-07

## Context
One model grades each claim. Single judges show self-preference and family-specific blind spots, and esoteric claims invite exactly the confident misreadings a single model can share with its training data.

## Decision
Add an optional jury: each juror grades independently from the same advocate and critic arguments.
- **Final grade:** the lower median of the votes.
- **Disagreement:** it lowers confidence and flags the claim for review.
- **Fallback:** if fewer than two jurors answer usably, the single judge decides. A juror that can't be reached counts as no vote.
- **Untestable:** if most votes say the claim can't be tested, that is the answer.
- **Counting:** agreement is counted over the votes cast, not the seats. Documented and established share a rank, so they agree.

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

## Amended 2026-12-25: what a rejected answer leaves behind
This applies to the single judge and the jury alike.
- **Failed twice:** if an answer still cites invented ids, misquotes or breaks the scale after its retry, only the sentences that pass are kept. The claim is marked for review with no grade, and the rejected grade goes in the notes. It never caps a dependent claim.
- **Grade against its evidence:** established or documented with nothing in support, contradicted with nothing against, or unsupported against strong uncontested support is flagged for review. So is a grade given one way while the strongest evidence on file points the other way, in both directions. The grade is not changed.
- **Filed stances:** the judge decides how evidence gathered for another claim bears on this one. It can't turn round the stance of evidence a person filed.
- **No evidence either way:** the result is "needs evidence", never a verdict against the claim.
- **Texts filed for another claim:** a verdict may cite one only after the judge has said how it bears on this claim. Otherwise the answer is rejected.
- **Kill switch:** a false origin still decides a claim without a model, until sound, independent, replicated (tier 1) support is on file. Then the judge weighs the evidence and is told about the false origin.
