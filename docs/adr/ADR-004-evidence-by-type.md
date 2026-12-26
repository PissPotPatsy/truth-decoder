# ADR-004: Rank evidence by type, not by venue

**Status:** Accepted (supersedes the venue caps in ADR-003)
**Date:** 2026-10-08

## Context
Tiers were capped by the kind of source, so a self-published measurement could never outrank a journal opinion. That ranked authority rather than evidence, and it discounted independent researchers by default.

## Decision
- Six evidence types set the tier: replicated (1), measurement (2), analysis (3), primary text (4), argument (5), testimony (6).
- The kind of source is shown, never used to cap the tier. Retracted sources still drop to tier 6.
- The assessor judges the type from content alone and is told not to consider who wrote it or where it appeared. It isn't told the kind of source, and if it gives no usable type it is asked again; the kind never fills the gap.
- A missing DOI is not a mark against a source. "Detail to verify" is set only when there is no DOI, link or page reference.
- The judge sees each item's stance and tier, not which camp the source belongs to. Contested means tier 1-3 evidence on both sides, whoever produced it.
- Being unorthodox or unpublished is not evidence against a claim, and being widely accepted is not evidence for one. Missing evidence is reported as missing.

## Consequences
- Easier: an independent researcher's data counts as data.
- Harder: the type is a judgement; a person confirms it before filing, and it can be changed.
- The gold set was re-graded under the rule; six verdicts changed.

## Amended 2026-12-25: finding evidence and matching claims
- **Similarity floor:** 0.35 let 99.9% of unrelated texts through with nomic-embed-text, so its floor is 0.60, measured on the gold set. A claim keeps 89% of its own evidence texts, and 20 claims on other subjects find nothing. Embedders nobody has measured must stand 0.15 above the claim's own median. The setting `TD_RETRIEVAL_MIN_SCORE` still applies as a minimum.
- **Same claim or not:** embeddings score a denial 0.9 or more against the claim it denies, so they only find the nearest claim. A text is the same claim only if it has the same words and numbers in the same order. Ways of writing them are evened out: case, punctuation, spelling, contractions and number formats. Anything else becomes its own claim, with the near match shown beside it. An earlier rule that allowed reordered or shorter wordings let 29 of 117 altered claims through in review.
- **Near matches:** everything filed on the near match, from both sides, is put before the judge with its stance left open.
- **Cost:** more near-duplicate claims, in exchange for never returning the opposite verdict.
