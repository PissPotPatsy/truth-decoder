# ADR-005: Put both accounts on trial, and keep a ledger of anomalies

**Status:** Accepted
**Date:** 2026-10-08

## Context
Grading only alternative claims treats the mainstream account as the default that never has to earn its grade. Anomalies that the standard account struggles with were scattered across claim cards or missing.

## Decision
- Orthodox counterpart claims are first-class claims (stance "orthodox"), linked by RIVAL_OF edges and graded by the same pipeline and rubric.
- The anomaly ledger records observations, every explanation on offer from both sides, what would settle it, and a status that can move either way, including "overturned the consensus". Entries are never deleted for being explained.
- Verdicts still follow the evidence on file. Being unorthodox earns no credit; neither does being orthodox.

## Consequences
- The archive shows where the mainstream is strong, where it is weak, and where it has been wrong before.
- More claims to maintain; each contest needs evidence on both claims.
