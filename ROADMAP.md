# Roadmap

## Done

**Release 1:** gold set, four-level pipeline, cloud and local models, the observatory interface.

**Release 2:**
- Evidence workbench: add sources to any claim, with tiers capped by kind and retractions downgraded.
- Evidence scout: two-sided literature search, citation trails and published fact-checks.
- Source verification against OpenAlex and Crossref, with the gold set corrected as a result.
- Jury of judges from different model families.
- Coincidence test for numerology claims.
- Markdown dossiers.
- Security review fixes.

**Release 3: alternative research at the front**
- Evidence ranked by type (replicated data to testimony), never by venue or author; the gold set re-graded under that rule.
- Both accounts on trial: eight orthodox counterpart claims, graded on the same scale, shown head to head.
- The anomaly ledger, with ten gold anomalies including three overturned consensuses.
- The sky engine: long-term precession, proper motion, IAU constellations and refraction, with a when-does-it-fit solver and a look-elsewhere check.
- Four agent skills working alongside the app: claim briefs, filed analyses, the archive graph contract, a 3D Constellation view.
- The scout searches books (Open Library) and independent researchers' own work as well as papers.
- Existing databases pick up new gold content on start-up.

**Release 3.2: the site gazetteer**
- Every megalithic site in Wikidata (19,945 records) plus 135 researched sites with mainstream and alternative dates and published orientations, on one map.
- Imports from Wikidata, OpenStreetMap, CSV, GeoJSON, KML and JSON files, people and skills, matched without duplicates; refreshes every 7 days; recent research to check.
- Any site opens in the sky engine; every published orientation is checked against the Sun, the Moon's standstills and bright stars at each date, with a chance figure.

**Release 3.3: search, objects and the research pipeline**
- One search across the archive and the atlas; subject pages that add Wikipedia, Wikidata, OpenAlex, Open Library, the Internet Archive and Zenodo; saved subjects re-checked weekly for anything new.
- Objects, tools, devices and texts in the atlas: 68 researched with mainstream and alternative readings, find spots and holding museums, and 1,649 artefacts from Wikidata.
- Five archaeology skills (orchestrator, weathering, engineering, archaeometry, symbols) filing on sites and objects, with the app's own figures for each and the seven-phase pipeline on every record.

**Release 3.1: deep time**
- The sky engine reaches 1,000,000 BC: Laskar's solutions for Earth's wobble, 2,742 Hipparcos stars brighter than magnitude 5 at some point in that time, magnitudes at the date, a Monte Carlo error bar on every star, and the spread between Earth models on every result.

**Release 3.4: the library, and a full check**
- The library: 1,679 published works by 338 people on both sides, and 227 claims in their proponents' strongest form, with the best reply and the answer to it where one was found.
- Every source in the gold set opened and checked, and the strongest papers added for each side: 169 sources and 234 pieces of evidence.
- A verdict is reused only for a claim with the same words; with nothing on file for or against, a claim stays ungraded instead of being marked down.
- Updates keep everything a person or skill added, and a backup command saves a dated copy.
- The desktop app stops its backend when you quit, and says what is wrong when it can't start.

**Release 3.5 (this release): stone, sound and wear**
- Measurements from 93 places, part by part, with maps, 49 differences explained from both sides, 108 stones and materials, and links to scans.
- Wear and age: what weather would take since each date, and which dates suit a loss, for both chronologies, tested on 12 structures of known age.
- New evidence on both sides, and claims re-graded by hand; a changed grade shows when and why. The archive holds 51 graded claims, 241 sources and 379 pieces of evidence.
- The Smithsonian on file: nine claims about its records, status, lost objects and human remains, and what it is said to have hidden, with four rival accounts.
- Two more agent skills: a fair-test planner and a suppression-claim investigator. The nine older skills now put both sides to tests they could fail.
- Crew sums that know damp sand from mud and short pulls from all-day hauling, checked against the 1994 Stonehenge trial; figures with no source are called assumed.
- A view-only copy of the app as plain files, for any browser.

## Release 4: deeper investigation

Ordered by how much each would improve verdicts.

1. **Search that follows leads.** After a first search, the model reads the results and proposes follow-up queries, following SAFE's multi-step search. This is the biggest remaining gap: one round of search misses rebuttals that use different vocabulary. *Effort: medium.*
2. **Review queue.** Claims flagged "Needs review" get a reviewer decision recorded as a new verdict version, with the reviewer's reasons. The rest of the system already produces the flags; nothing closes the loop yet. *Effort: small.*
3. **Calibration tracker.** Store each `eval_gold` run and chart accuracy and Brier score per line-up on the dashboard, so model and prompt changes are judged on evidence. *Effort: small.*
4. **Earliest-attestation tracer.** For claims about texts (the Kybalion, the Emerald Tablets, "ancient" quotations), search the Internet Archive and HathiTrust for the earliest printed appearance. Provenance claims are often settled faster this way than any other. *Effort: medium.*
5. **Claim graph suggestions.** The model proposes "depends on" links between claims and you confirm them, so weak premises propagate across the whole archive rather than only the links typed by hand. *Effort: medium.*

6. **Ledger-driven search.** A weekly scout for every open anomaly, looking for new measurements on both sides, with results queued for review. *Effort: small, on top of the scout and n8n.*
7. **Turn skill findings into evidence.** When an analysis cites a source, offer it as a candidate on the claim card, assessed like any other. *Effort: small.*
8. **Horizon profiles for the sky engine.** Real horizon altitudes from elevation data, so rising azimuths at hill sites are exact rather than assumed flat. *Effort: medium.*
9. **Done in release 3.1:** a larger star catalogue (every star brighter than magnitude 5), used in deep time and selectable for recent dates.
   - **Gaia DR3 astrometry for the deep catalogue.** Gaia's proper motions and radial velocities would shrink many deep-time error bars; the brightest stars saturate Gaia, so Hipparcos stays for those. *Effort: small.*
   - **Paleoclimate constraints on Earth's flattening.** If published reconstructions of past dynamical ellipticity (from sediment cyclostratigraphy) tighten, add them as a third Earth model and narrow the deep-time spread. *Effort: research first.*
   - **National heritage registers.** Importers for registers with open data (Historic England, Ireland's SMR, France's Mérimée, Korea's heritage service), which list far more sites than Wikidata outside western Europe. *Effort: small each.*
   - **Orientation surveys from imagery.** Measure the axes of chambered tombs and alignments from open elevation data and aerial imagery, flagged as measured by the app, to fill the gap in published azimuths. *Effort: large.*

   - **More objects.** Museum open-access collections (the British Museum, the Smithsonian, Europeana) list far more artefacts than Wikidata, with find spots and materials; import them by subject. *Effort: medium.*
   - **Skill findings into the record.** When a dossier gives a measured azimuth, a dating or a reading the record lacks, offer it as an addition with its source, accepted by hand. *Effort: small.*

## Release 5: scale and reach

10. **Transcript ingestion.** Local Whisper transcription of episodes you have access to, with claims linked to timestamps. Only excerpts are stored, for copyright reasons.
11. **Postgres and pgvector,** once the archive passes a few thousand evidence chunks.
12. **n8n workflows:** nightly source verification, a weekly scout for flagged claims, and a digest of new evidence and retractions.
13. **Done in release 3:** the agent skills now use the API directly.
14. **Optional Bayesian view.** Explicit priors and likelihood ratios with a sensitivity slider, shown beside the verdict, never replacing it. Useful for seeing how strong evidence would need to be. Risky if presented as more precise than the evidence allows.
15. **Primary texts in their original languages.** Aligning Greek, Latin, Hebrew and Sumerian originals with translations, so mistranslation claims (such as Sitchin's) can be checked directly.
