# ADR-007: Compute alignments with ERFA's long-term precession and a look-elsewhere check

**Status:** Accepted
**Date:** 2026-10-08

## Context
Alignment claims span 4,500 to 12,500 years. The usual precession formulas (IAU 2006) are accurate for a few thousand years at most; simple linear precession drifts by degrees over 12,000 years. Stars also move on their own.

## Decision
- Positions: SIMBAD J2000 astrometry, ERFA `pmsafe` for space motion, ERFA `ltpb` (Vondrák, Capitaine and Wallace 2011) for precession. Nutation and aberration are ignored as negligible at the precision claims use.
- Constellations: IAU boundaries via Roman (1987). Refraction: Bennett (1982) and Saemundsson (1986).
- Every alignment check reports the fit at each date asked for, the years when it fits, the other catalogue stars that fit the same direction, and how often some star fits every direction at once.

## Consequences
- Results can be checked against published values, and are in the tests.
- The look-elsewhere figures depend on the catalogue (35 bright stars). A larger catalogue would make them more conservative.
