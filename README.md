<div align="center">

<img src="docs/media/home.png" alt="Truth-Decoder home page: a gold seal of Dee's Monas Hieroglyphica beside the headline 'Put the hidden history and the official story on the same scale'" width="100%">

# Truth-Decoder

**Put the hidden history and the official story on the same scale.**

A free, open-source research app for alternative and esoteric claims, and the mainstream's answers to them.<br>
Both sides are graded by the same rules, on the evidence alone. It runs on your own computer.

[Why it's different](#why-its-different) · [What's inside](#whats-inside) · [Tour](#a-tour) · [What's new](#whats-new-in-35) · [Quick start](#quick-start) · [Reference](docs/REFERENCE.md)

</div>

---

Was the Sphinx carved thousands of years before the pharaohs? Did a comet end the last ice age? Is the Smithsonian hiding giants? Most places either wave these questions away or swallow them whole. Truth-Decoder does neither. It puts each claim beside its rival, lays out the best evidence for both, and shows exactly why each got the grade it did.

<img src="docs/media/dashboard.png" alt="The dashboard: 51 claims drawn as stars in a circular chart, grouped by topic, with verdict counts and the anomaly ledger beside it" width="100%">

<p align="center"><em>The sky of claims. Every star is a claim, and the nearer the centre, the stronger its evidence. Hollow stars are mainstream accounts; dashed lines join rivals.</em></p>

## Why it's different

- **The official story goes on trial too.** Where a mainstream claim answers the same question, it is graded on the same scale from the same evidence. Being orthodox earns no credit, and being unorthodox costs none.
- **Both sides are heard at their best.** Each alternative claim carries its proponents' own published case. The evidence and answers against it sit beside that. Nobody is mocked, waved away or left out.
- **Evidence is ranked by what it is, not where it appeared.** A measurement in a self-published report outranks an opinion in a top journal.
- **No evidence is not a no.** A claim with nothing on file, for or against, stays ungraded and says so.
- **Nothing gets buried.** Anomalies stay on file whatever happens to them, and every version of every verdict is kept.

### How a claim gets its grade

```mermaid
flowchart LR
    A[Paste a passage] --> B[Split into<br>checkable claims]
    B --> C[Trace where<br>each came from]
    C --> D[Pull evidence<br>from both sides]
    D --> E[Advocate<br>argues for]
    D --> F[Critic<br>argues against]
    E --> G[Judge grades<br>the evidence]
    F --> G
```

The advocate and critic may only argue from evidence on file, and an answer that cites something that isn't there is thrown out. The judge then picks one of eight grades and says how confident it is:

| Grade | What it means |
|---|---|
| **Documented** | A historical event or text attested in primary sources |
| **Established** | A claim about the world backed by strong, repeated evidence |
| **Contested** | Real evidence on both sides, and the question isn't settled |
| **Speculative** | It hangs together, but has little direct evidence yet |
| **Unsupported** | The evidence offered doesn't support it |
| **Contradicted** | Strong direct evidence against it, not just a lack of support |
| **Fabricated source** | The source it rests on isn't what it claims to be |
| **Untestable** | A metaphysical claim: recorded, never graded |

The claims that ship with the app were graded by hand, from the evidence on file. [The full method](docs/REFERENCE.md#how-a-verdict-is-made) covers evidence tiers, confidence and the checks on the models.

## What's inside

| | |
|---|---|
| **Claims** | 51 claims, 241 sources and 379 pieces of evidence, from the Sphinx and the Younger Dryas impact to psi, entheogens and the Smithsonian |
| **Anomalies** | 10 observations the standard account struggles with, with every explanation on offer |
| **Atlas** | 20,078 ancient sites and 1,629 objects, on one map |
| **Measurements** | 93 places, tested part by part for sound, vibration, stone and wear |
| **Library** | 1,679 works by 338 people (964 alternative, 472 mainstream, 243 that take no side), and 227 claims with the best published reply and the answer to it |
| **Sky engine** | The Sun and stars over any site, from 1,000,000 BC to AD 4000 |
| **Skills** | Eleven research skills for Claude and Gemini that file their findings into the app |

Most of these counts are checked against the data by the project's own tests.

## A tour

### A claim and its rival

Each claim has a dial for its grade and confidence, the reasons with their citations, the evidence for and against, the rival account, and the full verdict history.

<img src="docs/media/claim.png" alt="A claim card: 'Rainfall erosion on the Great Sphinx enclosure shows the monument was carved before about 5000 BC', graded Contested on a dial, with its rival account below" width="100%">

### The Smithsonian, claim by claim

Is it hiding things? The app breaks that into nine claims and four rival accounts: who can check its records, what law it answers to, what has been lost or destroyed, human remains, early Americans and giant skeletons. Each part is graded by itself, so what is on paper isn't mixed up with what isn't.

<img src="docs/media/smithsonian.png" alt="The claim 'The Smithsonian has deliberately hidden or destroyed ancient finds that challenge accepted history, giant skeletons among them', graded Unsupported at 0.60, with its rival account graded Speculative" width="100%">

### Stone, sound and wear

What teams have measured inside and around 93 places, one part at a time. Teams that disagree stay side by side, and parts nobody has tested are listed.

- **Maps of where things differ**, from the King's Chamber walls to the rooms of the Hypogeum.
- **Why it might differ**, with reasons from the alternative side, the mainstream side and everyday causes.
- **108 stones** and other materials, with their strength, density and make-up.
- **How long wear takes**, for the mainstream date and the alternative one, always as a range.

<img src="docs/media/measurements-map.png" alt="The Great Pyramid cut from north to south, its rooms and passages coloured by how strongly the stone shakes, with a key and the figures for the King's Chamber" width="100%">

<details><summary><b>More pictures:</b> competing reasons, the Hypogeum, the stones, and three trials of the Sphinx's age</summary>

<img src="docs/media/measurements-why.png" alt="Reasons why the pyramid's rooms might shake differently, in three columns: alternative, mainstream and everyday causes, each with its author, what it predicts and how to test it" width="100%">

<img src="docs/media/measurements-hypogeum.png" alt="A plan of the Hypogeum's rooms showing which of them a measured note would fit" width="100%">

<img src="docs/media/measurements-stones.png" alt="The stones table: density, crushing strength dry and soaked, and wear in 1,000 years, with estimates and quoted figures marked" width="100%">

<img src="docs/media/measurements-wear.png" alt="Three trial losses for the Sphinx side by side: how well five starting dates fit 100, 300 and 1,000 mm, which date each loss favours and all the dates in range" width="100%">

</details>

### The atlas

Ancient sites, objects, tools, devices and texts on one map. 135 sites and 68 objects are researched in depth, with the mainstream and alternative dates or readings side by side. It refreshes itself from Wikidata and OpenStreetMap, and never drops what is already on file.

<img src="docs/media/atlas.gif" alt="Zooming into Europe on the atlas map, switching from sites to objects, searching for Antikythera and opening the Antikythera mechanism's record" width="100%">

<details><summary><b>More pictures:</b> the whole atlas, and one object's record</summary>

<img src="docs/media/atlas.png" alt="The atlas: counts of sites, objects, researched records and contested records, filters, and a world map dense with sites across Europe" width="100%">

<img src="docs/media/object.png" alt="The Antikythera mechanism's record: found off Antikythera in 1901, held at the National Archaeological Museum in Athens, with the mainstream reading and an alternative reading side by side" width="100%">

</details>

### The sky engine

Test an alignment at the mainstream date and at the alternative one. Slide through the 26,000-year wobble of the Earth and watch the pole star change. Before 20,000 BC every star carries an error bar, and the app says how often a match like yours turns up by chance.

<img src="docs/media/sky.gif" alt="Scrubbing the Great Year slider: the celestial pole moves around its precession circle past Polaris, Thuban and Vega" width="100%">

<details><summary><b>More pictures:</b> the full sky page</summary>

<img src="docs/media/sky.png" alt="The sky engine: site, year and catalogue controls, the precession wheel, and the Sun at the equinoxes and solstices for 2560 BC at Giza" width="100%">

</details>

### The anomaly ledger

Things the standard account struggles with. Each entry has every explanation on offer from both sides, and what would settle it. Some carry a live check: here the Great Pyramid's four shafts are tested against the sky at 2560 BC and 10,500 BC.

<img src="docs/media/anomaly.png" alt="The anomaly entry for the Great Pyramid's shafts, with standard and alternative explanations and a table of computed star altitudes" width="100%">

### The library

What the people behind these claims have published, what others answered, and what they said back. Library items are reading, not evidence, so they never change a grade. Works nobody has read yet are marked that way.

<img src="docs/media/library.png" alt="The library's claims: 'A comet broke up and struck the North American ice sheet about 12,800 years ago', who argues it, the best reply and the answer to that reply" width="100%">

### The constellation

The whole archive as a 3D map you can turn. Lines show which claims rest on others, and which are rivals.

<img src="docs/media/constellation.gif" alt="The constellation view: the archive's claims and anomalies as glowing nodes in 3D, turning slowly" width="100%">

### Search anything

One box searches the whole app. **Research as a subject** adds Wikipedia, Wikidata, papers, books, old texts and independent research, then keeps watching for anything new.

<img src="docs/media/search.gif" alt="Typing 'antikythera mechanism' into the header search, opening it as a subject, and scrolling through Wikipedia, Wikidata facts, papers and books" width="100%">

<details><summary><b>More pictures:</b> search results and a subject page</summary>

<img src="docs/media/search.png" alt="Search results for 'gobekli' grouped into sites, objects, claims, anomalies, library works and sources" width="100%">

<img src="docs/media/subject.png" alt="The subject page for the Antikythera mechanism: Wikipedia's summary, Wikidata facts and a list of papers" width="100%">

</details>

### The research pipeline, and the coincidence test

Any site can go through seven phases of research, from geology to old texts, each run by a Claude or Gemini skill. The app then redoes the skill's sums itself and flags any that are more than 25% off.

<img src="docs/media/pipeline.gif" alt="On the Great Pyramid's page: jumping to the research pipeline, opening the filed dossier, and scrolling through the app's recomputed checks" width="100%">

<details><summary><b>More pictures:</b> the seven phases, a checked dossier, the skills and the coincidence test</summary>

<img src="docs/media/pipeline.png" alt="The seven research phases for the Great Pyramid of Giza, each with its skill, its status and a Copy the request button" width="100%">

The dossier below was filed to show the checks. Its figures are sample inputs, not research findings.

<img src="docs/media/dossier-checks.png" alt="A filed dossier: the seven phases covered, the recomputed weathering, block-moving forces and crews with an out-of-range figure flagged, the sky engine's shaft check, and both scorecards" width="80%">

<img src="docs/media/skills.png" alt="The Skills page listing the agent skills, what each reads and what it files back" width="100%">

The coincidence test asks whether a set of measurements "encodes" numbers such as pi or phi more often than chance would.

<img src="docs/media/coincidence.png" alt="The coincidence test run on the Great Pyramid's measurements, with matches and how often random sets match as well" width="100%">

</details>

### On a phone

Every page fits a phone. The app itself answers only on the computer it runs on, but one command makes a [view-only copy](docs/REFERENCE.md#a-view-only-copy) that opens in any browser.

<img src="docs/media/mobile.png" alt="Three phone screens: the atlas with its counts of sites and objects, the Antikythera mechanism's record, and a claim about Predynastic Egyptian stone vases graded Contested, with its rival account" width="100%">

> Pictures were taken in test mode, where no AI models are called; the note at the top of each page says so.

## What's new in 3.5

- **Stone, sound and wear:** the Measurements pages, new in this release.
- **A bigger archive:** 51 claims, up from 36, and 379 pieces of evidence, up from 234.
- **Grades looked at again.** On 15 claims the owner changed the grade (2) or only the confidence (13), and each claim's page says when and why. The precognition claim became three.
- **The Smithsonian:** nine claims and four rival accounts.
- **Two new skills:** one plans a fair test before anyone sees the answer, and one takes a "they hid it" claim apart step by step.
- **Fairer sums for moving big stones:** the app now knows damp sand from mud, and says "assumed" beside any figure with no source.
- **A view-only copy** that opens in any browser with nothing to install.

[The roadmap](ROADMAP.md) has earlier releases and what comes next.

---

## Quick start

You need [Python](https://www.python.org/downloads/) 3.11 or newer and [Git](https://git-scm.com/downloads). Looking around needs nothing else. To grade new claims, add an API key for Claude, GPT or Gemini, or use [Ollama](https://ollama.com) for local models.

**Windows (PowerShell)**

```powershell
git clone https://github.com/PissPotPatsy/truth-decoder.git
cd truth-decoder\backend
py -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env

.\.venv\Scripts\python -m scripts.seed_db
.\.venv\Scripts\python -m uvicorn app.main:create_app --factory --port 8765
```

If `py` isn't found, use `python` in that line instead.

**macOS and Linux**

```bash
git clone https://github.com/PissPotPatsy/truth-decoder.git
cd truth-decoder/backend
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env

.venv/bin/python -m scripts.seed_db
.venv/bin/python -m uvicorn app.main:create_app --factory --port 8765
```

Then open **http://127.0.0.1:8765**. Leave the terminal window open while you use the app; Ctrl+C stops it. The first start loads the atlas in the background, which takes about a minute.

**To grade new claims**, put the keys you have in `backend/.env` (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY`) and pick a line-up on the **Models** page. For local models, pull one per role first:

```bash
ollama pull qwen2.5:7b; ollama pull hermes3:8b; ollama pull gemma3:12b; ollama pull qwen2.5:14b; ollama pull nomic-embed-text
```

**To try it without models**, set `TD_LLM_MODE=fake` in `backend/.env`. New verdicts then come from a simple rule, not reasoning, so use it only to look around.

**As a desktop app:** with [Node.js](https://nodejs.org) 22.12 or newer, run `npm install` and then `npm start` in the `electron` folder. On Windows, type `npm.cmd` instead of `npm`. [More on the desktop app](docs/REFERENCE.md#desktop-app).

### Updating

Your archive is one file, `backend/truth_decoder.db`. An update never replaces it, and anything you added or edited stays. Close the app, then run these in the project folder:

```powershell
# Windows (PowerShell)
git pull
cd backend
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m scripts.backup
cd ..
powershell -ExecutionPolicy Bypass -File skills\install.ps1
```

```bash
# macOS and Linux
git pull
cd backend
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m scripts.backup
cd ..
bash skills/install.sh
```

The last line installs the skills; leave it out if you don't use them. If you use the desktop app, run `npm install` in `electron` again too.

### Skills for Claude and Gemini

Eleven skills in [`skills/`](skills/README.md) read from the archive and file their findings beside a claim, an anomaly or a site. What they file is kept as context: only evidence can change a grade. Install them all for Claude Code and Gemini CLI from the project folder:

```bash
bash skills/install.sh                                           # macOS and Linux
powershell -ExecutionPolicy Bypass -File skills\install.ps1     # Windows
```

This replaces the versions already in `~/.claude/skills` and `~/.gemini/skills`. [What each skill does](docs/REFERENCE.md#skills).

## Privacy

Your archive stays on your computer. The app has no accounts and no tracking, and answers only to the computer it runs on. It loads its fonts from Google and looks things up in public databases such as Wikidata and OpenAlex. It sends your text to an AI provider only if you set one up. [Every host it contacts, and what is sent](docs/REFERENCE.md#what-the-app-contacts).

## What it can't do yet

- **It isn't finished checking itself.** 31 of its 241 sources are marked "Detail to verify". Most of the books in the library haven't been read yet, and say so.
- **Wear can't settle a date by itself.** For buildings of known age, a typical miss is a factor of 3.3, and nobody has published the Sphinx's wear in millimetres.
- **Very old skies are uncertain.** Before about 200,000 BC the whole sky could be turned by anything from under a degree to tens of degrees.
- **The map is as complete as its sources:** strong in Europe, thin in Africa, Asia and the Americas.

[The limits in full](docs/REFERENCE.md#current-limits).

## Read more

| | |
|---|---|
| [Reference](docs/REFERENCE.md) | Settings, method, every part in detail, tests, the API |
| [Research notes](docs/RESEARCH.md) | The studies behind the app's design |
| [Decision records](docs/adr) | Why the app works the way it does |
| [Roadmap](ROADMAP.md) | What has been done and what is next |

**Found a mistake, or a source we missed?** [Open an issue](https://github.com/PissPotPatsy/truth-decoder/issues) with a link to the source. Corrections are welcome from either side.

## Licence

The code is under the [MIT License](LICENSE): use it, change it and share it, as long as you keep the copyright notice. The bundled data keeps its own terms, listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). If you share an export that includes OpenStreetMap data, keep the credit [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright).
