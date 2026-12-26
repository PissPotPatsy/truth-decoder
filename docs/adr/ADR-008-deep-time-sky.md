# ADR-008: Take the sky engine back a million years, with error bars on both the stars and the Earth

**Status:** Accepted
**Date:** 2026-10-08

## Context
Some alternative chronologies put monuments or star lore tens or hundreds of thousands of years back. The engine stopped at 20,000 BC. Going further raises two separate problems:
- **Earth's orientation.** The model in use (Vondrák, Capitaine and Wallace 2011) is built for ±200,000 years. Its expressions carry today's measured change in Earth's flattening; Laskar's numerical solutions hold the flattening fixed. Measured here, the two disagree by 2° at 100,000 BC and 8° at 198,000 BC, growing roughly with the square of time. Nobody has measured how the flattening changed through the ice ages, so neither is known to be right.
- **The stars.** The 35-star catalogue misses stars that were bright long ago and includes some that weren't. Star motions also have measurement errors, which grow with time.

A sky map that is "perfect" at 500,000 BC is not possible. The question is how to give the best available answer and say how uncertain it is.

## Decision
- **Earth's wobble:** Vondrák 2011 (ERFA `ltp`) for dates after 15,000 BC; Laskar's La2004 obliquity and precession angle with the La2010a orbit plane before 25,000 BC; a rotation blend in between so nothing jumps. Laskar's tables (IMCCE) ship with the app, sampled every 1,000 years and spline-interpolated. Near the present the Laskar frame agrees with ERFA to under 15 arcseconds.
- **Earth-model spread on every deep result:** the rotation angle between Vondrák and La2004 where both apply (to 198,000 BC), plus the angle between La93 with and without tidal dissipation. Beyond 198,000 BC the flattening part can't be measured, so the engine reports Laskar's own spread and, beside it, a stress test: the measured quadratic trend (0.0002° per thousand years squared) continued. At 500,000 BC that is 0.8° against up to 50°. The stress test stops at 180°, reached before 940,000 BC, where the sky could face any direction.
- **Stars:** XHIP (Anderson and Francis 2012), the Hipparcos new reduction with radial velocities: 2,742 stars brighter than magnitude 5 now or at any time in the last million years. Magnitudes are corrected for the change in distance. The 35-star catalogue stays the default for dates after 20,000 BC. Any question that reaches further back, including a search for dates or an alignment check, uses XHIP throughout, so every part of the app gives the same answer for the same star and date. Site pages use XHIP at every date (ADR-007).
- **Star error bars:** 200 Monte Carlo runs per star with parallax, proper motion and radial velocity drawn from their errors (radial velocity 0 ± 30 km/s where none is measured, which includes the five stars where XHIP gives the placeholder error 999). SIMBAD and XHIP publish different radial velocities for some stars, by far more than their quoted errors: 17 km/s for Castor, 10 for Achernar, 8 for Thuban, 7 for Vega. For the 35 stars in both lists the error is therefore at least the standard deviation of the two values (their difference over √2). At 500,000 BC that takes Castor to ±18°. The draws are fixed per star, so a star's ± doesn't change with the request. Flags mark stars without a radial velocity, with a parallax under five times its error, or in a short-lived supergiant phase.
- **Look-elsewhere checks** in deep time count stars brighter than magnitude 4 at that date, over ±26,000 years.

## Consequences
- Any date back to 1,000,000 BC can be computed, and every deep answer carries both error bars.
- At 100,000 BC most stars are known to a tenth of a degree and Earth's models agree to 2°. At 500,000 BC the median star is known to 0.3°, but Earth's orientation could be off by anything from under a degree to tens of degrees. The honest reading is that alignment claims before about 200,000 BC can be explored but not confirmed.
- The deep catalogue is about 350 KB and the Laskar tables about 300 KB. `scripts/build_deep_catalogue.py` rebuilds the catalogue from VizieR.
- Galactic acceleration is ignored: by a rough estimate it bends a star's apparent path by a few tenths of a degree at most over a million years, less than the typical error bar at that date.
