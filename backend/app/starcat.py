"""Star catalogues for the sky engine, and where their stars were at any date, with error bars.

- classic: the 35 bright stars alignment claims usually name (SIMBAD, ICRS J2000).
- full: every Hipparcos star brighter than magnitude 5 now, or at any time in the last million years
  (XHIP, Anderson and Francis 2012; Hipparcos new reduction astrometry at epoch J1991.25).

Each star moves in a straight line through space (ERFA pmsafe). Over a million years the Galaxy's pull bends those
paths by far less than the measurement errors do, so the errors are what limit the map. They are propagated by
Monte Carlo: each star is re-run with its parallax, proper motion and radial velocity drawn from their measured
uncertainties. Stars without a measured radial velocity are given 0 +/- 30 km/s and flagged. Where the two catalogues
publish different radial velocities for a star, its error is at least the spread between them (their difference over
the square root of 2): Castor's differ by 17 km/s, far more than either catalogue's quoted error.
"""
from __future__ import annotations

import json
import math
import re
from functools import lru_cache
from pathlib import Path

import erfa
import numpy as np

SEED = Path(__file__).resolve().parent.parent / "seed"
MAS = math.pi / (180 * 3600 * 1000)
NO_RV_SIGMA = 30.0  # km/s assumed when a star has no measured radial velocity
CATALOGUES = ("classic", "full")
# Where XHIP's names differ from the IAU Working Group on Star Names (or use an unfamiliar transliteration).
NAME_FIX = {71683: "Rigil Kentaurus", 71681: "Toliman", 72607: "Kochab", 46390: "Alphard", 68702: "Hadar",
            33579: "Adhara", 25428: "Elnath", 15863: "Mirfak", 39953: "Gamma Velorum", 21421: "Aldebaran", 75458: "Edasich"}


GREEK = {"alpha", "beta", "gamma", "delta", "epsilon", "zeta", "eta", "theta", "iota", "kappa", "lambda", "mu", "nu", "xi",
         "omicron", "pi", "rho", "sigma", "tau", "upsilon", "phi", "chi", "psi", "omega"}


class CatalogueError(ValueError):
    pass


def _clean_designation(d: str) -> str:
    """'50 Zeta Orionis' -> 'Zeta Orionis'; a Flamsteed-only designation such as '62 Andromedae' stays whole."""
    d = (d or "").strip()
    rest = re.sub(r"^\d+\s+", "", d)
    first = rest.split()[0].split("-")[0].lower() if rest.split() else ""
    return rest if first in GREEK and len(rest.split()) >= 2 else d


@lru_cache(maxsize=1)
def _classic_raw() -> dict:
    return json.loads((SEED / "stars.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _full_raw() -> dict:
    return json.loads((SEED / "deep" / "stars_deep.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def full() -> list[dict]:
    raw = _full_raw()
    out = []
    for row in raw["stars"]:
        r = dict(zip(raw["fields"], row))
        name = NAME_FIX.get(r["hip"]) or r["name"]
        if (re.match(r"^(HR|HD|HIP)\s", name) and r["designation"]) or name == r["designation"]:
            name = _clean_designation(r["designation"]) or name
        out.append({"name": name, "designation": _clean_designation(r["designation"]), "hip": r["hip"],
                    "constellation_abbr": r["constellation"], "ra_deg": r["ra_deg"], "dec_deg": r["dec_deg"], "epoch": raw["epoch"],
                    "parallax_mas": r["plx_mas"], "e_parallax_mas": r["e_plx_mas"], "pmra_mas_yr": r["pmra_mas_yr"],
                    "e_pmra_mas_yr": r["e_pmra_mas_yr"], "pmdec_mas_yr": r["pmdec_mas_yr"], "e_pmdec_mas_yr": r["e_pmdec_mas_yr"],
                    "rv_km_s": r["rv_km_s"], "e_rv_km_s": r["e_rv_km_s"], "vmag": r["vmag"], "sptype": r["sptype"],
                    "lum_class": r["lum_class"], "aliases": [r["name"]] if r["hip"] in NAME_FIX else []})
    # Two stars can share a traditional name (there are two Gienahs); add the designation to tell them apart.
    counts: dict = {}
    for s in out:
        counts[s["name"]] = counts.get(s["name"], 0) + 1
    for s in out:
        if counts[s["name"]] > 1:
            s["name"] = f"{s['name']} ({s['designation']})" if s["designation"] and s["designation"] != s["name"] else f"{s['name']} (HIP {s['hip']})"
    # Link the classic stars, so the names alignment claims use work in both catalogues.
    for c in _classic_raw()["stars"]:
        best, best_sep = None, 1e9
        for s in out:
            dra = (s["ra_deg"] - c["ra_deg"]) * math.cos(math.radians(c["dec_deg"]))
            sep = math.hypot(dra, s["dec_deg"] - c["dec_deg"]) * 3600
            if sep < best_sep:
                best, best_sep = s, sep
        if best is not None and best_sep < 30:  # Hipparcos epoch 1991.25 against J2000: proper motion moves Arcturus about 20"
            best["aliases"].append(c["name"])
    return out


@lru_cache(maxsize=1)
def classic() -> list[dict]:
    by_alias = {a: s for s in full() for a in s["aliases"]}
    out = []
    for c in _classic_raw()["stars"]:
        m = by_alias.get(c["name"], {})
        out.append({**c, "epoch": 2000.0, "hip": m.get("hip"), "designation": m.get("designation", ""),
                    "e_parallax_mas": m.get("e_parallax_mas"), "e_pmra_mas_yr": m.get("e_pmra_mas_yr"),
                    "e_pmdec_mas_yr": m.get("e_pmdec_mas_yr"), "e_rv_km_s": m.get("e_rv_km_s"),
                    "sptype": m.get("sptype", ""), "lum_class": m.get("lum_class"), "aliases": []})
    return out


@lru_cache(maxsize=1)
def _rv_spread() -> dict:
    """The standard deviation of the two published radial velocities (km/s), by HIP number, for the stars in both catalogues."""
    here = {s["hip"]: s["rv_km_s"] for s in full()}
    return {c["hip"]: abs(c["rv_km_s"] - here[c["hip"]]) / math.sqrt(2) for c in classic()
            if c.get("rv_km_s") is not None and here.get(c["hip"]) is not None}


def stars(catalogue: str = "classic") -> list[dict]:
    if catalogue == "classic":
        return classic()
    if catalogue == "full":
        return full()
    raise CatalogueError("Catalogue must be 'classic' or 'full'.")


@lru_cache(maxsize=2)
def _index(catalogue: str) -> dict:
    idx = {}
    for i, s in enumerate(stars(catalogue)):
        keys = {s["name"], s["name"].split(" (")[0], s.get("designation") or "", *s.get("aliases", [])}
        if s.get("hip"):
            keys.add(f"HIP {s['hip']}")
        for k in keys:
            if k:
                idx.setdefault(k.lower(), i)
                idx.setdefault(k.lower().split(" (")[0], i)
    return idx


def find(name: str, catalogue: str = "classic") -> int:
    i = _index(catalogue).get((name or "").strip().lower())
    if i is None:
        known = ", ".join(s["name"] for s in classic())
        raise CatalogueError(f"No star called '{name}' in the {catalogue} catalogue. The classic stars are: {known}. "
                             "The full catalogue also accepts designations such as 'Zeta Orionis' or 'HIP 26727'.")
    return i


def info(catalogue: str) -> dict:
    if catalogue == "classic":
        raw = _classic_raw()
        return {"name": "classic", "stars": len(classic()), "source": raw["source"], "url": raw.get("url"),
                "description": "The 35 bright stars alignment claims usually name."}
    raw = _full_raw()
    return {"name": "full", "stars": len(full()), "source": raw["source"], "url": raw["url"], "selection": raw["selection"],
            "description": "Every Hipparcos star brighter than magnitude 5 now, or at any time in the last million years."}


@lru_cache(maxsize=2)
def arrays(catalogue: str) -> dict:
    ss = stars(catalogue)
    dec0 = np.radians([s["dec_deg"] for s in ss])
    plx = np.array([s.get("parallax_mas") or 0.0 for s in ss], dtype=float)
    e_plx = np.array([s.get("e_parallax_mas") if s.get("e_parallax_mas") is not None else max(0.5, 0.05 * abs(p)) for s, p in zip(ss, plx)])
    rv = np.array([s.get("rv_km_s") if s.get("rv_km_s") is not None else np.nan for s in ss], dtype=float)
    e_rv = np.array([s.get("e_rv_km_s") if s.get("e_rv_km_s") is not None else np.nan for s in ss], dtype=float)
    e_rv = np.maximum(e_rv, [_rv_spread().get(s["hip"], 0.0) for s in ss])  # a missing error stays missing
    epochs = np.array([s["epoch"] for s in ss])
    ep_a, ep_b = erfa.epj2jd(epochs)
    return {
        "n": len(ss), "ra0": np.radians([s["ra_deg"] for s in ss]), "dec0": dec0,
        "pmra": np.array([s.get("pmra_mas_yr") or 0.0 for s in ss]), "pmdec": np.array([s.get("pmdec_mas_yr") or 0.0 for s in ss]),
        "e_pmra": np.array([s.get("e_pmra_mas_yr") or 1.0 for s in ss]), "e_pmdec": np.array([s.get("e_pmdec_mas_yr") or 1.0 for s in ss]),
        "plx": plx, "e_plx": e_plx, "rv": rv, "e_rv": e_rv, "ep_a": ep_a, "ep_b": ep_b,
        "vmag": np.array([s["vmag"] if s.get("vmag") is not None else np.nan for s in ss], dtype=float),
        "no_rv": np.isnan(rv),
        "distance_uncertain": (plx <= 0) | (plx / np.maximum(e_plx, 1e-6) < 5),
        "supergiant": np.array([(s.get("lum_class") == "I") or str(s.get("sptype") or "").startswith("O") for s in ss]),
    }


def _pmsafe(a, idx, years, plx=None, pmra=None, pmdec=None, rv=None):
    """Positions (J2000 frame, unit vectors) and parallaxes at the given years for the selected stars.
    idx and years broadcast together."""
    dec0 = a["dec0"][idx]
    p = np.maximum(a["plx"][idx] if plx is None else plx, 0.1)  # mas; floors distant or negative parallaxes at 10 kpc
    pmr = (a["pmra"][idx] if pmra is None else pmra) * MAS / np.cos(dec0)
    pmd = (a["pmdec"][idx] if pmdec is None else pmdec) * MAS
    v = np.nan_to_num(a["rv"][idx] if rv is None else rv)
    d1, d2 = erfa.epj2jd(np.asarray(years, dtype=float))
    out = erfa.pmsafe(a["ra0"][idx], dec0, pmr, pmd, p / 1000.0, v, a["ep_a"][idx], a["ep_b"][idx], d1, d2)
    ra, dec, px2 = out[0], out[1], out[4]
    return np.stack([np.cos(dec) * np.cos(ra), np.cos(dec) * np.sin(ra), np.sin(dec)], axis=-1), px2 * 1000.0, p


@lru_cache(maxsize=2)
def _motion(catalogue: str) -> tuple:
    """Every star's position and velocity at its catalogue epoch: the costly half of ERFA's pmsafe, and the same for every
    date, so it's worked out once. `positions` does the other half, step for step as pmsafe does, to the last bit."""
    a = arrays(catalogue)
    plx = np.maximum(a["plx"], 0.1)  # as in _pmsafe
    pmr, pmd = a["pmra"] * MAS / np.cos(a["dec0"]), a["pmdec"] * MAS
    sep = erfa.seps(a["ra0"], a["dec0"], a["ra0"] + pmr, a["dec0"] + pmd)
    safe = np.maximum(np.maximum(plx / 1000.0, sep * 326.0), 5e-7)  # pmsafe's floors on the parallax
    pv = erfa.starpv(a["ra0"], a["dec0"], pmr, pmd, safe, np.nan_to_num(a["rv"]))
    p, v = pv["p"], pv["v"]
    return p, v, np.sqrt(_dot(p, p)) / erfa.DC, _dot(v, v), plx


def _dot(a, b):
    return a[:, 0] * b[:, 0] + a[:, 1] * b[:, 1] + a[:, 2] * b[:, 2]


def positions(catalogue: str, year, idx=None) -> dict:
    """Unit vectors in the J2000 frame, distance ratio (then/now) and magnitude then, for one year."""
    a = arrays(catalogue)
    sel = slice(None) if idx is None else np.asarray(idx)
    p, v, light, v2, plx_now = (x[sel] for x in _motion(catalogue))
    d1, d2 = erfa.epj2jd(float(year))
    dt = (d1 - a["ep_a"][sel]) + (d2 - a["ep_b"][sel])
    q = p + (dt + light)[:, None] * v
    rv, c2 = _dot(q, v), erfa.DC * erfa.DC - v2
    light_then = (-rv + np.sqrt(rv * rv + c2 * _dot(q, q))) / c2
    q = p + (dt + (light - light_then))[:, None] * v
    ra, dec = erfa.c2s(q)
    ra = erfa.anp(ra)
    vec = np.stack([np.cos(dec) * np.cos(ra), np.cos(dec) * np.sin(ra), np.sin(dec)], axis=-1)
    plx_then = erfa.DR2AS / np.sqrt(_dot(q, q)) * 1000.0
    ratio = plx_now / plx_then
    mag = a["vmag"][sel] + 5 * np.log10(ratio)
    return {"idx": np.arange(a["n"]) if idx is None else sel, "vec": vec, "distance_ratio": ratio, "distance_pc": 1000.0 / plx_then, "vmag_then": mag}


@lru_cache(maxsize=4)
def _noise(catalogue: str, samples: int, seed: int) -> np.ndarray:
    """Fixed random draws per star (parallax, two proper motions, radial velocity), so a star's error bar is the
    same whichever other stars are in the request."""
    return np.random.default_rng(seed).standard_normal((arrays(catalogue)["n"], samples, 4)).astype(np.float32)


def uncertainty(catalogue: str, year: float, idx, samples: int = 200, seed: int = 7) -> dict:
    """Monte Carlo error bars: the 90th-percentile angular distance of the samples from the nominal position,
    and the 10th to 90th percentile range of magnitude then."""
    a = arrays(catalogue)
    idx = np.asarray(idx)
    if len(idx) == 0:
        return {"radius_deg": np.zeros(0), "mag_lo": np.zeros(0), "mag_hi": np.zeros(0)}
    z = _noise(catalogue, samples, seed)[idx].reshape(-1, 4).astype(float)
    nominal = positions(catalogue, year, idx)
    rep = np.repeat(idx, samples)
    plx = a["plx"][rep] + z[:, 0] * a["e_plx"][rep]
    plx = np.maximum(plx, np.maximum(0.2 * a["plx"][rep], 0.05))
    pmra = a["pmra"][rep] + z[:, 1] * a["e_pmra"][rep]
    pmdec = a["pmdec"][rep] + z[:, 2] * a["e_pmdec"][rep]
    rv0 = np.nan_to_num(a["rv"][rep])
    erv = np.where(np.isnan(a["rv"][rep]), NO_RV_SIGMA, np.nan_to_num(a["e_rv"][rep], nan=2.0))
    rv = rv0 + z[:, 3] * erv
    vec, plx_then, _ = _pmsafe(a, rep, np.full(len(rep), float(year)), plx, pmra, pmdec, rv)
    nom = np.repeat(nominal["vec"], samples, axis=0)
    sep = np.degrees(np.arccos(np.clip(np.sum(vec * nom, axis=1), -1, 1))).reshape(len(idx), samples)
    mag = (a["vmag"][rep] + 5 * np.log10(plx / plx_then)).reshape(len(idx), samples)
    return {"radius_deg": np.percentile(sep, 90, axis=1), "mag_lo": np.percentile(mag, 10, axis=1),
            "mag_hi": np.percentile(mag, 90, axis=1)}


def flags(catalogue: str, i: int) -> list[str]:
    a = arrays(catalogue)
    out = []
    if a["no_rv"][i]:
        out.append("no_radial_velocity")
    if a["distance_uncertain"][i]:
        out.append("distance_uncertain")
    if a["supergiant"][i]:
        out.append("short_lived_phase")
    return out


FLAG_TEXT = {
    "no_radial_velocity": "No measured radial velocity: its motion toward or away from us is assumed 0 ± 30 km/s.",
    "distance_uncertain": "Its distance is poorly measured, so its path through space is uncertain.",
    "short_lived_phase": "A supergiant or O-type star in a short-lived phase; deep in the past it may have looked quite different.",
}
