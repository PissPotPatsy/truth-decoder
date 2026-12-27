---
name: anomalous-archaeometry-analyzer
description: Analyze materials science, metallurgy, isotopic compositions, and precision metrology of anomalous artifacts (OOPArts, high-precision diorite/granite vases, unusual alloys, Antikythera-like mechanisms) using hard laboratory data while remaining open to unconventional manufacturing paradigms. Use when evaluating ancient precision engineering, tool marks, alloy compositions, or contested artifact provenance.
---
# Anomalous Archaeometry Analyzer

Evaluate physical, chemical, and metrological data of anomalous artifacts to determine technological requirements and provenance without prematurely dismissing unexplainable metrics as hoaxes.

## When to Use

* Inspecting out-of-place artifacts (OOPArts) and anomalous ancient items.
* Evaluating rotational symmetry, wall thickness uniformity, and tool runout on hard stone vessels (e.g. Early Dynastic Egyptian diorite, schist, and basalt vases).
* Analyzing unexpected metallurgical compositions (aluminum, platinum, complex bronzes, high-purity iron).
* Cross-referencing isotopic ratios (lead, copper, strontium) to evaluate non-standard trade networks or chronological placement.

## Steps

1. Gather Empirical Laboratory Measurements
   * Metrology: Coordinate Measuring Machine (CMM) data, optical profilometry, structured light 3D scans. Record runout, concentricity, and wall thickness variance.
   * Composition: X-ray Fluorescence (XRF), Scanning Electron Microscopy with Energy Dispersive Spectroscopy (SEM-EDS), or ICP-MS trace element data.
   * Hardness: Vickers microhardness (HV) or Mohs scale rating of both the material and cutting medium.
   * Radiometric / Dating Data: Carbon-14 calibration curves, Thermoluminescence (TL), or Optically Stimulated Luminescence (OSL).

2. Evaluate Geometric and Rotational Tolerances
   * If inspecting turned vessels:
     * Measure runout between interior cavity and exterior profile.
     * Runout <0.05 mm (50 microns) on Mohs 6-7 stone marks a piece for closer study. It is this skill's screening mark, not a published limit of handwork, and it says nothing about when the piece was made: ancient guided rotation, modern lathe work and patient hand-finishing against a gauge can all be candidates.
     * Report every feature measured, not the best one. One well-known private granite vase is round to about 0.02 mm at the mouth but within 0.31 mm over the whole body, so the feature chosen decides which side of the mark it falls.
     * Check for center turning dimples, eccentric chatter marks, or concentric grooves.
   * Compare against three control groups measured the same way: modern lathe-made pieces, modern handmade pieces, and excavated pieces with a recorded find spot. A precision figure with no controls beside it can't choose between hypotheses.
   * Fix the measure, the features and the pass mark before looking at the disputed piece, and count how many pieces and features were tried.

3. Analyze Material and Smelting Constraints
   * Check melting point and reduction atmosphere requirements:
     * Copper: 1,085 deg C
     * Bronze: 950 - 1,050 deg C
     * Iron bloomery: 1,100 - 1,250 deg C
     * Cast Iron: 1,150 - 1,200 deg C (requires blast furnace conditions)
     * Aluminum / Titanium: Requires electrolysis or specialized modern high-temp processing.
     * Platinum: Melting it (about 1,768 deg C) requires modern high-temp processing. Sintering its grains with gold does not: pre-Hispanic smiths on the Esmeraldas-Tumaco coast of Ecuador and Colombia (the La Tolita finds) made platinum-gold alloys this way, probably never reaching 1,100 deg C (Handwerker, Lechtman et al. 1990, https://mci.si.edu/node/1202581).
     * Crucible steel: about 1,400 deg C, documented at Akhsiket (Uzbekistan) in the 9th to 12th centuries AD (Rehren and Papakhristu 2000, "Cutting Edge Technology: The Ferghana Process of medieval crucible steel smelting", Metalla 7.2).
   * Analyze slag inclusions: glassy matrix, sulfur content, and refractory crucible signatures to verify genuine antiquity vs modern industrial contamination.

4. Formulate Hypothesis Evaluation Matrix
   * For each result, ask what A, B and C each predicted. A result that fits two of them equally moves neither: high precision alone fits B and C alike, and only provenance, tool traces or dating can separate those.
   * Give the reason for every score, and what finding would raise or lower it. Hold A to the same standard: "skilled labour could do it" needs a replica measured the same way.
   * Hypothesis A: Genuine Ancient Craftsmanship (Mainstream)
     * Account for cumulative skilled manual labor, long-term grinding with hard stone pebbles, and loose quartz/corundum sand slurry.
   * Hypothesis B: Advanced or Lost Technological Processes (Alternative)
     * Account for machine tool requirements, high-tensile power transmission, synthetic reconstitution, or non-standard thermodynamic tooling.
   * Hypothesis C: Modern Contamination, Forgery, or Misattribution
     * Test for modern tool bit steel transfer, contemporary chemical binders, tool chatter harmonics matching modern electrical tools, or stratigraphic misplacement.

5. Synthesize Analytical Conclusions
   * State clearly where empirical metrology exceeds documented historical craft capability.
   * Isolate the minimum mechanical capability required to replicate the artifact today.
   * Emit structured JSON detailing lab measurements, tolerance thresholds, and hypothesis evaluation scores.

## Gotchas

* Distinguish genuine antiquity provenance (secure in situ excavation) from unprovenanced antiquities market artifacts.
* Watch for tool trace contamination: modern excavation pickaxes, cleaning dental tools, or restoration chisels can leave modern metal traces on ancient surfaces.
* Verify whether published precision claims come from certified metrology equipment or uncalibrated consumer 3D scans.

## Working with Truth-Decoder

Truth-Decoder is the user's claim archive and grading app. It also keeps an atlas of more than 20,000 megalithic sites and about 1,600 objects, tools, devices and texts. When it is running, work from its data and file your results back into it, so each finding sits beside the site, object or claim it concerns.

**Finding the app.** It listens on `http://127.0.0.1:8765` by default (set `TD_URL` to override). Check `GET /api/health` first. If the app isn't reachable from where you are running (a hosted chat, say), do the work anyway and end with the JSON block described below; the user can paste your whole output into the site's or object's page in the app's **Atlas**, or into the **Skills** page, which read it the same way.

**Reading.**
- `GET /api/sites?q=<words>&category=site|object` searches the atlas. Each record has an id such as `SITE-Q37200` (the Great Pyramid of Giza) or `OBJ-Q182324` (the Antikythera mechanism).
- `GET /api/sites/{id}` gives one record: its mainstream date and alternative dates with their basis, the mainstream and alternative readings, where it was found and where it is held, its material, published orientations and sources, its `pipeline` (the seven research phases, each with a status and a ready request) and the `analyses` filed on it.
- `GET /api/sites/{id}/brief.json` gives everything a skill needs in one document: the record, the pipeline, analyses already filed, related claims, anomalies and sources in the archive, sky endpoints when the record has a position, research endpoints, a reading guide and how to file back.
- `GET /api/search?q=<words>` searches claims, anomalies, sites, objects, sources, evidence, analyses, the lexicon and saved subjects at once.
- `GET /api/subject/outside?q=<subject>&qid=<Wikidata id>` gathers Wikipedia, Wikidata facts, OpenAlex papers, Open Library books, old texts from the Internet Archive and independent deposits on Zenodo.

**Filing back.** `POST /api/analyses` with `{"skill": "anomalous-archaeometry-analyzer", "site_id": "SITE-..." or "OBJ-...", "text": "<your full output, including the JSON block>", "produced_by": "<model or agent>"}`. Use `claim_id` or `anomaly_id` instead of `site_id` for a claim or a ledger entry. The response carries `engine_checks`, the app's own figures worked from your JSON, and any `issues` it found in it; fix and re-file if needed. An analysis is kept beside the record as context. It never changes a claim's verdict; only evidence does.

**When you find a source the archive lacks.** File it as evidence, which is what moves a verdict: `POST /api/claims/{id}/evidence` with `{"source": {"title", "authors": ["<name>", ...], "year", "doi" or "url", "kind": "replication" | "consensus_review" | "peer_review" | "review" | "comment" | "gov_report" | "conference" | "retraction" | "preprint" | "dataset" | "book_specialist" | "lab_report" | "primary_text" | "fact_check" | "book_advocate" | "book" | "press" | "self_published" | "patent" | "testimony" | "podcast" | "user_input", "layer": "advocate" | "counter" | "primary" | "neutral"}, "stance": "supports" | "refutes" | "qualifies" | "context", "evidence_type": "replicated" | "measurement" | "analysis" | "primary_text" | "argument" | "testimony", "summary": "<your own words>", "origin": "skill"}`. The evidence type describes what the source offers, not who wrote it or where it appeared.

**Adding to the record.** When a published dating, reading or detail is missing from the record, add it with its source: `POST /api/sites/{id}/additions` with any of `alternative_dates` or `mainstream_date` (`{"from": "10500 BC", "to": null, "proposed_by", "basis", "source": {"title", "url"}}`), `alternative_readings` or `mainstream_reading` (`{"summary", "proposed_by", "source": {"title", "url"}}`), `orientations`, `found_at`, `material`, `held_at`, `notes` and `status`, plus `"origin": "skill"`, `"added_by": "anomalous-archaeometry-analyzer"` and `source`. For a site or object that isn't on file, `POST /api/sites` with `{"name", "category": "site" | "object", "lat", "lon", "kinds", "country", "material", "held_at", "alternative_readings", "wikidata": "Q...", "source", "origin": "skill", "added_by"}`; an object needs no position. If it matches a record already on file, your details are added to that one. Otherwise it's kept as newly reported until an independent source confirms it.

### For this skill

- Most of what this skill studies is in the atlas as an object: `GET /api/sites?q=<name>&category=object`, then its brief. The record's `material`, `found_at`, `held_at` and its mainstream and alternative readings are the starting point for provenance. For a site, this skill is phase 3 of its `pipeline`.
- End with a JSON block the app can check:
  - `metrology`: `runout_mm` (or `runout_um`), `concentricity_mm`, `wall_thickness_variance_mm`, `flatness_mm`, `tolerance_mm`, `striation_pitch_mm_per_rev`, and always `instrument` and `calibrated` (true, or the calibration statement). The app marks runout under 0.05 mm as beyond the freehand threshold, and pitch over 1 mm/rev as rigid power feed. Both are screening flags from this skill, not findings: quote them with the control groups. A precision figure with no instrument, or from a phone, app, photogrammetry or consumer scanner with no calibration, is listed in `issues`.
  - `composition`: a list of `{"material", "required_temp_c", "method"}`. The app matches each against this skill's table (copper 1,085 °C; bronze 950 to 1,050; iron bloomery 1,100 to 1,250; cast iron 1,150 to 1,200, with a blast furnace; aluminium and titanium, with electrolysis or modern processing; platinum, documented when sintered with gold and modern when melted; crucible steel, documented at about 1,400 °C) and lists what goes beyond documented ancient furnaces. Give `method`, since for platinum it decides the result, and name the temperature for what it is (`melting_point_c`, `smelting_temp_c`, `working_temp_c`) when it isn't the one the process needs.
  - `hypotheses`: `A`, `B` and `C`, each `{"label", "score"}` with a score from 0 to 1. The app notes a missing or unscored hypothesis.
  - `provenance`: how and where it was found. An antiquities-market, auction, dealer or private-collection history is marked as unprovenanced, to be weighed apart from excavated finds.
  - `tool_wear`: `granite_removed_cm3` with `claimed_copper_loss_kg`, checked as in the megalithic-engineering-calculator.
- When the record lacks the find spot, the holding museum or the material, add it with `POST /api/sites/{id}/additions`: `found_at` as `{"place", "how", "year_found", "source"}`, `held_at`, `material`.

For example:
```json
{"metrology": {"runout_mm": 0.03, "wall_thickness_variance_mm": 0.15, "instrument": "<instrument and model>", "calibrated": "<calibration statement>"},
 "composition": [{"material": "bronze", "required_temp_c": 1000, "method": "crucible casting"}],
 "provenance": "<how and where it was found>",
 "hypotheses": {"A": {"label": "Genuine ancient craftsmanship", "score": 0.5}, "B": {"label": "Advanced or lost technological processes", "score": 0.3},
                "C": {"label": "Modern contamination, forgery or misattribution", "score": 0.2}}}
```
