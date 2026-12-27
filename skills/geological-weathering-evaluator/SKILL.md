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
     * C_eff = eta * C_eq. The working range of 0.03 to 0.05 kg/m3 is this skill's assumption. Its top end is about what clean rain can carry (18.8 microns of limestone per metre of rain, Lipfert 1989).
     * This counts dissolution only. Salt, flaking, sand and grain-by-grain loss need little water, so Q_total is the water needed IF rain did all of it, not the rain that fell.
   * Calculate minimum hydrological runoff volume required: Q_total = M / C_eff.
   * Run the recipe on stone of KNOWN age before trusting it on a disputed one. With direct rain at today's rate and the default density and purity, it gave these ages on three limestone buildings of known date: 0.3 to 0.5 times the true one (Amman temple), 1.8 to 2.9 times (Western Wall, eroded blocks) and 5 to 8.5 times (soft limestone churches, Massif Central). So one depth and one formula can't choose between chronologies thousands of years apart.
   * Prefer a relative test: the same bed, same facing and same burial history on a nearby cut of known date. The rate then mostly cancels.
   * Say whether the depth was measured, by whom and against what original surface. As of December 2026 no published depth in mm was found for the Sphinx body or enclosure walls. Label an assumed depth "assumed" and show a low and a high case.
   * Test catastrophic flash flood vs prolonged pluvial regimes against catchment area and event precipitation yields to resolve equifinality.

3. Model Subsurface Degradation and Diffusion Kinetics
   * Analyze seismic refraction P-wave velocity (Vp) profiles:
     * Vp drops in weathered/fractured rock compared to pristine baseline rock.
   * Apply parabolic weathering diffusion kinetics: z(t) = 2 * sqrt(D_eff * t).
   * Compare depth ratios between different faces/floors: (z_1 / z_2)^2 = (D_1 * t_1) / (D_2 * t_2).
   * Call the surface of known age 1 and the disputed one 2. Give the age both ways, since which law applies is not known: straight-line, t_2 = t_1 * (z_2 / z_1), and slowing, t_2 = t_1 * (z_2 / z_1)^2, each with equal D.
   * State the break-even: the two floors are the same age if D_2 / D_1 = (z_2 / z_1)^2 (or z_2 / z_1 under the straight-line law). A depth gap points to two diggings only if the beds can't differ by that much. Find D measured on those beds, or say nobody has measured it.
   * Name the anchor. If t_1 is itself inferred (such as the Sphinx's west floor dating to Khafre), every result inherits that.

4. Evaluate Competing Chronological Models
   * Before computing, write down what each model predicts and what result would count against it. Use the same rate range, rain history, burial periods and error bars for every start date; only the start date changes.
   * Orthodox Model: Evaluate whether haloclasty, localized runoff, and Dynastic conditions could produce observed degradation.
   * Deep Antiquity Model: Evaluate whether observed weathering demands continuous pluvial precipitation (such as the African Humid Period or Pleistocene).
   * Geologic Naturalism: At underwater or disputed sites, test whether natural jointing patterns (orthogonal cleavage planes) fully explain features without human modification.

5. Synthesize Objective Verdict
   * Report the full range of dates that fit. If both chronologies fall inside it, say the weathering can't tell them apart, and name the measurement that could.
   * Document clear points of friction where orthodox dates struggle to match physical weathering rates.
   * Document alternative-model weak points, such as missing intermediate habitation layers or domestic cultural debris.
   * Emit structured JSON summarizing site metrics, dissolution mass balance, diffusion chronology, and feasibility scores.

## Gotchas

* Do not mistake quarry extraction scarps for ancient natural water-erosion valleys without petrographic inspection.
* Distinguish modern tourist-era chemical weathering and industrial acid rain damage from antiquity-era erosion.
* Remember that rapid downcutting can occur locally from directed roof runoff or drainage culverts.
* Watch for variations in clay content between sedimentary beds that mimic different weathering ages.

## Working with Truth-Decoder

Truth-Decoder is the user's claim archive and grading app. It also keeps an atlas of more than 20,000 megalithic sites and about 1,600 objects, tools, devices and texts. When it is running, work from its data and file your results back into it, so each finding sits beside the site, object or claim it concerns.

**Finding the app.** It listens on `http://127.0.0.1:8765` by default (set `TD_URL` to override). Check `GET /api/health` first. If the app isn't reachable from where you are running (a hosted chat, say), do the work anyway and end with the JSON block described below; the user can paste your whole output into the site's or object's page in the app's **Atlas**, or into the **Skills** page, which read it the same way.

**Reading.**
- `GET /api/sites?q=<words>&category=site|object` searches the atlas. Each record has an id such as `SITE-Q37200` (the Great Pyramid of Giza) or `OBJ-Q182324` (the Antikythera mechanism).
- `GET /api/sites/{id}` gives one record: its mainstream date and alternative dates with their basis, the mainstream and alternative readings, where it was found and where it is held, its material, published orientations and sources, its `pipeline` (the seven research phases, each with a status and a ready request) and the `analyses` filed on it.
- `GET /api/sites/{id}/brief.json` gives everything a skill needs in one document: the record, the pipeline, analyses already filed, related claims, anomalies and sources in the archive, sky endpoints when the record has a position, research endpoints, a reading guide and how to file back.
- `GET /api/search?q=<words>` searches claims, anomalies, sites, objects, sources, evidence, analyses, the lexicon and saved subjects at once.
- `GET /api/subject/outside?q=<subject>&qid=<Wikidata id>` gathers Wikipedia, Wikidata facts, OpenAlex papers, Open Library books, old texts from the Internet Archive and independent deposits on Zenodo.

**Filing back.** `POST /api/analyses` with `{"skill": "geological-weathering-evaluator", "site_id": "SITE-..." or "OBJ-...", "text": "<your full output, including the JSON block>", "produced_by": "<model or agent>"}`. Use `claim_id` or `anomaly_id` instead of `site_id` for a claim or a ledger entry. The response carries `engine_checks`, the app's own figures worked from your JSON, and any `issues` it found in it; fix and re-file if needed. An analysis is kept beside the record as context. It never changes a claim's verdict; only evidence does.

**When you find a source the archive lacks.** File it as evidence, which is what moves a verdict: `POST /api/claims/{id}/evidence` with `{"source": {"title", "authors": ["<name>", ...], "year", "doi" or "url", "kind": "replication" | "consensus_review" | "peer_review" | "review" | "comment" | "gov_report" | "conference" | "retraction" | "preprint" | "dataset" | "book_specialist" | "lab_report" | "primary_text" | "fact_check" | "book_advocate" | "book" | "press" | "self_published" | "patent" | "testimony" | "podcast" | "user_input", "layer": "advocate" | "counter" | "primary" | "neutral"}, "stance": "supports" | "refutes" | "qualifies" | "context", "evidence_type": "replicated" | "measurement" | "analysis" | "primary_text" | "argument" | "testimony", "summary": "<your own words>", "origin": "skill"}`. The evidence type describes what the source offers, not who wrote it or where it appeared.

**Adding to the record.** When a published dating, reading or detail is missing from the record, add it with its source: `POST /api/sites/{id}/additions` with any of `alternative_dates` or `mainstream_date` (`{"from": "10500 BC", "to": null, "proposed_by", "basis", "source": {"title", "url"}}`), `alternative_readings` or `mainstream_reading` (`{"summary", "proposed_by", "source": {"title", "url"}}`), `orientations`, `found_at`, `material`, `held_at`, `notes` and `status`, plus `"origin": "skill"`, `"added_by": "geological-weathering-evaluator"` and `source`. For a site or object that isn't on file, `POST /api/sites` with `{"name", "category": "site" | "object", "lat", "lon", "kinds", "country", "material", "held_at", "alternative_readings", "wikidata": "Q...", "source", "origin": "skill", "added_by"}`; an object needs no position. If it matches a record already on file, your details are added to that one. Otherwise it's kept as newly reported until an independent source confirms it.

### For this skill

- Start from `GET /api/sites/{id}/brief.json`. This skill is phase 1 of the record's `pipeline`, the baseline the other phases build on. The record's mainstream date and each alternative date, with its basis, are the chronologies to test.
- End with a JSON block with any of the three sections below. The app redoes the arithmetic with this skill's own formulas and shows its figures beside yours.
  - `dissolution`: `area_m2`, `depth_m`, `coverage_factor` (0 to 1; default 1), `density_kg_m3` (default 2,500), `purity_fraction` (default 0.9), `c_eff_kg_m3` (default 0.03 to 0.05, or give `eta` and `c_eq_kg_m3`), optionally `catchment_area_m2`, and your own `dissolved_mass_kg` and `q_total_m3`. The app computes V_void = area × depth × coverage, M = V_void × density × purity and Q_total = M / C_eff, and with a catchment the runoff depth in mm.
  - `diffusion`: `z1_m` and `z2_m` (weathering depths on two surfaces), `d1` and `d2` (or one `d_eff` for both; equal if left out), `t1_years` (the known age of surface 1) and your `t2_years`. The app computes t2 = t1 × (z2 / z1)² × D1 / D2. Without `t1_years` it works back from `t2_years`.
  - `vp_profiles`: a list of `{"label", "vp_m_s"}`. The app gives each profile's velocity as a ratio of the fastest one.
- **Wear and age.** `POST /api/erosion` works out how much weather takes from a stone since each starting date and, for a given loss, which dates suit it. A 404 means an older version of the app, without it: use the steps above and say so. `GET /api/erosion` lists the regions with their rain histories, the field records, a ready Sphinx example (in `presets`) and the model's own test record.
  - *What to send.* Every chronology goes in `starts`, for example `{"rate_class": "soft_limestone", "region": "giza", "process": "any", "exposure": [{"from": -2150, "to": -1400, "low": 0, "high": 0.4}], "starts": [{"year": -7000, "label": "Schoch", "side": "alternative"}, {"year": -2500, "label": "Khafre", "side": "mainstream"}], "trial_mm": [100, 300, 1000], "end_year": 2026}`. Years BC are negative. `stone` (an id from `/api/materials`) or `rate` (`[low, high]` in mm per 1,000 years) can replace `rate_class`, and `rain` (`[{"from", "to", "low", "typical", "high"}]`, mm a year) can replace `region`. `process` is `"any"` or `"rain"`; `runoff` is how many times the rain that falls runs over the face; `buried_share` is how fast a covered face wears beside an open one, 0 to 1.
  - *The loss.* Put a loss somebody measured in `measured_mm` (`[low, high]`). Put a loss nobody has measured in `trial_mm` (up to six figures) and call it a trial loss everywhere: which date fits best can change with the figure picked.
  - *What comes back.* Each of `starts` has `loss_mm`, a 90% range: quote the range, not the middle. With a loss given, `fit` compares a date with the best date of all, and `inside` says whether it is in the range (`range_rule` gives the rule in words). Neither is a probability that a date is right. `age` is the span of dates that suit the loss, and each entry in `trials` has its own `starts`, `favours` and `age`. Quote `validation.text`, `notes` and `cannot_settle` with any answer.
  - A loss that was already there by a known date is a much stronger test than the loss today: set `end_year` to that date (for the Sphinx, about 1400 BC).
- **What has been measured.** `GET /api/measurements` lists places; `GET /api/measurements/{id}` (`great-sphinx-of-giza`, for one) gives results part by part, what differs between parts, explanations from every side with what each predicts, and the parts nobody has tested. `GET /api/sites/{id}/physical` gives a site's stones, their wear and the scans that can be opened. Airborne laser scans are good to 5 to 15 cm, so never read stone wear from them.
- Any figure of yours more than 25% off the app's is listed in `issues`, and the app lists each default it assumed. Give your own values rather than leaving them to the defaults.
- Paleoclimate papers (the African Humid Period, the Younger Dryas boundary) can be found through `GET /api/subject/outside?q=<subject>`, which includes OpenAlex. A published dating the record lacks goes in `alternative_dates` or `mainstream_date`, with its basis.

For example (made-up numbers that only show the shape; never carry them into a real report):
```json
{"dissolution": {"area_m2": 1200, "depth_m": 0.6, "coverage_factor": 0.4, "purity_fraction": 0.9, "c_eff_kg_m3": [0.03, 0.05], "q_total_m3": 15000000},
 "diffusion": {"z1_m": 1.5, "z2_m": 2.5, "t1_years": 4500, "t2_years": 12500},
 "vp_profiles": [{"label": "Floor, front", "vp_m_s": 1800}, {"label": "Floor, rear", "vp_m_s": 2600}]}
```
