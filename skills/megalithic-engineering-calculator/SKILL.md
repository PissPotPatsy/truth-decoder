---
name: megalithic-engineering-calculator
description: Calculate engineering logistics, mechanical work, friction, tonnage, tool wear, and precision tolerances for ancient megalithic sites (Giza, Baalbek, Puma Punku, Ollantaytambo, Easter Island) using empirical physics measurements while evaluating orthodox and alternative/lost-technology hypotheses. Use when analyzing ancient building techniques, quarry transport logistics, lifting capabilities, core drill striations, saw kerfs, or precision stone cutting.
---
# Megalithic Engineering Calculator

Calculate physical feasibility, labor counts, transport friction, cutting tolerances, and metallurgical tool expenditure for megalithic structures using rigorous empirical measurements, evaluating mainstream archaeological models and alternative hypotheses with equal analytical rigor.

## When to Use

* Analyzing stone blocks over 5 metric tons in ancient structures.
* Evaluating quarry transport logistics, friction coefficients, and mechanical leverage.
* Inspecting tool marks, core drilling striations, saw kerfs, or flat-face tolerances.
* Calculating consumable metal loss (copper/bronze wear ratios) and pyrotechnical fuel demands.
* Testing alternative claims (lost mechanical technology, geopolymer casting, acoustic levitation, thermal softening) against known physics and material science.

## Steps

1. Extract Empirical Site Metrics
   * Record mass, volume, and material density:
     * Granite: 2.6 - 2.8 g/cm3
     * Limestone: 2.3 - 2.6 g/cm3
     * Andesite: 2.5 - 2.8 g/cm3
     * Basalt: 2.9 - 3.1 g/cm3
   * Record distance from source quarry, elevation change (grade delta), and terrain profile.
   * Document published tolerances (joint gaps in mm, optical flatness deviation, squareness).
   * Note tool marks (feed rate per revolution on drill holes, kerf width, parallel striations).

2. Calculate Mechanical Work and Orthodox Manpower
   * Calculate static and dynamic friction forces:
     * Wood on dry sand or soil: mu = 0.35 - 0.50
     * Wood on wetted mud or silt: mu = 0.15 - 0.25
     * Wood on wooden rollers or tracks: mu = 0.05 - 0.10
     * Sliding force: F_pull = m * g * (sin(theta) + mu * cos(theta))
   * Assume standard sustained human pulling power: 150 to 200 N per laborer over continuous shifts (derate at high altitude).
   * Calculate haul crew size and footprint: verify if path width and staging area physically permit that number of haulers.

3. Quantify Material Hardness, Tool Feasibility, and Metal Loss
   * Compare stone hardness on the Mohs scale against proposed traditional tools:
     * Limestone: Mohs 3 to 4.
     * Granite / Andesite / Basalt / Quartzite: Mohs 6 to 7 (requires quartz/corundum sand abrasives or dolerite pounding).
   * Calculate volumetric metal wear ratio:
     * Loose quartz slurry cutting yields volumetric loss of roughly 1 cm3 copper per 3.7 to 4.7 cm3 granite removed.
     * Calculate net copper loss (kg) and associated charcoal smelting fuel requirements (15 to 20 kg charcoal per kg refined copper).
   * Analyze core drill and saw kerf striations:
     * Discontinuous rings and micro-ledges indicate loose rolling abrasive grains under rotary/reciprocating motion.
     * Continuous uniform spiral pitch exceeding 1 mm/rev indicates rigid axial power feed.

4. Evaluate Alternative and Unorthodox Hypotheses
   * Geopolymer / Reconstituted Stone Hypothesis:
     * Test against petrographic thin-sections, presence of organic/synthetic binders, natural vein alignment across blocks, and crystal matrix continuity.
   * High-Tension / Mechanical Sawing and Lathes:
     * Evaluate circular or gang saw kerf runout, blade deflection lines, concentric turning marks, and center-pivot points.
   * Thermal Softening / Vitrification:
     * Test against vitrification temperatures (>1100 deg C), chemical composition shifts, magnetic remanence changes, and micro-cracking evidence.
   * Acoustic Levitation / Resonant Waveguides:
     * Examine resonant frequencies of chambers and megalithic boxes; evaluate sound pressure levels required for particle manipulation versus macro-mass movement.

5. Synthesize Objective Verdict
   * Do not dismiss hypotheses merely because mainstream archaeology labels them fringe.
   * Do not accept alternative claims without verification against physical laws (thermodynamics, structural mechanics, soil load capacities).
   * Emit findings with quantitative bounding limits and an optional structured JSON block detailing metrics, contradictions, and feasibility scores.

## Gotchas

* Soil bearing capacity: wet soil can fail under high contact pressure (>150 kPa), causing heavy sleds to dig into the ground regardless of roller count.
* Distinguish between quarry extraction marks and modern blasting or restoration marks (such as 19th-century drill holes).
* Avoid treating copper and bronze as capable of cutting granite directly without abrasive quartz slurry.
* Always check if alleged "extreme tolerances" were measured with precision granite inspection squares, laser profilometry, or simple hand gauges.

## Working with Truth-Decoder

Truth-Decoder is the user's claim archive and grading app. It also keeps an atlas of more than 20,000 megalithic sites and about 1,700 objects, tools, devices and texts. When it is running, work from its data and file your results back into it, so each finding sits beside the site, object or claim it concerns.

**Finding the app.** It listens on `http://127.0.0.1:8765` by default (set `TD_URL` to override). Check `GET /api/health` first. If the app isn't reachable from where you are running (a hosted chat, say), do the work anyway and end with the JSON block described below; the user can paste your whole output into the site's or object's page in the app's **Atlas**, or into the **Skills** page, which read it the same way.

**Reading.**
- `GET /api/sites?q=<words>&category=site|object` searches the atlas. Each record has an id such as `SITE-Q37200` (the Great Pyramid of Giza) or `OBJ-Q182324` (the Antikythera mechanism).
- `GET /api/sites/{id}` gives one record: its mainstream date and alternative dates with their basis, the mainstream and alternative readings, where it was found and where it is held, its material, published orientations and sources, its `pipeline` (the seven research phases, each with a status and a ready request) and the `analyses` filed on it.
- `GET /api/sites/{id}/brief.json` gives everything a skill needs in one document: the record, the pipeline, analyses already filed, related claims, anomalies and sources in the archive, sky endpoints when the record has a position, research endpoints, a reading guide and how to file back.
- `GET /api/search?q=<words>` searches claims, anomalies, sites, objects, sources, evidence, analyses, the lexicon and saved subjects at once.
- `GET /api/subject/outside?q=<subject>&qid=<Wikidata id>` gathers Wikipedia, Wikidata facts, OpenAlex papers, Open Library books, old texts from the Internet Archive and independent deposits on Zenodo.

**Filing back.** `POST /api/analyses` with `{"skill": "megalithic-engineering-calculator", "site_id": "SITE-..." or "OBJ-...", "text": "<your full output, including the JSON block>", "produced_by": "<model or agent>"}`. Use `claim_id` or `anomaly_id` instead of `site_id` for a claim or a ledger entry. The response carries `engine_checks`, the app's own figures worked from your JSON, and any `issues` it found in it; fix and re-file if needed. An analysis is kept beside the record as context. It never changes a claim's verdict; only evidence does.

**When you find a source the archive lacks.** File it as evidence, which is what moves a verdict: `POST /api/claims/{id}/evidence` with `{"source": {"title", "authors": ["<name>", ...], "year", "doi" or "url", "kind", "layer": "advocate" | "counter" | "primary" | "neutral"}, "stance": "supports" | "refutes" | "qualifies" | "context", "evidence_type": "replicated" | "measurement" | "analysis" | "primary_text" | "argument" | "testimony", "summary": "<your own words>", "origin": "skill"}`. The evidence type describes what the source offers, not who wrote it or where it appeared.

**Adding to the record.** When a published dating, reading or detail is missing from the record, add it with its source: `POST /api/sites/{id}/additions` with any of `alternative_dates` or `mainstream_date` (`{"from": "10500 BC", "to": null, "proposed_by", "basis", "source": {"title", "url"}}`), `alternative_readings` or `mainstream_reading` (`{"summary", "proposed_by", "source": {"title", "url"}}`), `orientations`, `found_at`, `material`, `held_at`, `notes` and `status`, plus `"origin": "skill"`, `"added_by": "megalithic-engineering-calculator"` and `source`. For a site or object that isn't on file, `POST /api/sites` with `{"name", "category": "site" | "object", "lat", "lon", "kinds", "country", "material", "held_at", "alternative_readings", "wikidata": "Q...", "source", "origin": "skill", "added_by"}`; an object needs no position. If it matches a record already on file, your details are added to that one. Otherwise it's kept as newly reported until an independent source confirms it.

### For this skill

- Start from `GET /api/sites/{id}/brief.json`. This skill is phase 2 of the record's `pipeline`. If a geological-weathering-evaluator analysis is already filed on the record, take the stone and its density from it.
- End with a JSON block with a `blocks` list. The app recomputes each block with this skill's own constants and shows its figures beside yours. For each block give:
  - `label`, and `mass_t` (or `mass_kg`), or `volume_m3` with `material` (granite, limestone, andesite or basalt) or `density_g_cm3`. A volume with a material uses the middle of that stone's density range. With both mass and volume, the mass is checked against volume × density.
  - `incline_deg` (level ground if left out), and `mu` as `[low, high]` or a `surface` ("dry sand", "wet mud", "wooden rollers"). A `mu` given with a `surface` is checked against that surface's range.
  - `contact_area_m2` for ground pressure, and `altitude_m`. Give `pull_per_person_n` only if you depart from 150 to 200 N, for instance when you derate at altitude; the app doesn't derate on its own.
  - Your own figures to compare: `claimed_crew`, `claimed_force_kn`, `claimed_pressure_kpa`, and for tool wear `granite_removed_cm3` with `claimed_copper_loss_kg` and `claimed_charcoal_kg`. Wear for the whole site can go in a top-level `tool_wear` object with the same keys.
- The app works out F = m g (sin θ + μ cos θ) at both ends of μ, the crew at 150 to 200 N per hauler (rounded up), contact pressure against the 150 kPa wet-soil threshold, and copper loss at 1 cm³ per 3.7 to 4.7 cm³ of granite, with 15 to 20 kg of charcoal per kg of copper. Any figure of yours more than 25% outside its range is listed in `issues`.
- Plain numbers are read in the unit the key names. A unit written beside the number ("800 kg", "294 kN", "60,000 cm2") is converted; one the app doesn't know is listed in `issues` and the figure isn't used.
- Drill-core striation pitch and flat-face tolerances are phase 3. File them with the anomalous-archaeometry-analyzer, whose check reads `striation_pitch_mm_per_rev`.

For example:
```json
{"blocks": [{"label": "Block A", "material": "granite", "volume_m3": 25, "incline_deg": 3, "surface": "wet mud",
             "contact_area_m2": 6, "claimed_crew": 800, "claimed_force_kn": 160}],
 "tool_wear": {"granite_removed_cm3": 400000, "claimed_copper_loss_kg": 850}}
```
