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
- The look-elsewhere figures depend on the catalogue, so each one names how many stars it counted. An alignment check gives the joint figure twice: for the 35 bright stars claims usually name, and for every star to magnitude 4. For the four Giza shafts that is 2.7% and 9.3% of the 150 dates sampled, one per century from 13,000 BC to AD 2000 (35 and 520 stars).

## Update, December 2026
- The search for dates works on the star's declination, which changes smoothly, and then picks the side and crossing asked for. Searching on altitude reported a date whenever a star passed overhead and its crossing changed sides, and missed dates next to the limit of rising. Against a year-by-year scan of 3,000 random questions from 15,000 BC to AD 2000, it now finds all 1,260 dates and adds none.
- Site pages use the full star list (ADR-008) at every date: stars to magnitude 2 along an axis (49 today, against 26 of the 35 before), and stars to magnitude 4 for the one nearest the pole. The page data names the number of stars considered, and how often a random axis meets one of them: about half the time at ±1° for a typical site, so a star on an axis says little on its own.
- The chance of a Sun or Moon match is worked out for each axis with its own horizon. The other end of the axis is taken as flat, because a published horizon height belongs to one end.
