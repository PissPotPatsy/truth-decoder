"""Build seed/deep/stars_deep.json: every Hipparcos star that is brighter than magnitude 5 now, or was at any
time in the last million years, with its astrometry and measurement errors.

Source: XHIP, the Extended Hipparcos Compilation (Anderson and Francis 2012, VizieR V/137D), which joins the
Hipparcos new reduction (van Leeuwen 2007) with radial velocities, spectral types and names.

  python -m scripts.build_deep_catalogue xhip.csv          # from a CSV downloaded from VizieR TAP
  python -m scripts.build_deep_catalogue --download        # query VizieR directly

The query used:
  SELECT HIP, Comp, RAJ2000, DEJ2000, Plx, e_Plx, pmRA, e_pmRA, pmDE, e_pmDE, RV, e_RV, q_RV,
         "V/137D/XHIP"."Vmag" AS vmag, SpType, Tc, Lc, Name, Cst, HD
  FROM "V/137D/XHIP" WHERE "V/137D/XHIP"."Vmag" IS NOT NULL AND Plx IS NOT NULL
"""
import argparse
import csv
import io
import json
import math
import re
from pathlib import Path

import numpy as np

SEED = Path(__file__).resolve().parents[1] / "seed"
OUT = SEED / "deep" / "stars_deep.json"
TAP = "https://tapvizier.cds.unistra.fr/TAPVizieR/tap/sync"
QUERY = ('SELECT HIP, Comp, RAJ2000, DEJ2000, Plx, e_Plx, pmRA, e_pmRA, pmDE, e_pmDE, RV, e_RV, q_RV, '
         '"V/137D/XHIP"."Vmag" AS vmag, SpType, Tc, Lc, Name, Cst, HD FROM "V/137D/XHIP" '
         'WHERE "V/137D/XHIP"."Vmag" IS NOT NULL AND Plx IS NOT NULL')
WINDOW_YEARS = 1_000_000
MAG_LIMIT = 5.0
NO_ERROR = 999.0  # XHIP's placeholder in e_RV for a radial velocity it can't vouch for
KMS_TO_PC_PER_YR = 1.0227121650537077e-06
LUM_CLASS = {1: "I", 2: "II", 3: "III", 4: "IV", 5: "V", 6: "VI", 7: "VII"}


def _f(x):
    x = (x or "").strip()
    return float(x) if x else None


def brightest_in_window(ra, dec, plx, pmra, pmdec, rv):
    """Faintest-to-brightest straight-line check: the smallest distance reached in the window, and the magnitude change."""
    d0 = 1000.0 / plx
    a, d = math.radians(ra), math.radians(dec)
    u = np.array([math.cos(d) * math.cos(a), math.cos(d) * math.sin(a), math.sin(d)])
    e_a = np.array([-math.sin(a), math.cos(a), 0.0])
    e_d = np.array([-math.sin(d) * math.cos(a), -math.sin(d) * math.sin(a), math.cos(d)])
    vt = 4.740470463533348 / plx  # km/s per mas/yr at this distance
    v = (rv * u + pmra * vt * e_a + pmdec * vt * e_d) * KMS_TO_PC_PER_YR
    r0 = d0 * u
    vv = float(v @ v)
    t_star = 0.0 if vv == 0 else min(0.0, max(-WINDOW_YEARS, -float(r0 @ v) / vv))
    dmin = float(np.linalg.norm(r0 + v * t_star))
    return d0, dmin, t_star


def name_parts(raw: str, hip: int):
    raw = (raw or "").strip()
    m = re.match(r"^(.*?)\s*\(([^)]+)\)\s*$", raw)
    if m:
        return m.group(2).strip(), m.group(1).strip()
    return (raw or f"HIP {hip}"), raw


def build(rows) -> dict:
    stars = []
    for r in rows:
        hip, plx, vmag = int(r["HIP"]), _f(r["Plx"]), _f(r["vmag"])
        ra, dec = _f(r["RAJ2000"]), _f(r["DEJ2000"])
        if vmag is None or ra is None or dec is None or plx is None:
            continue
        pmra, pmdec = _f(r["pmRA"]) or 0.0, _f(r["pmDE"]) or 0.0
        rv, e_rv = _f(r["RV"]), _f(r["e_RV"])
        e_plx = _f(r["e_Plx"]) or 1.0
        keep = vmag <= MAG_LIMIT
        tmin = 0.0
        if plx > 0 and plx / e_plx >= 3:
            best = None
            for trial in ([rv] if rv is not None else [-60.0, 0.0, 60.0]):
                d0, dmin, t_star = brightest_in_window(ra, dec, plx, pmra, pmdec, trial)
                m = vmag + 5 * math.log10(dmin / d0)
                if best is None or m < best[0]:
                    best = (m, t_star)
            keep = keep or best[0] <= MAG_LIMIT
            tmin = best[1]
        if not keep:
            continue
        if e_rv is not None and e_rv >= NO_ERROR:  # used above to choose stars, but not a measurement to compute from
            rv = e_rv = None
        name, desig = name_parts(r.get("Name"), hip)
        lc = _f(r.get("Lc"))
        stars.append([hip, name, desig, (r.get("Cst") or "").strip(), round(ra, 7), round(dec, 7), plx, e_plx, pmra,
                      _f(r["e_pmRA"]) or 1.0, pmdec, _f(r["e_pmDE"]) or 1.0, rv, e_rv, vmag, (r.get("SpType") or "").strip(),
                      LUM_CLASS.get(int(lc)) if lc else None, round(tmin)])
    stars.sort(key=lambda s: s[14])
    return {"source": "XHIP, the Extended Hipparcos Compilation (Anderson and Francis 2012, VizieR V/137D): Hipparcos new reduction "
                      "astrometry (van Leeuwen 2007) with radial velocities, spectral types and names.",
            "url": "https://cdsarc.cds.unistra.fr/viz-bin/cat/V/137D",
            "epoch": 1991.25,
            "selection": f"Brighter than V = {MAG_LIMIT} now, or at any time in the last {WINDOW_YEARS:,} years on straight-line motion "
                         "(stars without a radial velocity were tested at -60, 0 and +60 km/s).",
            "fields": ["hip", "name", "designation", "constellation", "ra_deg", "dec_deg", "plx_mas", "e_plx_mas", "pmra_mas_yr",
                       "e_pmra_mas_yr", "pmdec_mas_yr", "e_pmdec_mas_yr", "rv_km_s", "e_rv_km_s", "vmag", "sptype", "lum_class",
                       "closest_approach_year_offset"],
            "stars": stars}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csv", nargs="?")
    ap.add_argument("--download", action="store_true")
    args = ap.parse_args(argv)
    if args.download:
        import httpx
        text = httpx.post(TAP, data={"REQUEST": "doQuery", "LANG": "ADQL", "FORMAT": "csv", "QUERY": QUERY}, timeout=300).text
    else:
        text = Path(args.csv).read_text(encoding="utf-8")
    data = build(csv.DictReader(io.StringIO(text)))
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{len(data['stars'])} stars written to {OUT}")


if __name__ == "__main__":
    main()
