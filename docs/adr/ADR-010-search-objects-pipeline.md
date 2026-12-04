# ADR-010: One search, objects in the atlas, and a research pipeline on every record

**Status:** accepted, release 3.3

## Context

The user asked for a way to find everything on a place or subject, and to search a database of every megalithic structure, site, tool and device. Five new skills (an orchestrator and four specialists) needed to work with the app "in a proper research pipeline in line with the other skills".

## Decisions

**Objects live in the atlas, beside sites, never merged with them.** A record has a `category` of `site` or `object`. Objects share the gazetteer's machinery (keys, sources, refreshes, both datings, the map) and add what an object needs: where and how it was found, where it is held, its material, and the mainstream and alternative readings of what it is. The merge rules never join an object and a site, even with the same name in the same place, because a find and its find spot are different things. An object needs no position; it is mapped at its find spot when that is known. Statuses gain the ones objects need: reading contested, authenticity contested, judged a forgery, judged natural. The researched list (68) is hand-sourced; Wikidata's archaeological artefacts with an English Wikipedia article (1,649) fill in the rest and refresh like the other sources.

**Search is local and instant; outside sources are a separate, slower step.** `/api/search` scans every table in Python with accent folding, every word required, best title matches first. Its scale (thousands of claims and sources, tens of thousands of sites) doesn't need a search index yet; the sites use their stored folded text. Outside sources (Wikipedia, Wikidata, OpenAlex, Open Library, the Internet Archive, Zenodo) load on the subject page after the local results, each failing on its own, and are cached for six hours.

**Saved subjects remember everything they have seen.** A re-check compares against every outside item and atlas record seen before, not just the last snapshot, so an item that drops out of a search and returns isn't "new" again. A source that fails keeps its previous results. No contact address is sent unless the user sets one.

**Skills file on records, and the app redoes their figures.** The five skills file through the same `/api/analyses` contract, with a `site_id`. Their output is free-form JSON, so the app keeps a bounded copy and redoes the physics and bookkeeping with the constants each skill states (friction ranges, haul rates, dissolution kinetics, the freehand runout threshold, furnace temperatures), flagging claimed figures more than 25% off. Alignments use the app's sky engine at the record's latitude. Symbol occurrences link to atlas records by Wikidata id, then exact name; near matches are not guessed. As before, analyses never change a verdict.

**The pipeline is a view, not a workflow engine.** Each record shows the orchestrator's seven phases, which skill covers each, whether it is filed (by that skill, or inside a dossier) and a request ready to copy. Runs happen in Claude or Gemini, where the skills are; the app supplies the brief and checks what comes back. This keeps the app useful with any agent and without one.

## Consequences

- The atlas answers "every known site, tool and device" as far as its sources go, and says where those sources are thin.
- Wikidata's artefact records carry its errors (a few wrong dates, a few later objects); researched records override them.
- Outside sources that refuse requests from some networks (Wikipedia, OpenAlex without a key) show the reason on the page rather than failing silently.
