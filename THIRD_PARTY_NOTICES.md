# Third-party notices

The [MIT licence](LICENSE) covers this project's own code and notes. The material below comes from others and keeps its own terms.

## three.js r169

`frontend/vendor/three/`. MIT licence. Copyright © 2010-2024 three.js authors. Full text: [frontend/vendor/three/LICENSE](frontend/vendor/three/LICENSE).

## Constellation boundaries and names

`backend/seed/constellations_roman87.dat` and `backend/seed/constellation_names.dat` are data files from [Astropy](https://www.astropy.org) (`astropy/coordinates/data`). The first is unchanged; in the second, three constellation names are corrected. The boundary figures are from Roman 1987, *Identification of a constellation from a position*, PASP 99, 695 (VizieR [VI/42](https://cdsarc.cds.unistra.fr/viz-bin/cat/VI/42)). Astropy's licence:

```
Copyright (c) 2011-2026, Astropy Developers

All rights reserved.

Redistribution and use in source and binary forms, with or without modification,
are permitted provided that the following conditions are met:

* Redistributions of source code must retain the above copyright notice, this
  list of conditions and the following disclaimer.
* Redistributions in binary form must reproduce the above copyright notice, this
  list of conditions and the following disclaimer in the documentation and/or
  other materials provided with the distribution.
* Neither the name of the Astropy Team nor the names of its contributors may be
  used to endorse or promote products derived from this software without
  specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND
ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED
WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE FOR
ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES
(INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES;
LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON
ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT
(INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS
SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```

## Star data

- `backend/seed/deep/stars_deep.json`: XHIP, Anderson and Francis 2012, *Astronomy Letters* 38, 331 (VizieR [V/137D](https://cdsarc.cds.unistra.fr/viz-bin/cat/V/137D)), built on the Hipparcos reduction of van Leeuwen 2007, *Astronomy & Astrophysics* 474, 653. This research has made use of the VizieR catalogue access tool, CDS, Strasbourg, France (DOI: 10.26093/cds/vizier).
- `backend/seed/stars.json`: this research has made use of the SIMBAD database, operated at CDS, Strasbourg, France (Wenger et al. 2000, *A&AS* 143, 9).

## Orbital solutions

`backend/seed/deep/la*.txt`, from Astronomical Solutions for Earth Paleoclimates, IMCCE:

- La2004: Laskar et al. 2004, *Astronomy & Astrophysics* 428, 261
- La2010: Laskar et al. 2011, *Astronomy & Astrophysics* 532, A89
- La93: Laskar, Joutel and Boudin 1993, *Astronomy & Astrophysics* 270, 522

## Wikidata

`backend/seed/sites/wikidata_*.json`. Released under [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/).

## OpenStreetMap

No OpenStreetMap data is in this repository; the app fetches it while it runs. © OpenStreetMap contributors, available under the [Open Database License](https://www.openstreetmap.org/copyright). If you share a database or an export that includes it, keep this credit and share that database under the same licence.

## Natural Earth

`frontend/world.js`. Public domain. Made with [Natural Earth](https://www.naturalearthdata.com).

## Wikipedia

Subject pages show article summaries fetched while the app runs. The text in `docs/media/subject.png` and `docs/media/search.gif` is from the article [Antikythera mechanism](https://en.wikipedia.org/wiki/Antikythera_mechanism) by Wikipedia contributors, under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).

## Measurements of stone, wear and sound

`backend/seed/physical/`. Figures only: no scan, picture, plan or recording by anyone else is in this repository. The app drew its own plans from published dimensions. Every figure names its source beside it on the page and in the data. Changes from the originals: figures were copied into one format, grouped by room or by stone, and corrected where a second reading found a slip; the notes and the possible reasons are in this project's own words.

Under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless another licence is named:

- ELGabry, Hamed, Yoshimura and others 2026, *Architectural and geotechnical aspects affecting earthquake resilience for the antique Egyptian Khufu pyramid*, Scientific Reports 16, 14032, doi [10.1038/s41598-026-49962-6](https://doi.org/10.1038/s41598-026-49962-6). The vibration points of Table 1, grouped by room and drawn on the app's own section.
- Maier, Hamza, Ramirez-Pinero and others 2026, *Investigation of the lower block rows in the King's Chamber of the Great Pyramid using ultrasonic testing with shear wave arrays*, Scientific Reports 16, doi [10.1038/s41598-026-54151-6](https://doi.org/10.1038/s41598-026-54151-6). Wave speeds by wall and row, and echo depths.
- Hemeda and Sonbol 2020, *Sustainability problems of the Giza pyramids*, Heritage Science 8, doi [10.1186/s40494-020-0356-9](https://doi.org/10.1186/s40494-020-0356-9). Tests of Giza pyramid stone.
- Lozano Rodríguez, García Sanjuán, Álvarez-Valero and others 2023, *The provenance of the stones in the Menga dolmen*, Scientific Reports 13, 21184, doi [10.1038/s41598-023-47423-y](https://doi.org/10.1038/s41598-023-47423-y). Pores and strength of the dolmen's stones.
- Knez and others 2025, Acta Carsologica 54(1), [dLib.si](https://dlib.si/stream/URN:NBN:SI:DOC-KYNKTD2J/4c467680-61c2-4ebc-9535-34496cc8749f/TEXT). Make-up of three samples of Giza stone.
- Dursun 2026, *Urfa stone: Evaluating the durability of the oldest known building stone in history*, doi [10.1007/s10064-026-04810-9](https://doi.org/10.1007/s10064-026-04810-9).
- Lasheen, Rashwan and Azer 2023, Scientific Reports 13, 10320, doi [10.1038/s41598-023-36459-9](https://doi.org/10.1038/s41598-023-36459-9); Rashwan, Lasheen and Azer 2023, doi [10.1007/s10064-023-03208-1](https://doi.org/10.1007/s10064-023-03208-1). Granitic rocks of Egypt.
- Pereira, Fernandes and others 2026, *Engineering Properties of Lava Rocks from S. Miguel Island*, doi [10.1007/s00603-026-05348-8](https://doi.org/10.1007/s00603-026-05348-8).
- Gomah, Li and others 2022, *Physical and Mechanical Responses of Egyptian Granodiorite after High-Temperature Treatments*, Sustainability 14, 4632, doi [10.3390/su14084632](https://doi.org/10.3390/su14084632).
- Nash, Ciborowski, Darvill and others 2021, *Petrological and geochemical characterisation of the sarsen stones at Stonehenge*, PLOS ONE, doi [10.1371/journal.pone.0254760](https://doi.org/10.1371/journal.pone.0254760).
- Zappone and Kissling 2021, *SAPHYR: Swiss Atlas of Physical Properties of Rocks*, Swiss Journal of Geosciences 114, 13, doi [10.1186/s00015-021-00389-3](https://doi.org/10.1186/s00015-021-00389-3).
- Bianco 2021, *Architectural ruins: geoculture of the anatomy of buildings as illustrated by Casa Ippolito, Malta*, Heritage Science 9, doi [10.1186/s40494-021-00500-9](https://doi.org/10.1186/s40494-021-00500-9). Table 2, Maltese limestones.
- Fazenda, Scarre, Till and others 2017, *Cave acoustics in prehistory*, Journal of the Acoustical Society of America 142, doi [10.1121/1.4998721](https://doi.org/10.1121/1.4998721). Painted caves of northern Spain.
- Navas-Reascos, Zalaquett and others 2026, *Acoustic Characterization of Edzna*, Ancient Mesoamerica 37(2), 209-226, doi [10.1017/S0956536126101011](https://doi.org/10.1017/S0956536126101011).
- Grøntoft and Cassar 2020, *An assessment of the contribution of air pollution to the weathering of limestone heritage in Malta*, Environmental Earth Sciences 79, 288, doi [10.1007/s12665-020-09027-x](https://doi.org/10.1007/s12665-020-09027-x). Weight loss inside and outside the Ħaġar Qim shelter.
- Emmanuel 2015, *Evidence for non-Gaussian distribution of rock weathering rates*, Earth Surface Dynamics 3, 441-445, doi [10.5194/esurf-3-441-2015](https://doi.org/10.5194/esurf-3-441-2015). [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/). Rates at the Western Wall.
- Tyrie 2026, *Two populations of stone vessels?*, Zenodo, doi [10.5281/zenodo.25420458](https://doi.org/10.5281/zenodo.25420458). Bore offsets of the vases.

Others:

- W. M. F. Petrie 1883, *The Pyramids and Temples of Gizeh*. Public domain. The dimensions behind the Great Pyramid drawings.
- Rain histories are medians read from CHELSA-TraCE21k (Karger and others 2023, Climate of the Past 19, 439-456; data doi [10.16904/envidat.211](https://doi.org/10.16904/envidat.211)). Its catalogue says CC BY-SA in one place and CC BY 2.0 in another. This project treats them as CC BY-SA, the stricter of the two: the rain histories in `backend/seed/physical/erosion.json` (`climates`), and their copy in a view-only build, are not under the MIT licence. If you share them or a changed version, credit CHELSA-TraCE21k and keep them under CC BY-SA. Changes here: values were read at 21 places, and medians taken by period. The reasons are in [ADR-011](docs/adr/ADR-011-rain-data-licence.md).
- A few general densities and hardnesses are from Wikipedia ([Density](https://en.wikipedia.org/wiki/Density), [Mohs scale](https://en.wikipedia.org/wiki/Mohs_scale), [Ultimate tensile strength](https://en.wikipedia.org/wiki/Ultimate_tensile_strength)) by Wikipedia contributors, under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
- Single figures from other works are quoted as facts, each with its source. The scans listed on site pages are links; each keeps its owner's licence, shown beside it.
