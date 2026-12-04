# ADR-009: Keep a self-updating gazetteer of sites, merged from every source, instead of a fixed list

**Status:** Accepted
**Date:** 2026-10-08

## Context
The request was for every known megalithic structure, and for the app to work with every archaeological site, including ones not yet found. There are tens of thousands of recorded megaliths: Wikidata alone has about 20,000 with coordinates, and about 325,000 archaeological sites. New sites are reported every year, through surveys, LiDAR and excavation. No list typed by hand can be complete, and any fixed list goes stale.

## Decision
- **One gazetteer, many sources.** Sites are stored once and merged from curated research, Wikidata, OpenStreetMap, files, people and skills. Each record keeps its sources with licence and first and last seen dates.
- **Matching:** by identifier first (Wikidata id, OpenStreetMap id, a file row's hash), then by name within 300 m (exact name within 2 km), and for unnamed or generic names ("Dolmen", "Menhir 2") only the same kind within 15 m. Two records from the same database are never merged with each other. Imports never delete.
- **Precedence:** the researched list sets names, positions, dates and orientations; Wikidata outranks OpenStreetMap, which outranks files and reports. People and skills can add orientations, alternative dates and notes to any site, each kept with its source and who added it.
- **Staying current:** the app re-imports Wikidata and OpenStreetMap every 7 days while it runs (configurable), logs each run with the sites it added, and lists recent works on megalithic sites from OpenAlex so new discoveries can be added when they are published. New reports carry the status *Newly reported* until an independent source confirms them.
- **Shipped data:** the researched list (135 sites) and a Wikidata snapshot (19,945 records, CC0). OpenStreetMap is fetched on the first refresh; ODbL attribution is shown wherever the data is.
- **Sky integration:** every site with a position can be opened in the sky engine. Every published orientation is checked against the Sun's solstice and equinox directions, the Moon's standstills and bright stars, at the mainstream date, each alternative date and today. Each check reports how often a random axis would line up with some Sun or Moon direction at that latitude, so a match can be judged against chance.

## Consequences
- The list is as complete as its sources, and the app says so. Coverage is strong in Europe and thin elsewhere until OpenStreetMap, registers or surveys are imported.
- Some researched entries rest on secondary sources, and many sites have no published azimuth. The research files leave gaps empty rather than guessing.
- A full first start loads about 20,000 sites in the background (about 15 seconds). Tests load only the researched list.
- Matching is deliberately cautious, so some duplicates between Wikidata and OpenStreetMap will remain where neither links to the other. That is safer than merging two different monuments.
