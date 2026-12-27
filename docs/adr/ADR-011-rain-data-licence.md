# ADR-011: The CHELSA rain data is treated as CC BY-SA

**Status:** Accepted, release 3.5
**Date:** 2026-12-26

## Context
The wear sums need a rain history for each place. Most of the 21 in `backend/seed/physical/erosion.json` (`climates`) hold medians read from CHELSA-TraCE21k (Karger and others 2023, Climate of the Past 19, 439-456; data doi 10.16904/envidat.211). Its catalogue disagrees with itself: the table says CC BY-SA, the text says CC BY 2.0. The first asks that changed versions are shared under the same licence; the second does not.

## Decision
- The rain histories are treated as CC BY-SA, the stricter reading. Following it also meets the terms of the other.
- `THIRD_PARTY_NOTICES.md` credits the data, says what was changed, and says that these values are not under the project's MIT licence.
- The same note travels with the data (`about.climate_source.licence`) and with the view-only copy, which carries the notices file.

## Consequences
- The rest of the project keeps its licence. The rain values are data beside the code, not part of it.
- Anyone who reuses the rain histories credits CHELSA-TraCE21k and shares changed versions under CC BY-SA.
- If the data's publishers settle the question, change the note in `backend/scripts/build_physical.py`, rebuild, and update this record.
