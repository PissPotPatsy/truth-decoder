# ADR-003: Outside evidence is proposed, never filed automatically

**Status:** Accepted. Superseded in part by ADR-004 (tiers follow the kind of evidence, not the source).
**Date:** 2026-10-07

## Context
The scout, citation trail and fact-check search bring in evidence from outside services, and models assess it. Automatic filing would let one bad assessment change a verdict unseen.

## Decision
- Every outside item is a candidate until a person accepts it.
- The model's assessment is shown and can be edited before filing.
- Retracted works drop to tier 6. (Tiers were first capped by the kind of source; ADR-004 replaced that.)
- OpenAlex is the primary search service; Crossref is used when OpenAlex searching is unavailable.
- Retraction status is checked in both, and a retraction recorded by either counts. Crossref's withdrawal and removal notices count as retractions.
- A retraction learned later, by a check or by filing the work again, also drops evidence already filed from it. Nothing clears it on refiling.
- A candidate whose status wasn't checked says so.

## Consequences
- Easier: trusting the archive, since every item has a person behind it.
- Harder: filing takes clicks. The review queue in release 3 is where batch acceptance belongs, if it's needed.
- Revisit: auto-filing only for verification results (confirmed DOIs, retractions), which are mechanical rather than interpretive.
