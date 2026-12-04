<div align="center">

<img src="docs/media/home.png" alt="Truth-Decoder home page: a gold seal of Dee's Monas Hieroglyphica beside the headline 'Put the hidden history and the official story on the same scale'" width="100%">

# Truth-Decoder

**Put the hidden history and the official story on the same scale.**

A desktop research app for esoteric and alternative claims, and the mainstream's answers to them, graded by the same rules.
It holds a claim archive, an anomaly ledger, a sky engine from 1,000,000 BC to AD 4000, an atlas of 20,000 megalithic sites and 1,700 ancient objects, a search across all of it, and a research pipeline that Claude or Gemini skills file into.

[What it does](#what-it-does) · [Quick start](#quick-start) · [Reference](#reference) · [Limits](#current-limits)

</div>

---

## What it does

You paste a passage. Truth-Decoder splits out each checkable claim, traces where it comes from, pulls evidence from independent researchers and their critics alike, has an advocate and a critic argue from that evidence only, and has a judge grade the claim on an 8-step scale with a calibrated confidence. Authority counts for nothing; only what the evidence shows counts.

- **Evidence ranked by type, not venue.** A measurement in a self-published report outranks an opinion in a top journal. Tier 1 is replicated data and tier 6 is testimony.
- **Both accounts on trial.** Each alternative claim is paired with the mainstream claim that answers the same question, and both are graded on the same scale from the same evidence.
- **Everything stays on file.** Anomalies are kept whatever happens to them, sites and objects are never deleted when a source drops them, and every verdict version is kept.

### The sky of claims

Every claim is a star, grouped by topic around the circle. The nearer the centre, the stronger its evidence; hollow stars are mainstream accounts, and dashed lines join rival accounts.

<img src="docs/media/dashboard.png" alt="The dashboard: claims drawn as stars in a circular chart, with verdict counts and the anomaly ledger beside it" width="100%">

### A claim and its rival

Each claim card has an astrolabe dial for the grade and confidence, the reasons with citations, evidence for and against labelled by tier and type, the rival account graded by the same rules, the anomalies that bear on it, and the verdict history.

<img src="docs/media/claim.png" alt="A claim card: 'Rainfall erosion on the Great Sphinx enclosure shows the monument was carved before about 5000 BC', graded Contested on a dial" width="100%">

### The anomaly ledger

Observations the standard account struggles with, each with every explanation on offer from both sides, what would settle it, and a status history. Some carry a live computed check: here the Great Pyramid's four shafts are tested against the sky at 2560 BC and 10,500 BC.

<img src="docs/media/anomaly.png" alt="The anomaly entry for the Great Pyramid's shafts, with standard and alternative explanations and a table of computed star altitudes" width="100%">

### The sky engine: 1,000,000 BC to AD 4000

Star and Sun positions for any site and date, to test an alignment claim at both the mainstream and the alternative date. Scrub through the Great Year and the pole walks its 26,000-year circle. Before 20,000 BC every star carries an error bar, and every result says how far models of Earth's wobble disagree.

<img src="docs/media/sky.gif" alt="Scrubbing the Great Year slider: the celestial pole moves around its precession circle past Polaris, Thuban and Vega" width="100%">

<details><summary>The full sky engine page</summary>

<img src="docs/media/sky.png" alt="The sky engine: site, year and catalogue controls, the precession wheel, and the Sun at the equinoxes and solstices for 2560 BC at Giza" width="100%">

</details>

### The atlas of sites and objects

Every megalithic site the app knows (20,079 at this release, 135 researched in depth with both datings and published orientations) and the ancient objects, tools, devices and texts that go with them (1,629, 68 researched with both readings). It merges its own research, Wikidata and OpenStreetMap, keeps itself current as new records appear, and never loses what is already on file.

<img src="docs/media/atlas.gif" alt="Zooming into Europe on the atlas map, switching from sites to objects, searching for Antikythera and opening the Antikythera mechanism's record" width="100%">

<img src="docs/media/atlas.png" alt="The atlas: counts of sites, objects, researched records and contested records, filters, and a world map dense with sites across Europe" width="100%">

Each object page gives where and how it was found, where it is held, what it is made of, its mainstream date and reading with sources, and the alternative readings with who proposed them.

<img src="docs/media/object.png" alt="The Antikythera mechanism's record: found off Antikythera in 1901, held at the National Archaeological Museum in Athens, with the mainstream reading and an alternative reading side by side" width="100%">

### Search everything, research anything

One search box at the top of every page covers claims, anomalies, sites, objects, sources, evidence, skill analyses, the lexicon and saved subjects. **Research as a subject** adds what outside sources hold: Wikipedia, Wikidata, papers from OpenAlex, books from Open Library, old texts from the Internet Archive and independent research on Zenodo. Saved subjects are re-checked every week, and anything new is marked **New**.

<img src="docs/media/search.gif" alt="Typing 'antikythera mechanism' into the header search, opening it as a subject, and scrolling through Wikipedia, Wikidata facts, papers and books" width="100%">

<details><summary>Search results and a subject page</summary>

<img src="docs/media/search.png" alt="Search results for 'gobekli' grouped into sites, objects, claims and anomalies" width="100%">

<img src="docs/media/subject.png" alt="The subject page for the Antikythera mechanism: Wikipedia's summary, Wikidata facts and a list of papers" width="100%">

</details>

### The research pipeline

Every site and object page shows the seven phases of the archaeological-intelligence-orchestrator skill: geology, engineering, materials and metrology, the sky, symbols, textual parity and a dual-paradigm synthesis. Each phase names its skill, says whether it has been filed, and has a request ready to copy into Claude or Gemini. The skill reads the record's brief and files back; the app then redoes the skill's own figures and shows them beside the skill's, flagging any more than 25% off.

<img src="docs/media/pipeline.gif" alt="On the Great Pyramid's page: jumping to the research pipeline, opening the filed dossier, and scrolling through the app's recomputed checks" width="100%">

<img src="docs/media/pipeline.png" alt="The seven research phases for the Great Pyramid of Giza, each with its skill, its status and a Copy the request button" width="100%">

<details><summary>What the app checks in a filed dossier</summary>

The example dossier below was filed to show the checks; its figures are sample inputs, not research findings.

<img src="docs/media/dossier-checks.png" alt="A filed dossier: the seven phases covered, the recomputed dissolution mass balance, block-moving forces and crews with an out-of-range figure flagged, the sky engine's shaft check, and both scorecards" width="80%">

</details>

### Skills that work alongside it

Nine agent skills in `skills/`, for Claude and Gemini CLI, read from the archive through its API and file their findings back beside a claim, an anomaly or an atlas record. An analysis is kept as context; it never changes a verdict, which only evidence can do.

<img src="docs/media/skills.png" alt="The Skills page listing the agent skills, what each reads and what it files back" width="100%">

### The constellation, and the coincidence test

The whole archive as a 3D graph: size is weight, particles flow along dependencies, and rival accounts are linked. The coincidence test checks whether a set of measurements "encodes" constants such as pi, phi or the precessional numbers beyond what chance produces.

<img src="docs/media/constellation.gif" alt="The constellation view: the archive's claims and anomalies as glowing nodes in 3D, turning slowly" width="100%">

<details><summary>The coincidence test</summary>

<img src="docs/media/coincidence.png" alt="The coincidence test run on the Great Pyramid's measurements, with matches and how often random sets match as well" width="100%">

</details>

### On a phone

The interface works down to phone widths.

<img src="docs/media/mobile.png" alt="Three phone screens: the atlas set to objects, the Antikythera mechanism's record, and a claim card" width="100%">

> Screenshots were taken in offline test mode (`TD_LLM_MODE=fake`), which the banner at top right says. With models connected, verdicts come from your chosen line-up.

---

## Quick start

You need **Python 3.11 or newer**. To grade new claims you also need API keys for Claude, GPT and/or Gemini, or [Ollama](https://ollama.com) for local models; everything else (the archive, the sky engine, the atlas, search) works without them.

### Windows (PowerShell)

```powershell
git clone https://github.com/PissPotPatsy/truth-decoder.git
cd truth-decoder\backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env

python -m scripts.seed_db
uvicorn app.main:create_app --factory --port 8765
```

### macOS and Linux

```bash
git clone https://github.com/PissPotPatsy/truth-decoder.git
cd truth-decoder/backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env

python -m scripts.seed_db
uvicorn app.main:create_app --factory --port 8765
```

Open **http://127.0.0.1:8765**, go to **Models**, and pick a line-up. For cloud models, paste the keys you have into `backend/.env` (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY`). For local models, pull one per role:

```bash
ollama pull qwen2.5:7b; ollama pull hermes3:8b; ollama pull gemma3:12b; ollama pull qwen2.5:14b; ollama pull nomic-embed-text
```

The first start loads the atlas in the background (about 21,700 records); the curated sites appear at once and the rest within a minute.

**Try it without models.** Set `TD_LLM_MODE=fake` in `backend/.env`. Everything runs offline and the interface says so. Re-run verdicts in this mode come from a tier heuristic, not reasoning, so use it only to look around.

**Updating an existing install.** Start the app as usual. New gold claims, anomalies, evidence types and re-grades are added on start-up; your own evidence, analyses and model verdicts are kept.

### Desktop app

With the virtual environment created as above:

```bash
cd truth-decoder/electron
npm install
npm start
```

The shell starts the backend from `backend/.venv`, waits for it, and opens the interface. Set `TD_PYTHON` to point at a different Python, or `TD_SPAWN_BACKEND=0` if you run the backend yourself.

### Installing the skills

```bash
bash skills/install.sh          # macOS and Linux
powershell skills/install.ps1   # Windows
```

They copy the nine skills into Claude Code's and Gemini CLI's skill folders (`~/.claude/skills` and `~/.gemini/skills`). In the Claude app you can also add them from each skill's SKILL.md.

### Settings

All settings live in `backend/.env` (see `.env.example`). The ones you are most likely to change:

| Setting | Default | Does |
|---|---|---|
| `TD_LLM_MODE` | `live` | `fake` runs offline with no models |
| `OPENALEX_API_KEY` | empty | Your own OpenAlex budget for paper searches |
| `TD_CONTACT_EMAIL` | empty | Sent only to OpenAlex and Crossref if set; otherwise no address is sent anywhere |
| `TD_SITES_REFRESH_DAYS` | `7` | How often the atlas re-imports Wikidata and OpenStreetMap; `0` turns it off |
| `TD_SITES_SOURCES` | `wikidata,osm,wikidata_objects` | Which sources the refresh uses |
| `TD_SUBJECTS_CHECK_DAYS` | `7` | How often watched subjects are re-checked; `0` turns it off |
| `TD_DATABASE_URL` | `sqlite:///./truth_decoder.db` | Where the archive is stored |

---

## Reference

### Choosing models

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

#### Try it without models

Set `TD_LLM_MODE=fake` in `backend/.env`. Everything runs offline, and the UI says so. Re-run verdicts in this mode come from a tier heuristic, not reasoning, so use it only to check the plumbing.

#### Desktop app

With the virtual environment created as above:

```powershell
cd truth-decoder\electron
npm install
npm start
```

The shell starts the backend from `backend\.venv`, waits for it, and opens the UI. Set `TD_PYTHON` to point at a different Python, or `TD_SPAWN_BACKEND=0` if you run the backend yourself.

### Using it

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

### Evidence

- **Tiers rank the kind of evidence.** 1 replicated data, 2 measurement (scans, dating, excavation, experiments, field observation), 3 analysis (reviews, meta-analyses, archival studies), 4 primary text, 5 argument (interpretation without new data, from any side), 6 testimony or unreleased data. The source's kind (peer-reviewed paper, self-published report, book) is shown but never caps the tier. A retracted source drops to tier 6.
- **Gather evidence (on each claim card).**
  - *Search papers and books:* a model writes queries for the claim, against it, and for the independent researchers' own work. Papers come from OpenAlex (or Crossref); books, including self-published ones, from Open Library.
  - *Check published fact-checks* (needs `GOOGLE_FACTCHECK_API_KEY`) and *Who cites this?* (the sentences later papers use when citing a source).
  - *Filing:* assess a result, edit the stance, evidence type and summary, then add it. Nothing is filed without you. You can also add a source by hand.
- **Source checks (dashboard).** Every DOI is checked against OpenAlex and Crossref for the right title and year, retractions and missing DOIs. From the command line: `python -m scripts.verify_sources`.
- **Jury (Models screen).** Several judges grade independently; a split jury lowers confidence and flags the claim.
- **Dossiers.** Markdown with numbered references and the rival account, for one claim or the whole archive.

### The sky engine

Each star starts from SIMBAD's J2000 position, proper motion, parallax and radial velocity, is carried to the date with its own space motion, then precessed with the long-term model of Vondrák, Capitaine and Wallace (2011) through the ERFA library. Constellations use the IAU boundaries; refraction uses Bennett's and Saemundsson's formulas. It gives rising azimuths, meridian altitudes, the Sun at the equinoxes and solstices, the years a star stood at a claimed angle, and a look-elsewhere check: how often some bright star fits the same direction by chance.

```powershell
python -m scripts.sky sky --site giza --year -2559                      # 2560 BC (years are astronomical)
python -m scripts.sky when --star Alnitak --site giza --altitude 45 --side south
python -m scripts.sky matches --site giza --year -2559 --altitude 45 --side south
python -m scripts.sky sky --site giza --year -499999                    # 500,000 BC, with error bars
```

#### Deep time

Before 20,000 BC the engine switches to a larger catalogue and a different model of Earth's wobble, and says how sure it is:
- **Stars:** 2,742 Hipparcos stars (XHIP, Anderson and Francis 2012) that were brighter than magnitude 5 now or at any time in the last million years. The engine shows a star's magnitude at the date, which can differ a lot from today's: Arcturus was magnitude 3.7 in 500,000 BC, Aldebaran -0.2.
- **Error bars:** each star is re-run 200 times with its parallax, proper motion and radial velocity drawn from their measured errors; ± is the radius that holds 90% of the runs. In 500,000 BC the median is 0.3°, and 52 of the 534 stars brighter than magnitude 4 are uncertain by more than 2° (Sirius ±1.6°, Aldebaran ±2.6°). Stars without a measured radial velocity, with a poor distance, or in a short-lived supergiant phase are flagged.
- **Earth's wobble:** Laskar's La2004 and La2010 solutions before 25,000 BC, Vondrák et al. (2011) after 15,000 BC, blended between. Every result reports the spread between published models. It reaches 2° by 100,000 BC and 8° by 198,000 BC. Beyond that one effect can't be measured at all (how Earth's flattening changed through the ice ages), so the engine reports Laskar's own spread (0.8° at 500,000 BC) beside a stress test (up to 50° at 500,000 BC, 200° at 1,000,000 BC). Treat any alignment that old as tentative.
- **Look-elsewhere checks** in deep time count only stars brighter than magnitude 4 at the date, over ±26,000 years.

Choose the catalogue with the Stars menu, or `catalogue` (`classic`, `full`) in the API. `scripts/build_deep_catalogue.py --download` rebuilds the star file from VizieR.

The Great Pyramid shaft anomaly carries a live check: the four shafts fit Alnitak, Sirius, Thuban and Kochab between about 2500 and 2340 BC, and some bright star sits in all four directions at once in only 2.7% of centuries from 13,000 BC to AD 2000.

### The atlas: sites and objects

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

### Search and subjects

- **Search** looks through claims, anomalies, sites, objects, sources, evidence, skill analyses, the lexicon and saved subjects at once. Every word must match, in any field; accents and case don't matter.
- **A subject page** (`#/subject/<anything>`, or "Research as a subject" from a search, a site or an object) puts what the archive holds beside what outside sources hold: Wikipedia's summary, Wikidata's facts, papers from OpenAlex (most relevant and most recent), books from Open Library, old texts from the Internet Archive (title matches and pre-1960 printings first) and independent deposits on Zenodo (title matches first). A source that fails says why and the rest still load. Results are kept for six hours.
- **Saved subjects** keep a snapshot. While the app runs, watched subjects are re-checked every 7 days (`TD_SUBJECTS_CHECK_DAYS`; 0 turns it off), or on demand, and anything not seen before (a paper, a book, a deposit, a site or object newly in the atlas) is marked **New**. A source that is down keeps what it held last time.
- No email address is sent anywhere unless you set `TD_CONTACT_EMAIL` (OpenAlex's polite pool). Set `OPENALEX_API_KEY` for a budget of your own; without one, OpenAlex shares a daily budget across your network.

### Skills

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

### How a verdict is made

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

### Checking your models against the gold set

```powershell
python -m scripts.eval_gold --out report.json              # uses the line-up saved in Models
python -m scripts.eval_gold --preset mixed --out mixed.json # or test a line-up without switching to it
```

This runs every gold claim through the pipeline on a throwaway in-memory database and reports exact-grade accuracy, near misses (one step off), and the Brier score of the confidence. The offline heuristic scores 0.61 exact and 0.86 exact-or-near, so your model line-up should beat that. Re-run it whenever you change models or prompts. Comparing `--preset local`, `claude`, `gpt`, `gemini` and `mixed` is the quickest way to see which line-up grades best.

### Tests

```bash
cd backend && python -m pytest
node --test frontend/tests/*.test.js
```

There are 375 Python tests and 9 Node tests. They cover gold-set integrity, evidence types, rival accounts, the anomaly ledger, the sky engine against published values (Polaris's declination, Thuban's closest approach to the pole, the equinox's entry into Pisces and Aquarius, Laskar's solution against ERFA near the present, deep-time magnitudes and error bars), the atlas (merging without duplicates, refreshes, file imports, objects, what an axis faced), search and saved subjects, skill filing and the app's own checks of each archaeology skill, grade propagation, citation and quote validation, the confidence rubric, retrieval, the API, and each cloud provider's request format (mocked, so no keys or network are needed).

### API (and calling it from n8n)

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

### Project layout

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

### Design

The interface borrows from Renaissance astronomical and alchemical manuscripts.

- **Brand mark:** John Dee's Monas Hieroglyphica (1564).
- **Verdict colours:** historical pigments, from caput mortuum and cinnabar for weak claims to verdigris for established ones, with silver for untestable.
- **Type:** Cormorant Garamond for headings and Archivo for interface text.
- **Animations:** the landing seal draws itself, the dashboard's constellations draw in, the dial's pointer sweeps to the verdict, and a slow starfield turns behind everything.
- **Themes and motion settings:** it follows your system's light or dark setting. All motion stops when your system asks for reduced motion, and the starfield pauses when the window is hidden.

---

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

## Licence

The code is released under the [MIT License](LICENSE): anyone may use, change and share it, as long as they keep the copyright notice. The bundled data keeps its own terms: Wikidata records are CC0, OpenStreetMap data is ODbL (© OpenStreetMap contributors), Natural Earth outlines are public domain, and the star catalogues and Laskar solutions are credited in `docs/RESEARCH.md`.
