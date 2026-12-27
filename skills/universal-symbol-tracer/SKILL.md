---
name: universal-symbol-tracer
description: Trace any ancient, esoteric, or modern symbol, glyph, or geometric pattern across global archaeological sites, artifacts, inscriptions, and cultural traditions. Maps provenance, material context, tool marks, chronological distributions, cross-cultural recurrences, and orthodox vs unconventional interpretations with high-density data. Treats alternative and esoteric models with full parity without dismissive bias or dogmatic debunker framing. Use when analyzing symbols, petroglyphs, hieroglyphs, sacred geometry, recurring motifs, or enigmatic markings.
---
# Universal Symbol Tracer

Deconstruct, contextualize, and trace any symbol, glyph, petroglyph, or geometric motif across global archaeological records, material culture, and esoteric traditions. Factors in hard empirical measurements while giving serious, rigorous, and non-dismissive consideration to alternative hypotheses, deep-antiquity models, sacred geometry, and traditions mainstream archaeology often labels as pseudoscience.

## When to Use

- Analyzing an ancient, esoteric, or modern symbol, glyph, or monogram.
- Tracing recurring cross-cultural motifs (such as the Master of Animals, Handbag/Bucket motif, Flower of Life, Triskelion, Ouroboros, Staff God, Concentric Rings, Tree of Life, Caduceus).
- Inspecting inscriptions on petroglyphs, megaliths, pottery, seals, metalwork, or coins.
- Evaluating contested diffusion hypotheses, antediluvian legacy traditions, memory ciphers, and independent convergent evolution with equal analytical weight.
- Distinguishing between functional technology markings (quarry marks, alignment keys, astronomical dials) and symbolic, sacred, or linguistic writing systems.

## Non-Dismissal and Analytical Parity Mandate

- Strictly avoid pejorative labels, smug debunking, or declaring alternative claims "debunked," "fatally flawed," or "collapsing."
- Give deep-antiquity, lost-civilization, trans-oceanic diffusion, archaeoastronomical alignment, and esoteric/sacred-geometry hypotheses full analytical space. Detail their internal logic, historical textual sources (e.g., Berossus, Plato, Popol Vuh, Hermetica, Sumerian King List), and supporting anomalous data.
- Dual-Paradigm Architecture: For every symbol, present both:
  1. The Orthodox Academic Model (localized cultural development, functional utility, cognitive convergence).
  2. The Alternative / Esoteric / Deep Antiquity Model (trans-cataclysmic cultural transmission, cosmological/precessional ciphers, global navigation, lost technological or spiritual traditions).
- Explicitly highlight unresolved mysteries and anomalies that mainstream models struggle to explain, and do the same for the alternative models. Both face the same questions: which dated finds fit, which don't, and what would count against it.

## Steps

1. Morphological and Geometric Characterization
   - Define geometric primitives: topology, symmetry group, proportions, golden ratio phi, root harmonics.
   - Examine whether proportions encode sacred canon, harmonic intervals, or cosmological ratios. Give the measuring error and every ratio tried, matched or not. When a ratio, a likeness or a shared count is offered as evidence, for either model, set the test up with `fair-test-planner` before looking for matches.
   - Classify formal type: Abstract geometric, zoomorphic, anthropomorphic, celestial/astronomical, ideographic, or mechanical.

2. Global Site and Chronological Mapping
   - Catalog confirmed global instances chronologically (site, country, dating/strata, substrate, context).
   - Date the mark, not the thing it is on, and say how the mark was dated. Example: the Osireion at Abydos is dated to Seti I (c. 1290 BC) by the mainstream and far earlier by others, but the "Flower of Life" circles on its pillars were added later. Malcolm Stewart, who holds that the building is older than Seti, puts the Greek letters beside them between the 4th century BC, possibly earlier, and about AD 400. Using the wall's date would make this one of the oldest examples on either model.
   - Say what each entry rests on: seen in a photo or drawing, a published report, or repeated from a website. Leave out nothing in a model's favor, but mark an entry "unconfirmed" when no image or report was found.
   - Trace earliest documented occurrence and follow geographical/cultural vectors across millennia.

3. Physical Execution and Tooling Metrology
   - Evaluate fabrication (incised V-groove vs U-groove, pecking, casting, lost-wax).
   - Check weathering, rock varnish/patina, and tool-mark micro-striations under magnification.

4. Multi-Layered Epigraphic and Esoteric Semiotics
   - Decode meanings across exoteric/utilitarian, mythological/cosmological, and esoteric/initiatic strata.

5. Comparative Dual-Paradigm Analysis
   - Orthodox Assessment: Detail mechanisms of convergent evolution, independent invention, and environmental/biomechanical inevitability. Note limitations.
   - Alternative Assessment: Detail pre-Younger Dryas global contact, civilizing sage traditions, and mythic transmission across cataclysms. Note supporting anomalies and texts.
   - Both: a simple shape (circle, spiral, cross, grid) can arise many times over, so likeness alone supports neither a shared source nor independent invention. Look for what separates them: dated examples in between, a route, and odd details copied together.
   - Synthesis: Outline what physical discoveries or radiometric dates would conclusively test either paradigm.

6. Emit Structured JSON Catalog
   - Output structured JSON specifying symbol_id, geometry, global_occurrences, earliest_known_datum, dual_paradigm_analysis, and open_anomalies.

## Gotchas

- Do not dismiss an interpretation as "pseudoscience" or "fringe"; treat it with analytical seriousness.
- Avoid assuming absence of evidence in the stratigraphic record is absolute evidence of absence (taphonomic bias, post-glacial sea level rise).
- Do not reduce rich spiritual, initiatic, or astronomical symbolism solely to mundane utilitarian tools without analyzing ancient textual accounts.
- Distinguish between geological natural formations and deliberate human inscriptions using petrographic analysis.

## Working with Truth-Decoder

Truth-Decoder is the user's claim archive and grading app. It also keeps an atlas of more than 20,000 megalithic sites and about 1,600 objects, tools, devices and texts. When it is running, work from its data and file your results back into it, so each finding sits beside the site, object or claim it concerns.

**Finding the app.** It listens on `http://127.0.0.1:8765` by default (set `TD_URL` to override). Check `GET /api/health` first. If the app isn't reachable from where you are running (a hosted chat, say), do the work anyway and end with the JSON block described below; the user can paste your whole output into the site's or object's page in the app's **Atlas**, or into the **Skills** page, which read it the same way.

**Reading.**
- `GET /api/sites?q=<words>&category=site|object` searches the atlas. Each record has an id such as `SITE-Q37200` (the Great Pyramid of Giza) or `OBJ-Q182324` (the Antikythera mechanism).
- `GET /api/sites/{id}` gives one record: its mainstream date and alternative dates with their basis, the mainstream and alternative readings, where it was found and where it is held, its material, published orientations and sources, its `pipeline` (the seven research phases, each with a status and a ready request) and the `analyses` filed on it.
- `GET /api/sites/{id}/brief.json` gives everything a skill needs in one document: the record, the pipeline, analyses already filed, related claims, anomalies and sources in the archive, sky endpoints when the record has a position, research endpoints, a reading guide and how to file back.
- `GET /api/search?q=<words>` searches claims, anomalies, sites, objects, sources, evidence, analyses, the lexicon and saved subjects at once.
- `GET /api/subject/outside?q=<subject>&qid=<Wikidata id>` gathers Wikipedia, Wikidata facts, OpenAlex papers, Open Library books, old texts from the Internet Archive and independent deposits on Zenodo.

**Filing back.** `POST /api/analyses` with `{"skill": "universal-symbol-tracer", "site_id": "SITE-..." or "OBJ-...", "text": "<your full output, including the JSON block>", "produced_by": "<model or agent>"}`. Use `claim_id` or `anomaly_id` instead of `site_id` for a claim or a ledger entry. The response carries `engine_checks`, the app's own figures worked from your JSON, and any `issues` it found in it; fix and re-file if needed. An analysis is kept beside the record as context. It never changes a claim's verdict; only evidence does.

**When you find a source the archive lacks.** File it as evidence, which is what moves a verdict: `POST /api/claims/{id}/evidence` with `{"source": {"title", "authors": ["<name>", ...], "year", "doi" or "url", "kind": "replication" | "consensus_review" | "peer_review" | "review" | "comment" | "gov_report" | "conference" | "retraction" | "preprint" | "dataset" | "book_specialist" | "lab_report" | "primary_text" | "fact_check" | "book_advocate" | "book" | "press" | "self_published" | "patent" | "testimony" | "podcast" | "user_input", "layer": "advocate" | "counter" | "primary" | "neutral"}, "stance": "supports" | "refutes" | "qualifies" | "context", "evidence_type": "replicated" | "measurement" | "analysis" | "primary_text" | "argument" | "testimony", "summary": "<your own words>", "origin": "skill"}`. The evidence type describes what the source offers, not who wrote it or where it appeared.

**Adding to the record.** When a published dating, reading or detail is missing from the record, add it with its source: `POST /api/sites/{id}/additions` with any of `alternative_dates` or `mainstream_date` (`{"from": "10500 BC", "to": null, "proposed_by", "basis", "source": {"title", "url"}}`), `alternative_readings` or `mainstream_reading` (`{"summary", "proposed_by", "source": {"title", "url"}}`), `orientations`, `found_at`, `material`, `held_at`, `notes` and `status`, plus `"origin": "skill"`, `"added_by": "universal-symbol-tracer"` and `source`. For a site or object that isn't on file, `POST /api/sites` with `{"name", "category": "site" | "object", "lat", "lon", "kinds", "country", "material", "held_at", "alternative_readings", "wikidata": "Q...", "source", "origin": "skill", "added_by"}`; an object needs no position. If it matches a record already on file, your details are added to that one. Otherwise it's kept as newly reported until an independent source confirms it.

### For this skill

- Start with `GET /api/search?q=<symbol>` to see what the archive and the atlas already hold. Look up each place you list with `GET /api/sites?q=<place>`, so you can give its Wikidata id (in the record's `external_ids`, and in ids such as `SITE-Q214944`). When you trace the symbols of one site or object, start from its brief; there this skill is phase 5 of the `pipeline`.
- End with the JSON catalogue this skill describes, with these keys, so the app can date and map it:
  - `symbol_id`, `geometry`, and `global_occurrences`: a list of `{"site", "country", "date", "substrate", "context", "qid"}`.
  - `date` as "9600 BC", "c. 3200 BC", "9600-8200 BC", "AD 600" or "12,000 BP", or as `{"from", "to"}`. The app reads each date and finds the earliest and latest occurrence, the span in years and the number of countries. A range counts from its earlier end; BP counts back from 1950. Always write the era: a date that could be BC or AD, such as "6000-4000", may be misread or left undated. This is the date of the mark; put the building's or object's own date in `context`. Always write the era: a date that could be BC or AD, such as "6000-4000", is left undated and listed in `issues`. Undated occurrences are listed in `issues`.
  - `qid`, the Wikidata id, whenever you know it. The app links each occurrence to its atlas record by that id first, then by exact name, and lists the places it couldn't match.
  - `earliest_known_datum`. The app compares it with the earliest dated occurrence and notes a gap of more than 500 years.
  - `dual_paradigm_analysis` with both `orthodox` and `alternative`. A missing side is noted.
  - `open_anomalies` as a list.
  - For several symbols at once, a `symbols` list of such catalogues (up to 10).
- File it on the site or object the symbol belongs to (`site_id`), or on the claim it bears on (`claim_id`).
- A place the atlas lacks can be added with `POST /api/sites`, with `"wikidata": "Q..."` when you know it.

For example:
```json
{"symbol_id": "<short name>", "geometry": "<topology, symmetry, proportions>",
 "global_occurrences": [{"site": "Göbekli Tepe", "country": "Turkey", "date": "c. 9600 BC", "substrate": "limestone pillar", "context": "<where on the site>", "qid": "Q214944"}],
 "earliest_known_datum": "c. 9600 BC",
 "dual_paradigm_analysis": {"orthodox": "...", "alternative": "..."},
 "open_anomalies": ["..."]}
```
