---
name: archaeological-intelligence-orchestrator
description: Master investigative pipeline for full-spectrum archaeological, megalithic, and anomalous artifact evaluations. Sequentially chains geological weathering, structural engineering mechanics, precision archaeometry, archaeoastronomy, global symbol tracing, and esoteric textual traditions into a unified dual-paradigm dossier. Use when analyzing ancient sites, megalithic monuments, out-of-place artifacts (OOPArts), or contested archaeological discoveries.
---
# Archaeological Intelligence Orchestrator

Execute a comprehensive, multi-disciplinary investigation of ancient sites, megaliths, and contested artifacts by coordinating specialized domain skills in a strict, sequential pipeline.

## When to Use

- Conducting a holistic, full-spectrum investigation of an ancient site (e.g. Giza, Baalbek, Göbekli Tepe, Tiwanaku, Puma Punku, Gunung Padang, Nan Madol, Easter Island).
- Investigating anomalous artifacts (OOPArts) requiring simultaneous materials science, metrology, symbolic context, and historical textual cross-referencing.
- Evaluating competing claims where orthodox archaeology and alternative/deep-antiquity models disagree.
- Producing unified, machine-readable datasets that integrate hard physics with ancient textual parity.

## The Execution Pipeline

Execute all seven phases sequentially. Pass the quantitative constraints derived in earlier phases forward as baseline inputs for subsequent phases. If a phase can't apply (no bedrock under a portable object, no known find spot), say so in its section with the reason, and never fill it with guesses.

Two more skills join wherever they fit:
- `fair-test-planner`: before any phase looks for a match (stars and dates in phase 4, ratios and shared motifs in phase 5, numbers in monuments, precision in phase 3, hidden rooms in phase 1). Write the pass mark, the decoys and the number of tries first, and give the orthodox match the same test.
- `suppression-claim-investigator`: when someone says a dig, scan, find or paper about this subject was hidden, stopped, destroyed or shut out, or when the case leans on an institution's denial. Report which steps are on paper. An unproven cover-up doesn't lower the alternative model's score, and a proven one raises only the steps it documents.

### Phase 1: Geological and Subsurface Baseline
Call or apply the methodology of `geological-weathering-evaluator`:
- Determine bedrock lithology, bedding planes, and jointing systems.
- Quantify weathering mechanisms: Bögli-Franke calcite dissolution kinetics, haloclasty (salt spalling), and eolian abrasion.
- Evaluate subsurface geophysical data: seismic refraction P-wave velocity ($V_p$) profiles and weathering diffusion depth ($z \propto \sqrt{D_{\text{eff}} \cdot t}$).
- Establish regional paleoclimate bounds (precipitation isohyets, pluvial intervals like the African Humid Period, Younger Dryas boundary markers).

### Phase 2: Megalithic Structural Physics and Logistics
Call or apply the methodology of `megalithic-engineering-calculator`:
- Quantify block masses, volumes, densities, and transport distances from source quarries.
- Compute pulling forces, friction coefficients ($\mu$), and manpower requirements on inclines ($F_{\text{pull}} = mg(\sin\theta + \mu\cos\theta)$).
- Calculate site staging logistics, hauler crew footprints, and ground bearing pressure limits.
- Evaluate lifting, levering, counterweight, and ramp geometries against physical site boundaries.

### Phase 3: Materials Science and Precision Metrology
Call or apply the methodology of `anomalous-archaeometry-analyzer`:
- Quantify cutting kerfs, core drill striation pitch, and optical flat-face tolerances.
- Calculate consumable tool loss ratios (e.g. volumetric copper-to-granite erosion rates in three-body abrasive cutting) and pyrotechnical fuel requirements.
- Inspect rotational runout on turned hard-stone vessels using Coordinate Measuring Machine (CMM) baselines.
- Screen for modern tool contamination, blast damage, or 19th-century restoration marks.

### Phase 4: Archaeoastronomy and Precessional Horizons
Call or apply the methodology of `archaeoastronomy-verifier`:
- Quantify cardinal, equinoctial, and solstitial azimuth deviations.
- Model precessional shifts (25,772-year cycle) to test whether sightlines or shaft alignments target specific stellar markers (e.g. Orion's Belt, Sirius, Thuban, Pleiades) at specific historical or deep-antiquity epochs.
- Cross-reference astronomical alignments with paleoclimatic dates derived in Phase 1.

### Phase 5: Epigraphic and Global Symbol Tracing
Call or apply the methodology of `universal-symbol-tracer`:
- Categorize symbols, glyphs, and petroglyphs by topology, symmetry group, and geometric ratios (e.g. golden ratio, root harmonics).
- Map global chronological occurrences and material substrates across cultures.
- Distinguish between functional engineering markings (mason alignment keys, clamp sockets), astronomical notations, and sacred/initiatic iconography.
- Evaluate cultural transmission models: biomechanical/cognitive convergence versus trans-oceanic maritime diffusion.

### Phase 6: Textual and Esoteric Parity
Cross-reference physical findings with ancient historical, mythological, and esoteric traditions:
- For every text, give the date of the oldest copy and the date claimed for its content; they are often centuries apart.
- Query primary textual sources (e.g. Sumerian King List, Berossus's Babyloniaca, Manetho, Turin Canon, Plato's Timaeus/Critias, Popol Vuh, Hermetica).
- Map civilizing hero traditions (Apkallu, Seven Sages, Viracocha, Quetzalcoatl) to physical architectural sequences.
- Address taphonomic bias and the impact of post-glacial meltwater pulses (120m sea level rise) on coastal archaeological preservation.

### Phase 7: Synthesis and Structured JSON Dossier
Compile an integrated comparison matrix balancing the Orthodox Academic Model against the Alternative / Deep Antiquity Model. State each in its supporters' strongest form with their own sources, and list the evidence for and against each. Score both last, by the same scale:
- 0.8 to 1.0: the mechanism was shown at this scale and dated evidence from this site supports it.
- 0.5 to 0.7: shown at a smaller scale or elsewhere, and nothing here contradicts it.
- 0.2 to 0.4: possible in principle, not shown, or in conflict with a good measurement.
- 0.0 to 0.1: conflicts with physics or with several independent measurements.

Give the reason beside each score, and the one finding that would move it most. The scores needn't add up to 1; both can be high, and both can be low.

Complete the dossier by outputting an integrated JSON document with the following top-level structure:
- `site_or_artifact_id`: Canonical designation.
- `geological_baseline`: Lithology, $V_p$ profiles, dissolution balance, paleoclimate epoch.
- `engineering_physics`: Tonnage, friction forces, hauler counts, copper wear expenditure.
- `metrology_and_tooling`: Kerfs, tolerances, runout, striation mechanics.
- `archaeoastronomy`: Azimuths, horizon alignments, precessional epoch matches.
- `symbolic_and_textual_links`: Glyphs, ancient textual references, cross-cultural parallels.
- `dual_paradigm_scorecard`:
  - `orthodox_model`: Hypothesis, mechanism, supporting evidence, unresolved paradoxes, feasibility score (0.0 to 1.0).
  - `alternative_model`: Hypothesis, ancient sources, supporting anomalies, open testable questions, feasibility score (0.0 to 1.0).
- `key_anomalies`: Unresolved empirical data points requiring further testing.

## Gotchas

- Never skip the Phase 1 geological baseline at a site: a star or motif match can't be read as a date until something independent limits the date. For a portable object, use its find spot and burial deposit instead, or record that there is none.
- Maintain strict analytical parity: do not dismiss alternative models with pejorative language, and do not accept any hypothesis, orthodox or alternative, that violates thermodynamics or structural mechanics or that has skipped the check the other side had to pass.
- Watch for equifinality: explicitly state when multiple distinct processes (e.g. flash floods vs continuous rain, or direct diffusion vs biomechanical convergence) produce identical physical signatures.

## Working with Truth-Decoder

Truth-Decoder is the user's claim archive and grading app. It also keeps an atlas of more than 20,000 megalithic sites and about 1,600 objects, tools, devices and texts. When it is running, work from its data and file your results back into it, so each finding sits beside the site, object or claim it concerns.

**Finding the app.** It listens on `http://127.0.0.1:8765` by default (set `TD_URL` to override). Check `GET /api/health` first. If the app isn't reachable from where you are running (a hosted chat, say), do the work anyway and end with the JSON block described below; the user can paste your whole output into the site's or object's page in the app's **Atlas**, or into the **Skills** page, which read it the same way.

**Reading.**
- `GET /api/sites?q=<words>&category=site|object` searches the atlas. Each record has an id such as `SITE-Q37200` (the Great Pyramid of Giza) or `OBJ-Q182324` (the Antikythera mechanism).
- `GET /api/sites/{id}` gives one record: its mainstream date and alternative dates with their basis, the mainstream and alternative readings, where it was found and where it is held, its material, published orientations and sources, its `pipeline` (the seven research phases, each with a status and a ready request) and the `analyses` filed on it.
- `GET /api/sites/{id}/brief.json` gives everything a skill needs in one document: the record, the pipeline, analyses already filed, related claims, anomalies and sources in the archive, sky endpoints when the record has a position, research endpoints, a reading guide and how to file back.
- `GET /api/search?q=<words>` searches claims, anomalies, sites, objects, sources, evidence, analyses, the lexicon and saved subjects at once.
- `GET /api/subject/outside?q=<subject>&qid=<Wikidata id>` gathers Wikipedia, Wikidata facts, OpenAlex papers, Open Library books, old texts from the Internet Archive and independent deposits on Zenodo.

**Filing back.** `POST /api/analyses` with `{"skill": "archaeological-intelligence-orchestrator", "site_id": "SITE-..." or "OBJ-...", "text": "<your full output, including the JSON block>", "produced_by": "<model or agent>"}`. Use `claim_id` or `anomaly_id` instead of `site_id` for a claim or a ledger entry. The response carries `engine_checks`, the app's own figures worked from your JSON, and any `issues` it found in it; fix and re-file if needed. An analysis is kept beside the record as context. It never changes a claim's verdict; only evidence does.

**When you find a source the archive lacks.** File it as evidence, which is what moves a verdict: `POST /api/claims/{id}/evidence` with `{"source": {"title", "authors": ["<name>", ...], "year", "doi" or "url", "kind": "replication" | "consensus_review" | "peer_review" | "review" | "comment" | "gov_report" | "conference" | "retraction" | "preprint" | "dataset" | "book_specialist" | "lab_report" | "primary_text" | "fact_check" | "book_advocate" | "book" | "press" | "self_published" | "patent" | "testimony" | "podcast" | "user_input", "layer": "advocate" | "counter" | "primary" | "neutral"}, "stance": "supports" | "refutes" | "qualifies" | "context", "evidence_type": "replicated" | "measurement" | "analysis" | "primary_text" | "argument" | "testimony", "summary": "<your own words>", "origin": "skill"}`. The evidence type describes what the source offers, not who wrote it or where it appeared.

**Adding to the record.** When a published dating, reading or detail is missing from the record, add it with its source: `POST /api/sites/{id}/additions` with any of `alternative_dates` or `mainstream_date` (`{"from": "10500 BC", "to": null, "proposed_by", "basis", "source": {"title", "url"}}`), `alternative_readings` or `mainstream_reading` (`{"summary", "proposed_by", "source": {"title", "url"}}`), `orientations`, `found_at`, `material`, `held_at`, `notes` and `status`, plus `"origin": "skill"`, `"added_by": "archaeological-intelligence-orchestrator"` and `source`. For a site or object that isn't on file, `POST /api/sites` with `{"name", "category": "site" | "object", "lat", "lon", "kinds", "country", "material", "held_at", "alternative_readings", "wikidata": "Q...", "source", "origin": "skill", "added_by"}`; an object needs no position. If it matches a record already on file, your details are added to that one. Otherwise it's kept as newly reported until an independent source confirms it.

### For this skill

- Start from `GET /api/sites/{id}/brief.json`. Its `pipeline` lists the seven phases with the skill for each, a `status` (`filed`, `in_dossier` or `open`) and a ready `request`. Phase 1 is the geological-weathering-evaluator, 2 the megalithic-engineering-calculator, 3 the anomalous-archaeometry-analyzer, 4 the archaeoastronomy-verifier and 5 the universal-symbol-tracer. Phases 6 (textual parity) and 7 (synthesis) are this skill's own.
- Reuse what is already filed. `GET /api/analyses?site_id=<id>` gives every analysis on the record in full, with its JSON (`payload`) and the app's figures (`engine_checks`). Build on them, and say which ones you used.
- Each phase can also be run on its own by its specialist skill and filed on the same record; the pipeline then shows it as filed. Do that when one phase needs more depth than the dossier gives it.
- For phase 4, `GET /api/sites/{id}/orientation` checks the record's published axes, and `POST /api/sky/alignment` tests stars at both dates. The archaeoastronomy-verifier skill describes the sky engine in full.
- End with the dossier as one JSON block, with the keys this skill names. Inside each section use the specialist's keys, so the app can rerun its check:
  - `site_or_artifact_id`: the record's name as the atlas gives it, such as "Great Pyramid of Giza".
  - `geological_baseline`: `dissolution`, `diffusion` and `vp_profiles`, as in the geological-weathering-evaluator.
  - `engineering_physics`: `blocks` and `tool_wear`, as in the megalithic-engineering-calculator.
  - `metrology_and_tooling`: `metrology`, `composition`, `hypotheses` and `provenance`, as in the anomalous-archaeometry-analyzer.
  - `archaeoastronomy`: `orthodox_date`, `alternative_date` and `alignments`, a list of `{"label", "star", "value", "quantity": "meridian_altitude" | "rising_azimuth", "side"}`. Filed with `site_id`, the target latitude comes from the record; otherwise add `"target": {"name", "lat"}`.
  - `symbolic_and_textual_links`: `symbol_id` and `global_occurrences` (or a `symbols` list), as in the universal-symbol-tracer, plus `textual_references` for phase 6.
  - `dual_paradigm_scorecard`: `orthodox_model` (`hypothesis`, `mechanism`, `supporting_evidence`, `unresolved_paradoxes`, `feasibility_score`) and `alternative_model` (`hypothesis`, `ancient_sources`, `supporting_anomalies`, `open_testable_questions`, `feasibility_score`), each score from 0 to 1. Add `counter_evidence` and `score_reason` to both models; the app keeps them.
  - `key_anomalies`: a list.
  - Optional: `fair_tests` (`{"claim", "pass_mark", "tries", "call"}`) and `suppression_chain` (the steps with their status). The app keeps both as given. It takes the two skills' own reports as separate analyses only if `GET /api/skills` lists them.
- The app reports which of the seven phases the dossier covers and names the missing ones; a missing phase 1 is called out when phase 4 or 5 is present. It runs each specialist's check on its section, recomputes the alignments with its own sky engine, links symbol sites to the atlas, and shows both scorecards side by side.
- File it with `site_id`. A dossier filed with no id goes on the atlas record whose name its `site_or_artifact_id` matches exactly.
