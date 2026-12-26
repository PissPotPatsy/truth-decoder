---
name: geological-weathering-evaluator
description: Evaluate anomalous weathering, stratigraphy, erosion profiles, and sedimentology at contested archaeological and megalithic sites (Sphinx enclosure, Yonaguni, Gunung Padang, Richat Structure). Cross-references paleoclimate data, precipitation curves, and subsurface geophysics against orthodox timelines and deep-antiquity hypotheses. Use when analyzing water erosion on stone, subsurface seismic refraction, or contested geological ages.
---
# Geological Weathering Evaluator

Assess erosion patterns, paleoclimatology, and stratigraphy to test chronological claims at disputed ancient sites without dogmatic adherence to established archaeological horizons.

## When to Use

* Analyzing disputed site chronologies based on weathering morphology (precipitation runoff vs wind-blown sand erosion vs haloclasty).
* Evaluating subsurface geophysical data (seismic refraction P-wave velocity, ground-penetrating radar).
* Assessing submerged structures or marine terraces (Yonaguni, Dwarka, Sundaland).
* Testing catastrophic or rapid-burial deposition hypotheses (Younger Dryas Boundary layer, mega-flood sedimentary deposits).
* Resolving geomorphological equifinality using chemical mass balance and dissolution kinetics.

## Steps

1. Characterize Geomorphology and Petrography
   * Identify host rock lithology: member quality, porosity, bedding planes, and jointing systems.
   * Categorize weathering morphology:
     * Precipitation / Water Runoff: undulating vertical fissures, rounded profiles, deep coved valleys.
     * Eolian / Wind & Sand: sharp horizontal fluting, wind-abrasion shelves, ventifact development.
     * Haloclasty / Salt Exfoliation: flaking surface crusts driven by capillary groundwater and evaporite crystallization.

2. Run Chemical Dissolution Kinetics (Bögli-Franke Model)
   * Quantify void space volume removed: V_void = Area * depth * coverage_factor.
   * Calculate dissolved rock mass: M = V_void * density * purity_fraction.
   * Determine equilibrium saturation C_eq from ambient pCO2 and runoff kinetic efficiency eta:
     * C_eff = eta * C_eq (typically 0.03 to 0.05 kg/m3 for rapid runoff).
   * Calculate minimum hydrological runoff volume required: Q_total = M / C_eff.
   * Test catastrophic flash flood vs prolonged pluvial regimes against catchment area and event precipitation yields to resolve equifinality.

3. Model Subsurface Degradation and Diffusion Kinetics
   * Analyze seismic refraction P-wave velocity (Vp) profiles:
     * Vp drops in weathered/fractured rock compared to pristine baseline rock.
   * Apply parabolic weathering diffusion kinetics: z(t) = 2 * sqrt(D_eff * t).
   * Compare depth ratios between different faces/floors: (z_1 / z_2)^2 = (D_1 * t_1) / (D_2 * t_2).
   * Determine whether measured depth discrepancies falsify single-phase excavation hypotheses.

4. Evaluate Competing Chronological Models
   * Orthodox Model: Evaluate whether haloclasty, localized runoff, and Dynastic conditions could produce observed degradation.
   * Deep Antiquity Model: Evaluate whether observed weathering demands continuous pluvial precipitation (such as the African Humid Period or Pleistocene).
   * Geologic Naturalism: At underwater or disputed sites, test whether natural jointing patterns (orthogonal cleavage planes) fully explain features without human modification.

5. Synthesize Objective Verdict
   * Document clear points of friction where orthodox dates struggle to match physical weathering rates.
   * Document alternative-model weak points, such as missing intermediate habitation layers or domestic cultural debris.
   * Emit structured JSON summarizing site metrics, dissolution mass balance, diffusion chronology, and feasibility scores.

## Gotchas

* Do not mistake quarry extraction scarps for ancient natural water-erosion valleys without petrographic inspection.
* Distinguish modern tourist-era chemical weathering and industrial acid rain damage from antiquity-era erosion.
* Remember that rapid downcutting can occur locally from directed roof runoff or drainage culverts.
* Watch for variations in clay content between sedimentary beds that mimic different weathering ages.

## Working with Truth-Decoder

Truth-Decoder is the user's claim archive and grading app. It also keeps an atlas of more than 20,000 megalithic sites and about 1,700 objects, tools, devices and texts. When it is running, work from its data and file your results back into it, so each finding sits beside the site, object or claim it concerns.

**Finding the app.** It listens on `http://127.0.0.1:8765` by default (set `TD_URL` to override). Check `GET /api/health` first. If the app isn't reachable from where you are running (a hosted chat, say), do the work anyway and end with the JSON block described below; the user can paste your whole output into the site's or object's page in the app's **Atlas**, or into the **Skills** page, which read it the same way.

**Reading.**
- `GET /api/sites?q=<words>&category=site|object` searches the atlas. Each record has an id such as `SITE-Q37200` (the Great Pyramid of Giza) or `OBJ-Q182324` (the Antikythera mechanism).
- `GET /api/sites/{id}` gives one record: its mainstream date and alternative dates with their basis, the mainstream and alternative readings, where it was found and where it is held, its material, published orientations and sources, its `pipeline` (the seven research phases, each with a status and a ready request) and the `analyses` filed on it.
- `GET /api/sites/{id}/brief.json` gives everything a skill needs in one document: the record, the pipeline, analyses already filed, related claims, anomalies and sources in the archive, sky endpoints when the record has a position, research endpoints, a reading guide and how to file back.
- `GET /api/search?q=<words>` searches claims, anomalies, sites, objects, sources, evidence, analyses, the lexicon and saved subjects at once.
- `GET /api/subject/outside?q=<subject>&qid=<Wikidata id>` gathers Wikipedia, Wikidata facts, OpenAlex papers, Open Library books, old texts from the Internet Archive and independent deposits on Zenodo.

**Filing back.** `POST /api/analyses` with `{"skill": "geological-weathering-evaluator", "site_id": "SITE-..." or "OBJ-...", "text": "<your full output, including the JSON block>", "produced_by": "<model or agent>"}`. Use `claim_id` or `anomaly_id` instead of `site_id` for a claim or a ledger entry. The response carries `engine_checks`, the app's own figures worked from your JSON, and any `issues` it found in it; fix and re-file if needed. An analysis is kept beside the record as context. It never changes a claim's verdict; only evidence does.

**When you find a source the archive lacks.** File it as evidence, which is what moves a verdict: `POST /api/claims/{id}/evidence` with `{"source": {"title", "authors": ["<name>", ...], "year", "doi" or "url", "kind", "layer": "advocate" | "counter" | "primary" | "neutral"}, "stance": "supports" | "refutes" | "qualifies" | "context", "evidence_type": "replicated" | "measurement" | "analysis" | "primary_text" | "argument" | "testimony", "summary": "<your own words>", "origin": "skill"}`. The evidence type describes what the source offers, not who wrote it or where it appeared.

**Adding to the record.** When a published dating, reading or detail is missing from the record, add it with its source: `POST /api/sites/{id}/additions` with any of `alternative_dates` or `mainstream_date` (`{"from": "10500 BC", "to": null, "proposed_by", "basis", "source": {"title", "url"}}`), `alternative_readings` or `mainstream_reading` (`{"summary", "proposed_by", "source": {"title", "url"}}`), `orientations`, `found_at`, `material`, `held_at`, `notes` and `status`, plus `"origin": "skill"`, `"added_by": "geological-weathering-evaluator"` and `source`. For a site or object that isn't on file, `POST /api/sites` with `{"name", "category": "site" | "object", "lat", "lon", "kinds", "country", "material", "held_at", "alternative_readings", "wikidata": "Q...", "source", "origin": "skill", "added_by"}`; an object needs no position. If it matches a record already on file, your details are added to that one. Otherwise it's kept as newly reported until an independent source confirms it.

### For this skill

- Start from `GET /api/sites/{id}/brief.json`. This skill is phase 1 of the record's `pipeline`, the baseline the other phases build on. The record's mainstream date and each alternative date, with its basis, are the chronologies to test.
- End with a JSON block with any of the three sections below. The app redoes the arithmetic with this skill's own formulas and shows its figures beside yours.
  - `dissolution`: `area_m2`, `depth_m`, `coverage_factor` (0 to 1; default 1), `density_kg_m3` (default 2,500), `purity_fraction` (default 0.9), `c_eff_kg_m3` (default 0.03 to 0.05, or give `eta` and `c_eq_kg_m3`), optionally `catchment_area_m2`, and your own `dissolved_mass_kg` and `q_total_m3`. The app computes V_void = area × depth × coverage, M = V_void × density × purity and Q_total = M / C_eff, and with a catchment the runoff depth in mm.
  - `diffusion`: `z1_m` and `z2_m` (weathering depths on two surfaces), `d1` and `d2` (or one `d_eff` for both; equal if left out), `t1_years` (the known age of surface 1) and your `t2_years`. The app computes t2 = t1 × (z2 / z1)² × D1 / D2. Without `t1_years` it works back from `t2_years`.
  - `vp_profiles`: a list of `{"label", "vp_m_s"}`. The app gives each profile's velocity as a ratio of the fastest one.
- Any figure of yours more than 25% off the app's is listed in `issues`, and the app lists each default it assumed. Give your own values rather than leaving them to the defaults.
- Paleoclimate papers (the African Humid Period, the Younger Dryas boundary) can be found through `GET /api/subject/outside?q=<subject>`, which includes OpenAlex. A published dating the record lacks goes in `alternative_dates` or `mainstream_date`, with its basis.

For example:
```json
{"dissolution": {"area_m2": 1200, "depth_m": 0.6, "coverage_factor": 0.4, "purity_fraction": 0.9, "c_eff_kg_m3": [0.03, 0.05], "q_total_m3": 15000000},
 "diffusion": {"z1_m": 1.5, "z2_m": 2.5, "t1_years": 4500, "t2_years": 12500},
 "vp_profiles": [{"label": "Floor, front", "vp_m_s": 1800}, {"label": "Floor, rear", "vp_m_s": 2600}]}
```
