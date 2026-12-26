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
