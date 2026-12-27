# Research behind release 2

What would most improve Truth-Decoder's ability to find out what's true about esoteric claims? The research pointed to five gaps, and each one now has a feature. Sources are linked at the end.

## 1. The app only weighed evidence it was given

Release 1 graded claims against a hand-built set of sources. A tool that only weighs what it's handed inherits every blind spot of whoever assembled the pile.

- **What changed:** an evidence scout. A model writes search queries in both directions, at least one looking for support and one for challenges, and runs them against OpenAlex (about 300 million works, with retraction flags).
- **Fallback:** if OpenAlex searching is unavailable, Crossref is used instead. Crossref is free and needs no key.
- **Review step:** each result is assessed from its title, abstract and citation context, and nothing is filed until a person accepts it.
- **Key needed:** since 13 February 2026 OpenAlex expects a free API key for more than token use. Single-record lookups by DOI remain free.

## 2. Rebuttals live in the papers that cite a claim

The strongest counter-evidence to a study is usually in later papers citing it ("we failed to replicate...", "unlike X, we find..."). Semantic Scholar returns the sentence each citing paper uses, along with citation intent and an "influential" flag. "Who cites this?" brings those sentences up for any source with a DOI.

## 3. A single judge has blind spots of its own

Verga et al. (2024) found that a panel of judges drawn from different model families agreed with human judgements better than a single large judge. The panel also showed less self-preference bias, at a fraction of the cost. Jury mode lets Claude, GPT and Gemini judge independently:

- **Combining votes:** the final grade is the lower median of the votes, so a split jury errs on the cautious side.
- **Disagreement:** it lowers confidence and sends the claim to review, rather than being averaged away.

## 4. AI models are overconfident when they state their own confidence

Studies of stated ("verbalized") confidence find models cluster their answers at 80 to 100% whatever their accuracy (Xiong et al. 2023). A 2026 mechanistic study traces the overconfidence to specific internal circuits (Zhao et al. 2026). This supports keeping release 1's design, where confidence comes from a rubric over evidence tiers and the model can only nudge it by ±0.15. Jury disagreement now lowers it further.

## 5. Numerology claims need a chance baseline

"Encoded" constants (π and φ in the Great Pyramid, precession numbers in myths) are claims about coincidence, and they can be tested.

- **Scholarship:** Herz-Fischler (2000) traced eleven theories of the pyramid's shape and showed that the Egyptian *seked* slope rule explains it. Jurčič Zlobec and Rubiano (2016) showed random coincidence is more likely than it looks.
- **The test:** the coincidence test counts matches, then repeats the search on thousands of random sets of numbers of similar size.
- **What it found:** at 0.5% tolerance, the pyramid's matches are easily explained by chance (p ≈ 0.44). At 0.05% they're unlikely to be chance (p ≈ 0.009), but a seked of 11:14 alone reproduces π to 0.04%. "Not chance" isn't the same as "hidden knowledge", and the tool says so.

## Also adopted: fact-checking claim by claim

Google DeepMind's SAFE splits long text into individual facts and checks each with search. It agreed with crowdsourced annotators 72% of the time and was right in 76% of disagreements (Wei et al. 2024). This supports the existing decomposition step. Iterative search for each fact is on the roadmap.

## What happened when the app checked its own sources

Running source verification against live OpenAlex and Crossref in October 2026:

- **9 DOIs confirmed**, including two flagged "Detail to verify".
- **6 DOIs added**, each confirmed one by one.
- **1 false match caught:** a dictionary entry had matched a NASA page title. This led to a matcher fix and a regression test.
- **The Biondi and Malanga 2022 SAR paper behind the "structures under Khafre" claim:** the DOI in the seed was wrong, and the real paper turned out to be **retracted**. OpenAlex and Crossref both record the retraction, as does the Retraction Watch database. The evidence dropped to tier 6 and the retraction notice is now filed.

Sources still marked "Detail to verify": 16, down to 11.

## Sources

- OpenAlex API key requirement and filters: https://docs.ropensci.org/openalexR/ ; works fields including `is_retracted`: https://developers.openalex.org/api-reference/works ; authentication: https://help.openalex.org/api/llm-quick-reference/
- Semantic Scholar citation contexts and intents: https://api.semanticscholar.org/graph/v1
- Google Fact Check Tools API (`claims:search`): https://developers.google.com/fact-check/tools/api/
- Crossref REST API (`query.bibliographic`, `filter=updates:`): https://api.crossref.org
- Verga et al. 2024, *Replacing Judges with Juries*: https://arxiv.org/abs/2404.18796
- Wei et al. 2024, *Long-form factuality in large language models* (SAFE): https://arxiv.org/abs/2403.18802
- Xiong et al. 2023, *Can LLMs Express Their Uncertainty?*: https://arxiv.org/abs/2306.13063
- Zhao et al. 2026, *Wired for Overconfidence*: https://arxiv.org/abs/2604.01457
- Herz-Fischler 2000, *The Shape of the Great Pyramid* (Wilfrid Laurier University Press)
- Jurčič Zlobec and Rubiano 2016, *Dimensiones de las pirámides egipcias*, Boletín de Matemáticas 23(1)

In December 2026 a second check went through the whole gold set. It corrected citations and summaries, gave every alternative claim its proponents' own published case, and added the strongest papers found on each side. Each new source was opened, and its abstract or text read, before it was filed; where only a description of a book, film or video was available, the source is marked "Detail to verify". That check changed no grade or confidence.

On 26 December 2026 the owner re-graded the claims with new evidence. Further studies were filed first, on a claim and on its rival, including two 2026 retractions with the authors' reply. Where only an abstract, a news report or a catalogue record could be read, the source is marked "Detail to verify" or the evidence says so. Precognition was split: one claim about Bem's experiments, one about the body reacting before events, and the rival to that. Every changed grade keeps its date, the old and new figures, and the reason, on the claim's page and in its dossier.

# Release 3: alternative research at the front

You asked that alternative and non-mainstream research be at the centre of the work, not discounted, because mainstream archaeology and science may have things wrong. The changes below do that while keeping one rule: the verdict reports what the evidence shows.

## Rank evidence by what it is, not who produced it

Release 2 capped a source's tier by its kind, so a self-published measurement could never outrank a journal opinion. That ranks authority, not evidence. Tiers now rank the type of evidence: replicated data, measurement, analysis, primary text, argument, testimony. A careful field measurement by an independent researcher sits at tier 2 wherever it was published; an expert's opinion without new data sits at tier 5 wherever it was published. Re-grading the gold set under this rule moved 33 evidence items and changed six grades. The Younger Dryas impact moved from contradicted to contested, and the Sphinx's age and the sense of being stared at from unsupported to contested.

## Put the mainstream account on trial too

An archive that grades only alternative claims treats the mainstream as the default. Each contest now pairs an alternative claim with the orthodox claim that answers the same question, graded on the same scale from the same evidence. In the gold set the orthodox account grades higher in some contests (the Richat Structure), lower in others (the ganzfeld excess), and the same in several (the age of the Sphinx).

## Keep the anomalies on file

History has real cases of outsiders being right and the consensus resisting good evidence for decades: continental drift (rejected from 1912, explained by Vine and Matthews in 1963 and confirmed by symmetric sea-floor stripes in 1966), Monte Verde (resisted for about twenty years until a 1997 site visit, and disputed again since 2026), and Göbekli Tepe (monuments before farming). The ledger keeps such observations whatever happens to them, with every explanation on offer and a status that can change in either direction.

## Compute the sky instead of asserting it

Alignment claims are claims about where stars were. The sky engine computes that with published models, so the alternative date and the orthodox date can be checked the same way:
- Star positions: SIMBAD J2000 astrometry with rigorous space motion (ERFA `pmsafe`), and the long-term precession model of Vondrák, Capitaine and Wallace (2011, ERFA `ltpb`), valid for ±200,000 years.
- Constellations: the IAU boundaries, located with the method of Roman (1987).
- Refraction: Bennett (1982) and Saemundsson (1986).
- Checked against published values: Polaris's declination in 2000 (89.26°), Thuban's closest approach to the pole (about 2800 BC), the March equinox entering Pisces (about 68 BC) and Aquarius (AD 2597).

The first result is worth stating plainly. The Great Pyramid's four shafts, at the angles Gantenbrink measured in 1993, fit Alnitak, Sirius, Thuban and Kochab between about 2500 and 2340 BC, and some bright star sits in all four directions at once in only about 3% of centuries. That supports a deliberate stellar design, which many Egyptologists already accept, at a date close to the conventional one. At 10,500 BC none of the four stars is anywhere near its shaft.

## How far back the sky can be trusted

The question was whether the sky can be reconstructed reliably 500,000 years back. It can't be done perfectly, and the reason is mostly the Earth, not the stars.

- **Stars.** Hipparcos measures the motions of bright stars well enough to carry most of them back half a million years to within a fraction of a degree: in 500,000 BC the median error radius (90% confidence, from 200 Monte Carlo runs per star) is 0.3°, and 10% of stars are worse than 2.6°. The bright sky was different: Arcturus was magnitude 3.7, Aldebaran -0.2, and Sirius 1.5, about 10 parsecs away and in a different part of the sky. The XHIP compilation (Anderson and Francis 2012) supplies the radial velocities this needs; about a fifth of the stars have none, and those are flagged and given 0 ± 30 km/s.
- **Earth.** Two published models of Earth's wobble, both sound, disagree by 2° at 100,000 BC and 8° at 198,000 BC. The difference is how Earth's flattening (its dynamical ellipticity) is treated: the IAU-linked expressions of Vondrák et al. (2011) carry today's measured change forward, Laskar's solutions hold it fixed. Ice ages move mass between oceans and ice sheets and change the flattening, and no record pins down by how much over hundreds of thousands of years. Laskar's own solutions with and without tidal dissipation differ by only 0.8° at 500,000 BC, but that spread leaves the flattening question out. Continuing the measured divergence gives up to 50° at 500,000 BC.

The engine therefore reports both error bars on every deep result, and the conclusion for alignment claims is plain: up to about 100,000 BC an alignment can be tested to a couple of degrees; beyond about 200,000 BC it can be explored, but not confirmed or ruled out by the sky alone.

## Every known site, and the ones still to be found

A complete list of megalithic sites can't be typed out: Wikidata alone records about 20,000 megaliths with coordinates, and about 325,000 archaeological sites. So the app keeps a gazetteer that merges every source it can reach and refreshes itself (ADR-009).

- **Coverage is uneven, and the app shows it.** Of the 19,945 Wikidata megaliths, nearly all are in Europe (Italy's nuraghi, Swedish and Danish passage graves, French and Spanish dolmens, British stone circles). Africa, Asia and the Americas have only dozens each, though Korea alone has tens of thousands of dolmens. OpenStreetMap, national registers and surveys are how those gaps close, and each can be imported.
- **The researched list** covers 135 major sites in five regions, compiled from published sources for this release. Each entry gives the mainstream date with its basis, published alternative datings with their proponents, and published orientation measurements. Where a value couldn't be sourced it is left empty. Notable findings:
  - The 2023 Gunung Padang dating to about 25,000 to 14,000 BC was retracted in March 2024; the entry keeps the proposal and records the retraction.
  - Orientation measurements are scarce. Only 33 of the 135 have a published azimuth that could be found online; classic sources such as Thom's surveys are mostly offline.
- **Testing an orientation fairly.** A solstice or lunar alignment means little on its own. At mid-latitudes, a randomly oriented axis read both ways lines up with one of the 14 Sun and Moon directions within 1° about 11 to 15% of the time. Each site's check reports this figure beside any match.


## Sources

- Vondrák, Capitaine and Wallace 2011, *New precession expressions, valid for long time intervals*, Astronomy & Astrophysics 534, A22: https://doi.org/10.1051/0004-6361/201117274
- ERFA (Essential Routines for Fundamental Astronomy), via pyerfa: https://github.com/liberfa/pyerfa
- Roman 1987, *Identification of a constellation from a position*, PASP 99, 695; boundary data: https://cdsarc.cds.unistra.fr/viz-bin/cat/VI/42
- SIMBAD astronomical database, CDS Strasbourg: https://simbad.cds.unistra.fr
- Bennett 1982, *The calculation of astronomical refraction in marine navigation*, Journal of Navigation 35, 255
- Open Library search API: https://openlibrary.org/dev/docs/api/search
- Vine and Matthews 1963, *Magnetic anomalies over oceanic ridges*, Nature 199, 947: https://doi.org/10.1038/199947a0
- Pitman and Heirtzler 1966, *Magnetic anomalies over the Pacific-Antarctic Ridge*, Science 154, 1164: https://doi.org/10.1126/science.154.3753.1164
- Dillehay et al. 2008, *Monte Verde: seaweed, food, medicine, and the peopling of South America*, Science 320, 784: https://doi.org/10.1126/science.1156533
- Surovell et al. 2026, *A mid-Holocene age for Monte Verde challenges the timeline of human colonization of South America*, Science 391, 1283: https://doi.org/10.1126/science.adw9217
- Dillehay et al. 2026, *Archaeological and geological evidence at Monte Verde II, Chile, supports a human occupation at ∼14,500 years ago*, PaleoAmerica 12(2), 132: https://doi.org/10.1080/20555563.2026.2699017
- Waters et al. 2026, *Evaluation of the geoarchaeological study that proposes a Middle Holocene age for Monte Verde II, Chile*, PaleoAmerica 12(2), 144: https://doi.org/10.1080/20555563.2026.2699013
- Gantenbrink, *The Upuaut Project* (shaft angles): https://isida-project.org/upuaut-project/thefindings/thelowernorthshaft/lowernorth.html
- Dietrich et al. 2012, *The role of cult and feasting in the emergence of Neolithic communities*, Antiquity 86, 674: https://doi.org/10.1017/S0003598X00047840
- Laskar et al. 2004, *A long-term numerical solution for the insolation quantities of the Earth*, Astronomy & Astrophysics 428, 261: https://doi.org/10.1051/0004-6361:20041335
- Laskar, Fienga, Gastineau and Manche 2011, *La2010: a new orbital solution for the long-term motion of the Earth*, Astronomy & Astrophysics 532, A89: https://doi.org/10.1051/0004-6361/201116836
- Laskar, Joutel and Boudin 1993, *Orbital, precessional, and insolation quantities for the Earth from -20 Myr to +10 Myr*, Astronomy & Astrophysics 270, 522
- Astronomical solutions for Earth paleoclimates (data), IMCCE: http://vo.imcce.fr/insola/earth/online/earth/earth.html
- Anderson and Francis 2012, *XHIP: An extended Hipparcos compilation*, Astronomy Letters 38, 331; VizieR V/137D: https://cdsarc.cds.unistra.fr/viz-bin/cat/V/137D
- van Leeuwen 2007, *Validation of the new Hipparcos reduction*, Astronomy & Astrophysics 474, 653: https://doi.org/10.1051/0004-6361:20078357
- Wikidata, the free knowledge base (CC0): https://www.wikidata.org; queried through QLever (https://qlever.dev) and the Wikidata Query Service
- OpenStreetMap contributors, Overpass API (ODbL): https://www.openstreetmap.org/copyright
- Natural Earth, 1:110m and 1:50m land and country polygons (public domain): https://www.naturalearthdata.com
- OpenAlex, for recent works on megalithic sites: https://openalex.org
- Ray 1989, *The winter solstice phenomenon at Newgrange, Ireland: accident or design?*, Nature 337, 343: https://doi.org/10.1038/337343a0
- Nell and Ruggles, *The orientations of the Giza pyramids and associated structures*, Journal for the History of Astronomy 45(3), 304 (2014): https://doi.org/10.1177/0021828614533065 ; preprint arXiv:1302.5622: https://arxiv.org/abs/1302.5622
