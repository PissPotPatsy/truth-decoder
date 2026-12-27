# Skills that work with Truth-Decoder

Eleven agent skills in the open SKILL.md format, so the same folders work in Claude and in Gemini CLI. Each keeps the text you wrote and adds a "Working with Truth-Decoder" section on how to read from the app and file results back into it.

| Skill | Reads from the app | Files back |
|---|---|---|
| esoteric-truth-decoder | `GET /api/claims/{id}/brief.json` | Report plus node-and-edge graph, shown in the Constellation view |
| archaeoastronomy-verifier | The sky engine (`/api/sky/...`), claim and site briefs | Report plus alignments, which the app recomputes at both dates |
| memetic-epidemiologist | Claim briefs | The four-section report |
| archaeological-intelligence-orchestrator | `GET /api/sites/{id}/brief.json`, analyses already filed on the record, the sky engine | The seven-phase JSON dossier; the app checks which phases it covers, redoes each specialist's figures and shows both scorecards |
| geological-weathering-evaluator | Site briefs | Dissolution mass balance, diffusion depths and Vp profiles, which the app recomputes |
| megalithic-engineering-calculator | Site briefs | Blocks with mass, surface and incline; the app recomputes force, crew, ground pressure and copper wear |
| anomalous-archaeometry-analyzer | Object and site briefs | Measurements, processes and the A/B/C hypothesis matrix, which the app checks |
| universal-symbol-tracer | `GET /api/search`, `GET /api/sites?q=`, site briefs | A dated symbol catalogue; the app finds the earliest occurrence and the spread, and links each place to the atlas |
| fair-test-planner | Claim briefs, anomalies, chance figures from the sky engine | The plan, written before the answer is looked at, and the report |
| suppression-claim-investigator | Claim briefs, search | A report on each step of a "they hid it" claim, with what is on paper |
| webgl-state-machine-architect | `GET /api/graph.json` | Nothing |

## The research pipeline

The archaeological-intelligence-orchestrator takes a site or object through seven phases and ends with one JSON dossier that scores the orthodox and the alternative model side by side. Five phases have a specialist skill of their own:

| Phase | What it covers | Skill |
|---|---|---|
| 1 | Geological and subsurface baseline | geological-weathering-evaluator |
| 2 | Megalithic structural physics and logistics | megalithic-engineering-calculator |
| 3 | Materials science and precision metrology | anomalous-archaeometry-analyzer |
| 4 | Archaeoastronomy and precessional horizons | archaeoastronomy-verifier |
| 5 | Epigraphic and global symbol tracing | universal-symbol-tracer |
| 6 | Textual and esoteric parity | the orchestrator itself |
| 7 | Synthesis and the JSON dossier | the orchestrator itself |

Each site or object page in the **Atlas** shows the seven phases, which ones have been filed, and a ready request to copy into a chat for each. A phase can be run on its own by its specialist skill and filed on the same record; the orchestrator then reuses it.

## Installing

- **Claude (claude.ai and the desktop app):** add each folder as a skill in Settings, or save them from the review cards in the chat where they were proposed.
- **Claude Code:** copy the folders into `~/.claude/skills/` (all projects) or `.claude/skills/` in a project.
- **Gemini CLI:** copy the folders into `~/.gemini/skills/` (or the `~/.agents/skills/` alias).

`install.ps1` (Windows) and `install.sh` (macOS and Linux) copy all eleven into both the Claude Code and Gemini CLI folders.

## Where the app has to be

The skills call the app at `http://127.0.0.1:8765`. That works for Claude Code, Gemini CLI and other agents on the same computer as the app. A hosted chat can't reach your computer, so there the skill does its work and ends with a JSON block; paste the whole output into the site's or object's page in the **Atlas**, or into the **Skills** page, and it's filed the same way.
