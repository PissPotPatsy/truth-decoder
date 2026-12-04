# Truth-Decoder

Investigates esoteric and alternative claims, and the mainstream's answers to them, by the same rules. You paste a passage; it splits out each checkable claim, traces where it comes from, pulls evidence from independent researchers and their critics alike, has an advocate and a critic argue from that evidence only, and has a judge grade the claim on an 8-step scale with a calibrated confidence.

Release 3 puts alternative research at the front:
- **Evidence ranked by type, not venue.** A measurement in a self-published report outranks an opinion in a top journal. Tier 1 is replicated data and tier 6 is testimony; who produced it and where it appeared never cap the tier.
- **Both accounts on trial.** Eight contests pair an alternative claim with the mainstream claim that answers the same question, and both are graded on the same scale from the same evidence.
- **The anomaly ledger.** Observations the standard account struggles with, kept on file whatever happens to them, including three that overturned the consensus of their day.
- **The sky engine.** Star and Sun positions for any site and date from 1,000,000 BC to AD 4000, to test alignment claims at both the orthodox and the alternative date. Before 20,000 BC every star carries an error bar and every result says how far models of Earth's wobble disagree.
- **The atlas of sites and objects.** Every megalithic site the app knows (about 20,000, 135 researched in depth) and the ancient objects, tools, devices and texts that go with them (about 1,700, 68 researched with both readings), on one map. Each site opens straight into the sky engine, and the atlas keeps itself current as new records appear.
- **Search everything, research anything.** One search box covers the whole archive and the atlas; a subject page adds Wikipedia, Wikidata, papers, books, old texts and independent research, and saved subjects are re-checked for anything new.
- **Skills that work alongside it.** Nine agent skills read from the archive and file their findings back. Six form an archaeological research pipeline whose seven phases show on every site and object page, and the app redoes each skill's figures; the archive graph is published for 3D views, and the app has its own Constellation view.

The gold set holds 36 claims, 69 sources and 10 anomalies, checked against OpenAlex and Crossref. See [ROADMAP.md](ROADMAP.md) for what's next and [docs/RESEARCH.md](docs/RESEARCH.md) for the reasoning.

## Quick start (Windows, PowerShell)

You need Python 3.11+. You also need either API keys for Claude, GPT and/or Gemini, or [Ollama](https://ollama.com) for local models.

```powershell
cd truth-decoder\backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env

# Cloud: open .env and paste in the keys you have (ANTHROPIC_API_KEY, OPENAI_API_KEY, GEMINI_API_KEY)
# Local: pull one model per role instead
#   ollama pull qwen2.5:7b; ollama pull hermes3:8b; ollama pull gemma3:12b; ollama pull qwen2.5:14b; ollama pull nomic-embed-text

python -m scripts.seed_db
uvicorn app.main:create_app --factory --port 8765
```

Open http://127.0.0.1:8765, go to **Models**, and pick a line-up.

**Updating an existing install.** Start the app as usual. New gold claims, anomalies, evidence types and re-grades are added on start-up; your own evidence, analyses and model verdicts are kept.

## Choosing models

The **Models** screen sets a provider and model for each role. You can pick a ready-made line-up or set each role by hand. Changes take effect immediately and are saved to `backend/model_config.json`.

| Line-up | Splits claims | Advocate | Critic | Judge | Embeddings |
|---|---|---|---|---|---|
| Claude, GPT and Gemini together (recommended) | Claude Haiku 4.5 | GPT-6 Sol | Gemini 3.8 Flash | Claude Opus 5.5 | OpenAI text-embedding-3-small |
| Claude only | Claude Haiku 4.5 | Claude Sonnet 5.5 | Claude Sonnet 5.5 | Claude Opus 5.5 | unchanged |
| GPT only | GPT-6 Luna | GPT-6 Sol | GPT-6 Sol | GPT-6 Sol | OpenAI text-embedding-3-small |
| Gemini only | Gemini 3.5 Flash-Lite | Gemini 3.8 Flash | Gemini 3.8 Flash | Gemini 3.8 Flash | gemini-embedding-001 |
| Local models | qwen2.5:7b | hermes3:8b | gemma3:12b | qwen2.5:14b | nomic-embed-text |

- **Why mix vendors.** The design depends on the advocate and critic not sharing blind spots. Putting them on different vendors is the strongest way to get that. The Models screen warns you when the advocate and critic share a model family.
- **Keys.** Put keys in `backend/.env`. They're re-read whenever you open the Models screen, so you don't need to restart. Keys are never written anywhere else, and the screen only shows whether each one was found.
- **Privacy and cost.** Claim text and evidence summaries go to the providers you choose. Each new claim takes three model calls (advocate, critic, judge), and a full `eval_gold` run takes about 80. Anthropic has no embedding API, so "Claude only" keeps your current embedding provider.
- **Model names.** These defaults were current in October 2026. If a provider retires a model, you'll get a clear "doesn't recognise the model" message; type the new name into the role's box and save.

### Try it without models

Set `TD_LLM_MODE=fake` in `backend/.env`. Everything runs offline, and the UI says so. Re-run verdicts in this mode come from a tier heuristic, not reasoning, so use it only to check the plumbing.

### Desktop app

With the virtual environment created as above:

```powershell
cd truth-decoder\electron
npm install
npm start
```

The shell starts the backend from `backend\.venv`, waits for it, and opens the UI. Set `TD_PYTHON` to point at a different Python, or `TD_SPAWN_BACKEND=0` if you run the backend yourself.

## Using it

- **Home.** The method, the contests between alternative and mainstream accounts, the anomaly ledger, and the spread of verdicts.
- **Dashboard.** The "sky of claims" shows every claim as a star, grouped by topic around the circle; the nearer the centre, the stronger its evidence. Hollow stars are mainstream accounts, dashed lines join rival accounts, and gold lines join claims that depend on each other. Beside it: verdict counts, the ledger, flagged claims, evidence by tier, and source checks. **Head to head** below lists every contest.
- **Claims.** The rail lists claims by cluster, alternative accounts first. Each claim card has an astrolabe dial for the grade and confidence, the reasons with clickable citations, evidence for and against labelled by tier and type, the rival account, anomalies that bear on it, analyses filed by skills, dependencies, and the verdict history. "Re-run verdict" saves a new version; the hand-graded version 0 is kept.
- **Decode a passage** (top of Claims). Claims that match one on file reuse its verdict; new ones are graded against what retrieval finds, or marked "No evidence yet".
- **Anomalies.** The ledger: each entry has the observation, why it challenges the standard account, every explanation on offer from both sides, what would settle it, linked claims and sources, and a status (open, disputed observation, partly explained, explained, overturned the consensus) with its history. Log new anomalies and record changes of status here.
- **Sky.** The sky engine (see below), with a precession wheel showing the pole's 26,000-year circle and the constellation behind the equinox Sun in each era. Find any site in the gazetteer to compute its sky.
- **Search** (the box at the top of every page). Claims, anomalies, sites, objects, sources, evidence, skill analyses, the lexicon and saved subjects at once; "Research as a subject" adds outside sources (see below).
- **Atlas.** Sites and objects (see below): a map and list, switchable between sites, objects or both, with filters by kind, country, status and orientation. Each site page has both datings, its published orientations and what they faced at each date; each object page has where it was found, where it is held, what it is made of, and the mainstream and alternative readings of what it is. Every record shows its research pipeline.
- **Constellation.** The archive graph in 3D. Size is weight, particles flow along dependencies, and a red aura marks a threat level above 7 set by the esoteric-truth-decoder skill. Sound (a quiet 432 Hz drone) is off until you switch it on.
- **Coincidences.** Tests whether numbers "encode" constants, including the precessional numbers 72, 108, 432, 2,160 and 25,920, beyond what chance produces.
- **Lexicon, Skills, Models.** Esoteric terms beside their modern counterparts; the nine agent skills and a place to paste their output; and the model line-up.

## Evidence

- **Tiers rank the kind of evidence.** 1 replicated data, 2 measurement (scans, dating, excavation, experiments, field observation), 3 analysis (reviews, meta-analyses, archival studies), 4 primary text, 5 argument (interpretation without new data, from any side), 6 testimony or unreleased data. The source's kind (peer-reviewed paper, self-published report, book) is shown but never caps the tier. A retracted source drops to tier 6.
- **Gather evidence (on each claim card).**
  - *Search papers and books:* a model writes queries for the claim, against it, and for the independent researchers' own work. Papers come from OpenAlex (or Crossref); books, including self-published ones, from Open Library.
  - *Check published fact-checks* (needs `GOOGLE_FACTCHECK_API_KEY`) and *Who cites this?* (the sentences later papers use when citing a source).
  - *Filing:* assess a result, edit the stance, evidence type and summary, then add it. Nothing is filed without you. You can also add a source by hand.
- **Source checks (dashboard).** Every DOI is checked against OpenAlex and Crossref for the right title and year, retractions and missing DOIs. From the command line: `python -m scripts.verify_sources`.
- **Jury (Models screen).** Several judges grade independently; a split jury lowers confidence and flags the claim.
- **Dossiers.** Markdown with numbered references and the rival account, for one claim or the whole archive.

## The sky engine

Each star starts from SIMBAD's J2000 position, proper motion, parallax and radial velocity, is carried to the date with its own space motion, then precessed with the long-term model of Vondrák, Capitaine and Wallace (2011) through the ERFA library. Constellations use the IAU boundaries; refraction uses Bennett's and Saemundsson's formulas. It gives rising azimuths, meridian altitudes, the Sun at the equinoxes and solstices, the years a star stood at a claimed angle, and a look-elsewhere check: how often some bright star fits the same direction by chance.

```powershell
python -m scripts.sky sky --site giza --year -2559                      # 2560 BC (years are astronomical)
python -m scripts.sky when --star Alnitak --site giza --altitude 45 --side south
python -m scripts.sky matches --site giza --year -2559 --altitude 45 --side south
python -m scripts.sky sky --site giza --year -499999                    # 500,000 BC, with error bars
```

### Deep time

Before 20,000 BC the engine switches to a larger catalogue and a different model of Earth's wobble, and says how sure it is:
- **Stars:** 2,742 Hipparcos stars (XHIP, Anderson and Francis 2012) that were brighter than magnitude 5 now or at any time in the last million years. The engine shows a star's magnitude at the date, which can differ a lot from today's: Arcturus was magnitude 3.7 in 500,000 BC, Aldebaran -0.2.
- **Error bars:** each star is re-run 200 times with its parallax, proper motion and radial velocity drawn from their measured errors; ± is the radius that holds 90% of the runs. In 500,000 BC the median is 0.3°, and 52 of the 534 stars brighter than magnitude 4 are uncertain by more than 2° (Sirius ±1.6°, Aldebaran ±2.6°). Stars without a measured radial velocity, with a poor distance, or in a short-lived supergiant phase are flagged.
- **Earth's wobble:** Laskar's La2004 and La2010 solutions before 25,000 BC, Vondrák et al. (2011) after 15,000 BC, blended between. Every result reports the spread between published models. It reaches 2° by 100,000 BC and 8° by 198,000 BC. Beyond that one effect can't be measured at all (how Earth's flattening changed through the ice ages), so the engine reports Laskar's own spread (0.8° at 500,000 BC) beside a stress test (up to 50° at 500,000 BC, 200° at 1,000,000 BC). Treat any alignment that old as tentative.
- **Look-elsewhere checks** in deep time count only stars brighter than magnitude 4 at the date, over ±26,000 years.

Choose the catalogue with the Stars menu, or `catalogue` (`classic`, `full`) in the API. `scripts/build_deep_catalogue.py --download` rebuilds the star file from VizieR.

The Great Pyramid shaft anomaly carries a live check: the four shafts fit Alnitak, Sirius, Thuban and Kochab between about 2500 and 2340 BC, and some bright star sits in all four directions at once in only 2.7% of centuries from 13,000 BC to AD 2000.

## The atlas: sites and objects

No hand-made list can hold every megalith: there are tens of thousands, and new ones are found every year. So the app keeps a gazetteer that merges every source it can reach and keeps itself current.

- **The researched list (135 sites).** The major megalithic and monumental sites across Europe, the Mediterranean, the Near East, Africa, Asia, the Pacific and the Americas. Each has its mainstream date with its basis and source, published alternative dates with who proposed them (Schoch, Bauval and Hancock, Natawidjaja, Posnansky, Kimura and others, retractions noted), and published orientation measurements with their sources. The research files are in `backend/seed/sites/research/`; gaps are left empty rather than guessed.
- **Wikidata (19,945 records).** Every item that is an instance of a megalith class (dolmens, menhirs, stone circles, passage tombs, nuraghi, cairns, ship settings and more) with coordinates, CC0. Coverage is strongest in Europe and thin elsewhere, which is why the next two sources matter.
- **OpenStreetMap.** Every feature tagged as a megalith, imported on the first refresh (ODbL; credit "© OpenStreetMap contributors"). The Overpass servers were unavailable when this release was built, so no OpenStreetMap snapshot ships with it.
- **Anything new.** Import a CSV, GeoJSON, KML or JSON file (a survey, a LiDAR study, a list from a paper); add a site by hand; or let a skill file one. New reports are marked *Newly reported* until an independent source confirms them.

How it stays current:
- While the app runs, it re-imports Wikidata and OpenStreetMap every 7 days (`TD_SITES_REFRESH_DAYS`; 0 turns it off). Sites seen for the first time are marked new, and the **Added** filter shows them.
- Every import is matched against what's on file, first by identifier (Wikidata id, OpenStreetMap id) and then by name and distance. A refresh updates places instead of duplicating them, two records from the same database are never merged, and nothing is deleted when a source drops a record.
- **New research to check** lists recent papers, preprints and datasets whose titles mention megalithic monuments (OpenAlex), from academic and independent researchers alike, so you can add sites as they're published.
- **Every archaeological site, not only megaliths:** Wikidata holds about 325,000 archaeological sites with coordinates. Import them by country from the Sites page, or `python -m scripts.sites refresh wikidata --scope archaeological --country Q142`; OpenStreetMap takes an area.

**Objects, tools, devices and texts** sit in the same atlas, kept apart from sites (an object and a place never merge):
- **The researched list (68 objects).** Devices and mechanisms (the Antikythera mechanism, the Nebra sky disc, the Baghdad battery), contested finds (the Dendera reliefs, the Klerksdorp spheres, the Shroud of Turin, the Piri Reis map, the Voynich manuscript, the Ica stones and others), and tools and texts (the Ishango bone, the Phaistos disc, the Narmer palette, Predynastic stone vessels). Each has its mainstream date and reading with sources, the alternative readings with who proposed them, where and how it was found, where it is held, and a status: established, reading contested, date contested, authenticity contested, judged a forgery or judged natural. Objects are mapped where they were found when that is known.
- **Wikidata (1,649 objects).** Every archaeological artefact on Wikidata with an English Wikipedia article (inscriptions and runestones, codices and tablets, hoards, figurines, vessels, mummies and more), with where it was found, its collection and its material. Items Wikidata classes as out-of-place artefacts are marked "reading contested". It refreshes with the other sources (**Check Wikidata for objects** on the Atlas page).
- Add an object by hand or from a skill; it needs no find spot.

Each site works with the rest of the app:
- **Open in the sky engine** computes the sky for its latitude at its mainstream date; any site can be found from the Sky page.
- **What it faced:** for every published orientation, the Sun at the solstices and equinoxes, the Moon at its standstills and the bright stars rising or setting along the axis, at the mainstream date, at each alternative date and today. It also gives how often a randomly oriented axis would line up with some Sun or Moon direction at that latitude. Axes pointing north give the star nearest the pole at each date.
- Researched sites link to the claims and anomalies that name them.

```powershell
python -m scripts.sites stats
python -m scripts.sites refresh osm                       # import OpenStreetMap's megaliths now
python -m scripts.sites import-file survey.csv
python -m scripts.sites export sites.csv
```

## Search and subjects

- **Search** looks through claims, anomalies, sites, objects, sources, evidence, skill analyses, the lexicon and saved subjects at once. Every word must match, in any field; accents and case don't matter.
- **A subject page** (`#/subject/<anything>`, or "Research as a subject" from a search, a site or an object) puts what the archive holds beside what outside sources hold: Wikipedia's summary, Wikidata's facts, papers from OpenAlex (most relevant and most recent), books from Open Library, old texts from the Internet Archive (title matches and pre-1960 printings first) and independent deposits on Zenodo (title matches first). A source that fails says why and the rest still load. Results are kept for six hours.
- **Saved subjects** keep a snapshot. While the app runs, watched subjects are re-checked every 7 days (`TD_SUBJECTS_CHECK_DAYS`; 0 turns it off), or on demand, and anything not seen before (a paper, a book, a deposit, a site or object newly in the atlas) is marked **New**. A source that is down keeps what it held last time.
- No email address is sent anywhere unless you set `TD_CONTACT_EMAIL` (OpenAlex's polite pool). Set `OPENALEX_API_KEY` for a budget of your own; without one, OpenAlex shares a daily budget across your network.

## Skills

Nine agent skills in `skills/` (SKILL.md format, for Claude and Gemini CLI) work alongside the app. Install them with `skills/install.ps1` or `skills/install.sh`, or save them from the cards in Claude.

| Skill | Reads | Files back |
|---|---|---|
| esoteric-truth-decoder | `GET /api/claims/{id}/brief.json` | Report and graph; the graph joins the Constellation |
| archaeoastronomy-verifier | the sky engine, claim and site briefs | Report and alignments, recomputed by the app at both dates |
| memetic-epidemiologist | claim briefs | The four-section report |
| archaeological-intelligence-orchestrator | site briefs, search, outside sources, the sky engine | A seven-phase dossier; the app checks which phases it covers, reruns each specialist's check and the sky engine, and shows both scorecards |
| geological-weathering-evaluator | site briefs | Dissolution mass balance, diffusion depths and Vp profiles, recomputed |
| megalithic-engineering-calculator | site briefs | Blocks: force, crew, ground pressure and tool wear, recomputed |
| anomalous-archaeometry-analyzer | site and object briefs | Metrology, materials and the three-hypothesis matrix, checked |
| universal-symbol-tracer | search, the atlas, briefs | A dated symbol catalogue, each place linked to the atlas |
| webgl-state-machine-architect | `GET /api/graph.json` | Nothing |

**The research pipeline.** Every site and object page shows the orchestrator's seven phases: 1 geology (geological-weathering-evaluator), 2 engineering (megalithic-engineering-calculator), 3 materials and metrology (anomalous-archaeometry-analyzer), 4 the sky (archaeoastronomy-verifier), 5 symbols (universal-symbol-tracer), 6 textual parity and 7 the dual-paradigm synthesis (the orchestrator). Each phase has a request ready to copy into Claude or Gemini; the skill reads the record's brief (`GET /api/sites/{id}/brief.json`) and files back with `site_id`, and the phase shows as filed. A dossier covers several phases at once. The app redoes each skill's figures with the constants the skill itself states and shows them beside the skill's own, flagging any figure more than 25% off.

Analyses sit beside a claim or record as context; they never change a verdict, which only evidence can do. Agents on the same computer call the API directly; from a hosted chat, paste the skill's output into the **Skills** page. Contracts are in `docs/contracts/`. The coincidence test also runs from the command line: `node tools/coincidence-cli.js --numbers "Base side = 230.33, Height = 146.6" --targets both`.

## How a verdict is made

1. **Extract** (`pipeline/extract.py`). The model splits text into atomic claims and types each one: historical event, text and authorship, claim about the world, experience report, or metaphysical. Each new claim is matched against existing claims by embedding similarity.
2. **Trace** (`pipeline/trace.py`). This step finds the source each claim derives from and its dependencies. **Kill-switch:** if a claim derives from a source with fabricated provenance (for example the Doreal "Emerald Tablets"), it is graded `fabricated_provenance` without calling any model.
3. **Retrieve** (`pipeline/retrieve.py`). It takes the claim's own evidence, plus up to k items from each of the advocate, counter, primary and neutral layers, so the larger advocate corpus can't crowd out the critics. Evidence gathered for other claims arrives as "unassessed"; the judge must state how it bears on this claim.
4. **Adjudicate** (`pipeline/adjudicate.py`).
   - The advocate and critic models argue using only the retrieved evidence IDs. The judge then grades.
   - The validators reject any sentence without a citation, any ID that wasn't retrieved, any quote that doesn't appear in the evidence, and any metaphysical claim given a real grade. Failures get one retry with the errors spelled out; if they still fail, the verdict goes to review.
   - **Dependency propagation:** a claim can't be stronger than its weakest premise. Pillar 43 is capped because the Younger Dryas impact it depends on is contradicted.
   - **Confidence** comes from a rubric based on evidence tiers, opposing strong evidence and unverified details. The judge can nudge it by at most ±0.15.
   - **Review flags** are raised when confidence is below 0.6, or when the advocate and critic both cite tier 1-2 evidence (a sign that specialists genuinely disagree).

Metaphysical claims are recorded as `untestable` and never graded.

## Checking your models against the gold set

```powershell
python -m scripts.eval_gold --out report.json              # uses the line-up saved in Models
python -m scripts.eval_gold --preset mixed --out mixed.json # or test a line-up without switching to it
```

This runs every gold claim through the pipeline on a throwaway in-memory database and reports exact-grade accuracy, near misses (one step off), and the Brier score of the confidence. The offline heuristic scores 0.61 exact and 0.86 exact-or-near, so your model line-up should beat that. Re-run it whenever you change models or prompts. Comparing `--preset local`, `claude`, `gpt`, `gemini` and `mixed` is the quickest way to see which line-up grades best.

## Tests

```powershell
python -m pytest
```

There are 165 Python tests (`python -m pytest`) and 9 Node tests (`node --test frontend/tests/*.test.js`). They cover gold-set integrity, evidence types, rival accounts, the anomaly ledger, the gold-set sync, the sky engine against published values (Polaris's declination, Thuban's closest approach to the pole, the equinox's entry into Pisces and Aquarius, Laskar's solution against ERFA near the present, deep-time magnitudes and error bars), skill filing and the graph contract, the site gazetteer (merging without duplicates, refreshes, file imports, what an axis faced), grade propagation, citation and quote validation, the confidence rubric, retrieval, the API, and each cloud provider's request format (mocked, so no keys or network are needed).

## Calling it from n8n

Every pipeline level is a plain HTTP endpoint, so an n8n HTTP Request node can call any of them:

| Endpoint | Does |
|---|---|
| `POST /api/decode` `{"text": "...", "rerun": false}` | Extract and grade in one call |
| `POST /api/extract` `{"text": "..."}` | Level 1 only |
| `POST /api/trace/{claim_id}` | Level 2 |
| `POST /api/retrieve/{claim_id}` | Level 3 |
| `POST /api/adjudicate/{claim_id}` | Level 4 (saves a new verdict version) |
| `GET /api/claims`, `GET /api/claims/{id}` | Read claims, evidence, verdicts |
| `GET /api/graph/{id}` | Dependency and provenance graph |
| `GET /api/lexicon` | Lexicon entries |
| `GET /api/models`, `PUT /api/models` `{"preset": "mixed"}` | Read or change the model line-up |
| `GET /api/anomalies`, `POST /api/anomalies`, `PATCH /api/anomalies/{id}` | The anomaly ledger |
| `POST /api/sky/compute`, `/when`, `/matches`, `/alignment`; `GET /api/sky/precession` | The sky engine |
| `GET /api/sites`, `/api/sites/points`, `/api/sites/facets`, `/api/sites/{id}`, `/api/sites/{id}/orientation`, `/api/sites/leads`, `/api/sites/export.csv` | The site gazetteer |
| `POST /api/sites`, `/api/sites/{id}/additions`, `/api/sites/import`, `/api/sites/import/file` | Add sites, measurements and datings; run imports |
| `GET /api/search?q=`, `GET /api/subject/outside?q=&qid=` | Search everything; gather outside sources on a subject |
| `GET /api/subjects`, `POST /api/subjects`, `PATCH`/`DELETE /api/subjects/{id}`, `POST /api/subjects/{id}/check` | Saved subjects and their re-checks |
| `GET /api/claims/{id}/brief.json`, `GET /api/sites/{id}/brief.json`, `POST /api/analyses`, `GET /api/graph.json` | Working with agent skills |

## Project layout

```
backend/
  app/            config, models, grades, seeding, FastAPI app
  app/providers.py   Ollama, Claude, GPT and Gemini clients, line-ups, routing
  app/pipeline/   extract, trace, retrieve, adjudicate, validate, confidence, prompts
  app/sky.py      the sky engine;  app/deeptime.py  Earth's wobble in deep time;  app/starcat.py  star catalogues and error bars
  app/sites.py    the site gazetteer;  app/site_sources.py  Wikidata, OpenStreetMap, files and new research
  app/anomalies.py  the ledger;  app/skills.py  skill briefs, analyses, the research pipeline, graph
  app/skill_checks.py  the app's own figures for the five archaeology skills
  app/search.py   search across everything, saved subjects;  app/subject_sources.py  Wikipedia, Wikidata, OpenAlex, Open Library, Internet Archive, Zenodo
  seed/           gold_set.json (claims, sources, evidence, edges, lexicon, anomalies), stars.json, IAU boundaries
  seed/deep/      Laskar's solutions (IMCCE) and stars_deep.json (XHIP)
  seed/sites/     the researched sites and objects (research/), the Wikidata megalith and artefact snapshots
  scripts/        seed_db.py, eval_gold.py, verify_sources.py, sky.py, sites.py, build_deep_catalogue.py, build_site_seed.py
  tests/
frontend/         index.html, styles.css, app.js, coincidence.js, constellation.js, world.js, vendor/three (no build step)
electron/         desktop shell
skills/           the nine agent skills and their installers
tools/            coincidence-cli.js, build_world_outline.py (the Sites map outline, from Natural Earth)
docs/             research notes, decision records, contracts
```

## Design

The interface borrows from Renaissance astronomical and alchemical manuscripts.

- **Brand mark:** John Dee's Monas Hieroglyphica (1564).
- **Verdict colours:** historical pigments, from caput mortuum and cinnabar for weak claims to verdigris for established ones, with silver for untestable.
- **Type:** Cormorant Garamond for headings and Archivo for interface text.
- **Animations:** the landing seal draws itself, the dashboard's constellations draw in, the dial's pointer sweeps to the verdict, and a slow starfield turns behind everything.
- **Themes and motion settings:** it follows your system's light or dark setting. All motion stops when your system asks for reduced motion, and the starfield pauses when the window is hidden.

## Current limits

- **The gold set still needs some checking.** 13 sources are marked "Detail to verify"; most are books, press quotes or pages that OpenAlex doesn't index, plus the two shaft sources added in this release. The shaft angles are as commonly cited and should be checked against a survey. JRE episode numbers come from the original spec and are unverified.
- **Skill analyses aren't graded.** They're kept as context. Evidence a skill turns up moves a verdict only once it's filed as evidence.
- **Deep time is uncertain, and the engine says so.** Before about 200,000 BC no one can measure how Earth's flattening changed, so the sky could be turned by anything from under a degree to tens of degrees. Star positions are better known than Earth's orientation at those dates.
- **The recent-era catalogue has 35 bright stars.** Enough for most alignment claims; choose "Every star brighter than magnitude 5" for a full check, or add stars to `seed/stars.json` (SIMBAD values).
- **The gazetteer is as complete as its sources.** Wikidata records megaliths well in Europe and sparsely in Africa, Asia and the Americas; OpenStreetMap and national heritage registers fill some of the gap. Import a register or survey as a file to add it. Orientation measurements exist for only a few dozen sites, and some researched entries rest on secondary sources; each entry says where its figures come from.
- **Wikidata's object records are as good as Wikidata.** Its artefact classes are broad, so a few entries are medieval or later, and a few dates are wrong at source (the Cyrus Cylinder is recorded as AD 539, not 539 BC). The researched objects take precedence wherever both exist.
- **Outside sources can refuse.** Wikipedia and OpenAlex sometimes turn away requests from shared or cloud networks; the subject page then says so and shows the rest. On a home connection they normally answer.
- **Skill figures are recomputed, not verified.** The app redoes the arithmetic with the inputs a skill gives; it can't check the inputs themselves (a block's mass, a measured runout) beyond flagging uncalibrated instruments and unprovenanced finds.
- **Local use only.** The API has no login. Keep it on 127.0.0.1, as the default and the desktop app do. Other local apps can read (GET) from the origins in `TD_CORS_ORIGINS`, but can't write.
- **Storage.** SQLite with embeddings stored as JSON. Move to Postgres + pgvector (`TD_DATABASE_URL`) when you ingest at scale.
