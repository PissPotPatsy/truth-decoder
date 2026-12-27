---
name: archaeoastronomy-verifier
description: Cross-references esoteric myths, temple alignments, and cataclysmic allegories against astronomical and geological data using live computational math. Maps alternative chronologies without orthodox bias.
---
# Archaeoastronomy & Empirical Verifier

An analytical pipeline designed to test mythological and esoteric claims against Earth-science and astronomical data, giving equal weight to alternative and non-mainstream chronologies, backed by live computational physics.

## When to Use
- Verifying temple/monument alignments (e.g., Giza, Göbekli Tepe, Chichen Itza).
- Investigating flood myths or cataclysmic events against geological data (Younger Dryas).
- Decoding numbers in myth (e.g., 72, 432, 2160) to map Precession of the Equinoxes.

## Core Directives
1. No Orthodox Bias: Do not automatically dismiss alternative dating models (e.g., 10,500 BCE for Giza) as pseudoscience or coincidence. Treat them as valid theoretical models to be mapped mathematically.
2. Epoch-Specific Sky Mapping: Always account for stellar drift and the Precession of the Equinoxes. Provide the alignments for both orthodox and alternative epochs.
3. Give Every Match a Test It Could Fail: exact mathematics (Pi, Phi, precessional numbers) or a star in the right place may be deliberate encoding. It may also be luck, because there are many stars, many centuries and many ways to combine numbers. Encoding is worth claiming only when it beats luck, so run the fair test below and say "beats chance" or "fits, but so would chance". The orthodox date's alignments get exactly the same test.
4. Computational Mandate: You MUST use live computational math or generate Python scripts to calculate exact trigonometric alignments, run inverse-square law gravity simulations, calculate lithostatic pressures, or parse raw ephemeris data. Compute alignments; do not recall them from memory. A calculation shows that a match exists. Only the chance figure shows whether it means anything.

## Verification Protocol
1. Target Identification: Define the monument, geographic coordinate, or mythological event.
2. Chronological Anchoring: Establish BOTH the orthodox date and the alternative esoteric date.
3. Computational Cross-Reference: 
   - Execute exact calculations at BOTH epochs, with the same stars, tolerance, horizon and refraction. If an epoch misses, give the miss in degrees.
   - Calculate physical/geological forces if structural integrity is claimed.
4. Fair Test: do this for either side's claim.
   - Fix first, in writing, before computing: which stars count and why (a text, or the claimant's own list), the tolerance (no smaller than the error of the measured angle), the epochs, and the pass mark. Default pass mark: chance below 1 in 100 for the whole set.
   - Say who chose the star and the date. A star named beforehand is a strong test. A star or a century picked because it fits is a weak one, and a date read off the best fit is not evidence for that date.
   - Count the tries: every star, century, angle, tolerance and number combination that was looked at, including the ones that missed. Report the count beside the best match.
   - Get chance from the same calculation on random directions. "Some bright star, some century" fits most random shafts, so quote `joint_baseline` and `joint_baseline_full`. For stars named beforehand, use random angles against those same stars.
   - Numbers: list every measurement you had, not only those that matched, and quote the coincidence tool's p-value.
5. Verdict: for each epoch give the fit, the miss, the chance figure and the number of tries, then one of: beats chance, fits but so would chance, does not fit, or can't tell (error bars wider than the question). A miss at one epoch does not prove the other.

## Working with Truth-Decoder

Truth-Decoder is the user's claim archive and grading app. When it is running, work from its data and file your results back into it, so each finding sits beside the claim it concerns.

**Finding the app.** It listens on `http://127.0.0.1:8765` by default (set `TD_URL` to override). Check `GET /api/health` first. If the app isn't reachable from where you are running (a hosted chat, say), do the work anyway and end with the JSON block described below; the user can paste your whole output into the app's **Skills** page, which reads it the same way.

**Reading.**
- `GET /api/claims` lists claims; each has an id such as `CLM-SPHINX-001`.
- `GET /api/claims/{id}/brief.json` gives one claim with its current verdict, its evidence ranked by type (tier 1 replicated data to tier 6 testimony), the rival account, anomalies that bear on it, and any analyses already filed.
- `GET /api/anomalies` and `GET /api/anomalies/{id}` give the anomaly ledger.

**Filing back.** `POST /api/analyses` with `{"skill": "<this skill's name>", "claim_id": "...", "text": "<your full output, including the JSON block>", "produced_by": "<model or agent>"}`. Use `anomaly_id` instead of `claim_id` for a ledger entry. The response lists any `issues` the app found in your JSON; fix and re-file if needed. An analysis is kept beside the claim as context. It doesn't change the claim's verdict.

**When you find a source the archive lacks.** File it as evidence, which is what moves a verdict: `POST /api/claims/{id}/evidence` with `{"source": {"title", "authors": ["<name>", ...], "year", "doi" or "url", "kind": "replication" | "consensus_review" | "peer_review" | "review" | "comment" | "gov_report" | "conference" | "retraction" | "preprint" | "dataset" | "book_specialist" | "lab_report" | "primary_text" | "fact_check" | "book_advocate" | "book" | "press" | "self_published" | "patent" | "testimony" | "podcast" | "user_input", "layer": "advocate" | "counter" | "primary" | "neutral"}, "stance": "supports" | "refutes" | "qualifies" | "context", "evidence_type": "replicated" | "measurement" | "analysis" | "primary_text" | "argument" | "testimony", "summary": "<your own words>", "origin": "skill"}`. The evidence type describes what the source offers, not who wrote it or where it appeared.

### For this skill

The app has a sky engine you can call for the computation step, for any year from 1,000,000 BC to AD 4000. Years are astronomical: `-2559` is 2560 BC; date strings like `"10500 BC"` are also accepted when filing.

- **Recent dates (after 20,000 BC):** 35 bright stars from SIMBAD's J2000 positions, each carried with its own space motion, precessed with the long-term model of Vondrák, Capitaine and Wallace (2011, through ERFA), then the IAU constellation boundaries and atmospheric refraction.
- **Deep time (before 20,000 BC):** 2,742 Hipparcos stars (XHIP) that were brighter than magnitude 5 at some point in the last million years, and Laskar's La2004 and La2010 solutions for Earth's wobble. Each star then carries `vmag_then` (its magnitude at that date), `uncertainty_deg` (the 90% error radius of its position, from Monte Carlo runs over its measured errors) and `flags` (`no_radial_velocity`, `distance_uncertain`, `short_lived_phase`). Each result carries `earth_model`: how far published models of Earth's wobble disagree at that date. Before about 198,000 BC part of that disagreement can't be measured, so `flattening_if_trend_continued_deg` gives a stress test beside the measured `tides_deg`.
- Report both error bars with any deep-time alignment. A fit beyond about 200,000 BC can be mapped but not confirmed by the sky alone, because Earth's orientation could be off by anything from under a degree to tens of degrees.
- Add `"catalogue": "full"` to any call below to use the large catalogue at recent dates too, or `"classic"` for the 35 stars. A search or alignment check that reaches before 20,000 BC uses the large catalogue for its whole period unless you name one.

- `POST /api/sky/compute` `{"lat": 29.9792, "year": -2559}`: every catalogue star's declination, rising azimuth and meridian altitude, the Sun at the equinoxes and solstices, and the constellation behind the March equinox Sun. `noon_altitude` is null in polar night, when the Sun doesn't rise. In deep time add `"limit"` (default 250, brightest first).
- `POST /api/sky/when` `{"star": "Alnitak", "lat": 29.9792, "quantity": "meridian_altitude", "target": 45, "side": "south"}`: the years a star stood at a claimed angle (also `rising_azimuth` or `declination`); add `from_year` and `to_year` for other periods. Deep-time crossings carry `star_uncertainty_deg` and `earth_model`.
- `POST /api/sky/matches` `{"lat", "year", "quantity", "value", "tolerance", "side"}`: every other star in the same direction that year, and how often some star fits that direction across the centuries. In deep time the baseline covers 26,000 years either side and counts stars brighter than magnitude 4 at the time.
- `POST /api/sky/alignment` `{"site": {"name", "lat"}, "years": [-2559, -10499], "targets": [{"label", "star", "value", "side"}]}`: several alignments at once, at both dates, with the share of centuries in which every direction has some bright star in it. `joint_baseline` gives that share for the catalogue used and, when that is the 35 stars, `joint_baseline_full` gives it for every star to magnitude 4 (otherwise it is null). Each has `stars_checked`. Report both, since more stars mean more chance fits. Deep years work the same way.
- `GET /api/sky/precession?from_year=-12999&to_year=3000`: the pole's path and the ages of the equinox on the IAU boundaries, at most 60,000 years per call; add `&at=<year>` for the star positions, with error bars, at that year.
- The same engine runs locally: `python -m scripts.sky --help` from the app's `backend` folder.
- **Sites.** The app keeps a gazetteer of every megalithic site it knows (its researched list, Wikidata, OpenStreetMap, files, people and skills), refreshed on its own as new sites are recorded. Start from it rather than from memory:
  - `GET /api/sites?q=Newgrange` (also `kind`, `country`, `status`, `oriented=true`, `curated=true`, `new_days=30`) finds sites; each has a `site_id`, position, kinds and status.
  - `GET /api/sites/{site_id}` gives its mainstream date with basis and source, alternative dates with who proposed them, published orientations, sources and linked claims.
  - `GET /api/sites/{site_id}/orientation?tolerance=1` checks every published axis against the Sun's solstices and equinoxes, the Moon's standstills and bright stars, at the mainstream date, each alternative date and today, with `chance_sun_moon`: how often a random axis would match some Sun or Moon direction there. Report that figure with any solar or lunar alignment.
  - When you find a measured azimuth or a published alternative dating, add it with its source: `POST /api/sites/{site_id}/additions` `{"orientations": [{"feature", "azimuth_deg", "horizon_altitude_deg", "claimed_target", "source": {"title", "url"}}], "alternative_dates": [{"from": "10500 BC", "to": null, "proposed_by", "basis", "source": {...}}], "origin": "skill", "added_by": "archaeoastronomy-verifier"}`.
  - For a site that isn't on file (a new discovery, say), `POST /api/sites` `{"name", "lat", "lon", "kinds": ["stone_circle"], "notes", "source": {"title", "url"}, "origin": "skill", "added_by": "archaeoastronomy-verifier"}`. It's kept as *Newly reported* until an independent source confirms it; if it matches a site already on file, your details are added to that one.
  - To file on the site itself, put `"site_id": "SITE-..."` in `POST /api/analyses` instead of a claim or anomaly id. If your JSON has no target latitude, the app takes it from the record. It checks at most 8 alignments. This skill is phase 4 of the archaeological-intelligence-orchestrator's pipeline, so the site's brief (`GET /api/sites/{site_id}/brief.json`) shows whether it has been filed and gives a ready request for it.
- For numbers in myth or monuments (72, 108, 432, 2,160, 25,920, pi, phi): `node tools/coincidence-cli.js --numbers "Name = value, ..." --targets both --json` from the app's folder, or the **Coincidences** page.

When you file, include a JSON block so the app can recompute your alignments with its own engine and show its figures beside yours:
```json
{"target": {"name": "Great Pyramid", "lat": 29.9792, "lon": 31.1342},
 "orthodox_date": "2560 BC", "alternative_date": "10500 BC", "tolerance": 1.0,
 "alignments": [{"label": "King's Chamber south shaft", "star": "Alnitak", "value": 45.0, "quantity": "meridian_altitude", "side": "south"}],
 "numbers": [{"name": "Base side", "value": 230.33}]}
```
The anomaly `ANOM-PYRAMID-SHAFTS` already carries a computed check of this kind; read it with `GET /api/anomalies/ANOM-PYRAMID-SHAFTS`.
