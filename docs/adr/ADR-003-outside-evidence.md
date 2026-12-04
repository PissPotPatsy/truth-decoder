# ADR-003: Outside evidence is proposed, never filed automatically

**Status:** Accepted
**Date:** 2026-10-07

## Context
The scout, citation trail and fact-check search bring in evidence from outside services, and models assess it. Automatic filing would let one bad assessment change a verdict unseen.

## Decision
- Every outside item is a candidate until a person accepts it.
- The model's assessment is shown and can be edited before filing.
- Tiers are capped by the kind of source, and retracted works drop to tier 6.
- OpenAlex is the primary search service; Crossref is used when OpenAlex searching is unavailable.
- Retraction status is checked in both, and a retraction recorded by either counts.

## Consequences
- Easier: trusting the archive, since every item has a person behind it.
- Harder: filing takes clicks. The review queue in release 3 is where batch acceptance belongs, if it's needed.
- Revisit: auto-filing only for verification results (confirmed DOIs, retractions), which are mechanical rather than interpretive.
