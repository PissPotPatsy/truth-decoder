"""Sky engine: where stars and the Sun stood at any site on any date, for checking alignment claims.

Method
- Star positions: each star is carried to the date along its straight path through space (ERFA pmsafe), using its
  position, proper motion, parallax and radial velocity. Two catalogues: 'classic' (35 bright stars alignment claims
  name, from SIMBAD) and 'full' (every Hipparcos star brighter than magnitude 5 at any time in the last million years,
  from XHIP). Anything that reaches before 20,000 BC uses 'full' unless told otherwise. See starcat.py.
- Earth's orientation: the long-term precession model of Vondrák, Capitaine and Wallace (2011, ERFA ltp) for dates
  after 15,000 BC; Laskar's numerical solutions (La2004 with La2010) before 25,000 BC, blended in
  between. See deeptime.py. Nutation and aberration are ignored; they're far smaller than any alignment claim's precision.
- Deep time (before 20,000 BC): every star gets a Monte Carlo error bar from its measurement errors, its magnitude at
  that date, and flags; every result reports how far published models of Earth's orientation disagree.
- Constellations: IAU boundaries (Delporte 1930) located with the method of Roman (1987), in the B1875 frame.
- Refraction: Bennett (1982) for apparent horizon altitudes, Saemundsson (1986) for true altitudes.

Years are astronomical: year 0 is 1 BC, year -2559 is 2560 BC.
"""
from __future__ import annotations

import math
from functools import lru_cache
from pathlib import Path

import erfa
import numpy as np

from app import deeptime as dt
from app import starcat as sc

SEED = Path(__file__).resolve().parent.parent / "seed"
MIN_YEAR, MAX_YEAR = dt.DEEP_MIN_YEAR, 4000
DEEP_BEFORE = -19999          # dates before 20,000 BC are 'deep time'
SUN_SEMIDIAMETER = 0.2667     # degrees, for the upper limb at rising
BIAS = erfa.ltpb(2000.0) @ erfa.ltp(2000.0).T   # ICRS frame bias
B1875 = erfa.ltp(erfa.epj(*erfa.epb2jd(1875.0)))
DEEP_MAX_VMAG = 4.0           # 'bright' for look-elsewhere checks with the full catalogue

SITES = {
    "giza": {"name": "Giza, Great Pyramid", "lat": 29.9792, "lon": 31.1342},
    "sphinx": {"name": "Giza, Great Sphinx", "lat": 29.9753, "lon": 31.1376},
    "gobekli": {"name": "Göbekli Tepe", "lat": 37.2232, "lon": 38.9224},
    "nabta": {"name": "Nabta Playa", "lat": 22.5076, "lon": 30.7254},
    "stonehenge": {"name": "Stonehenge", "lat": 51.1789, "lon": -1.8262},
    "newgrange": {"name": "Newgrange", "lat": 53.6947, "lon": -6.4755},
    "angkor": {"name": "Angkor Wat", "lat": 13.4125, "lon": 103.8670},
    "teotihuacan": {"name": "Teotihuacan", "lat": 19.6925, "lon": -98.8438},
    "chichen": {"name": "Chichén Itzá", "lat": 20.6843, "lon": -88.5678},
}


class SkyError(ValueError):
    pass


def year_label(year: float) -> str:
    y = int(round(year))
    n = 1 - y if y <= 0 else y
    num = f"{n:,}" if n >= 20_000 else str(n)  # separators in deep time only, so "10500 BC" stays as written
    return f"{num} BC" if y <= 0 else f"AD {num}"


def is_deep(year) -> bool:
    return float(np.min(np.atleast_1d(year))) < DEEP_BEFORE


def _check_year(year) -> None:
    arr = np.atleast_1d(year)
    if np.any(arr < MIN_YEAR) or np.any(arr > MAX_YEAR):
        raise SkyError(f"Years must be between {year_label(MIN_YEAR)} and {year_label(MAX_YEAR)}.")


def _check_lat(lat: float) -> None:
    if not -89.0 <= lat <= 89.0:
        raise SkyError("Latitude must be between -89 and 89 degrees.")


def _catalogue_for(year, catalogue: str | None) -> str:
    if catalogue is None:
        return "full" if is_deep(year) else "classic"
    if catalogue not in sc.CATALOGUES:
        raise SkyError("Catalogue must be 'classic' or 'full'.")
    return catalogue


# ---------------------------------------------------------------- catalogue access (kept for callers)
def catalogue(name: str = "classic") -> dict:
    info = sc.info(name)
    return {"source": info["source"], "url": info.get("url"), "stars": {s["name"]: s for s in sc.stars(name)}}


def star_names(name: str = "classic") -> list[str]:
    return [s["name"] for s in sc.stars(name)]


def get_star(name: str, catalogue: str = "classic") -> dict:
    try:
        return sc.stars(catalogue)[sc.find(name, catalogue)]
    except sc.CatalogueError as exc:
        if catalogue == "classic":
            try:
                return sc.stars("full")[sc.find(name, "full")]
            except sc.CatalogueError:
                pass
        raise SkyError(str(exc)) from None


def _resolve(name: str, catalogue: str | None) -> tuple[str, int]:
    """Find a star, preferring the requested catalogue; names from the classic list work in both."""
    order = [catalogue] if catalogue else ["classic", "full"]
    for cat in order + [c for c in sc.CATALOGUES if c not in order]:
        try:
            return cat, sc.find(name, cat)
        except sc.CatalogueError:
            continue
    try:
        sc.find(name, catalogue or "classic")
    except sc.CatalogueError as exc:
        raise SkyError(str(exc)) from None
    raise SkyError(f"No star called '{name}'.")


@lru_cache(maxsize=1)
def _boundaries():
    rows = []
    for line in (SEED / "constellations_roman87.dat").read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        ra_lo, ra_hi, dec_lo, abbr = line.split()
        rows.append((float(ra_lo), float(ra_hi), float(dec_lo), abbr))
    names = {}
    for line in (SEED / "constellation_names.dat").read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            abbr, name = line.split(None, 1)
            names[abbr] = name.strip()
    lo, hi, dec_lo = (np.array([r[k] for r in rows]) for k in range(3))
    abbrs = np.array([r[3] for r in rows] + ["Oct"], dtype=object)  # below every boundary lies Octans
    return (lo, hi, dec_lo, abbrs), names


# ---------------------------------------------------------------- frames and positions
def _unit(ra_rad, dec_rad):
    return np.stack([np.cos(dec_rad) * np.cos(ra_rad), np.cos(dec_rad) * np.sin(ra_rad), np.sin(dec_rad)], axis=-1)


def _radec(v):
    v = np.asarray(v)
    ra = np.degrees(np.arctan2(v[..., 1], v[..., 0])) % 360.0
    dec = np.degrees(np.arcsin(np.clip(v[..., 2], -1, 1)))
    return ra, dec


def frame(years, bias: bool = False) -> np.ndarray:
    """Rotation from J2000 (ICRS if bias=True) to the mean equator and equinox of each date."""
    rp = dt.frame(years)
    return np.einsum("nij,jk->nik", rp, BIAS) if bias else rp


def star_radec(name: str, year, catalogue: str | None = None):
    """Mean right ascension and declination of date (degrees) for one star at one or many years."""
    _check_year(year)
    if catalogue is None and is_deep(year):
        catalogue = "full"
    cat, i = _resolve(name, catalogue)
    years = np.atleast_1d(np.asarray(year, dtype=float))
    a = sc.arrays(cat)
    vec, _, _ = sc._pmsafe(a, np.full(len(years), i), years)
    v_date = np.einsum("nij,nj->ni", frame(years, bias=True), vec)
    ra_d, dec_d = _radec(v_date)
    return (float(ra_d[0]), float(dec_d[0])) if np.ndim(year) == 0 else (ra_d, dec_d)


def obliquity(year):
    """Obliquity of the ecliptic of date, degrees."""
    eps = dt.obliquity(year)
    return float(eps[0]) if np.ndim(year) == 0 else eps


def ecliptic_point_radec(longitude_deg: float, year: float):
    """RA/Dec of date for a point on the ecliptic of date at the given longitude (0 = March equinox)."""
    eps = math.radians(obliquity(float(year)))
    lam = math.radians(longitude_deg)
    v = np.array([math.cos(lam), math.sin(lam) * math.cos(eps), math.sin(lam) * math.sin(eps)])
    ra, dec = _radec(v)
    return float(ra), float(dec)


def _constellations(ra_deg, dec_deg, year) -> list[str]:
    """IAU constellation names for positions given in the mean frame of `year` (vectorised)."""
    v_date = _unit(np.radians(np.atleast_1d(ra_deg)), np.radians(np.atleast_1d(dec_deg)))
    v_j2000 = np.einsum("ji,nj->ni", frame([float(year)])[0], v_date)
    ra, dec = _radec(np.einsum("ij,nj->ni", B1875, v_j2000))
    ra_h = ra / 15.0
    (lo, hi, dec_lo, abbrs), names = _boundaries()
    hit = (dec[:, None] >= dec_lo) & (ra_h[:, None] >= lo) & (ra_h[:, None] < hi)  # the first matching row wins
    found = abbrs[np.where(hit.any(axis=1), hit.argmax(axis=1), len(lo))]
    return [names.get(a, a) for a in found]


def constellation(ra_deg: float, dec_deg: float, year: float) -> dict:
    name = _constellations([ra_deg], [dec_deg], year)[0]
    abbr = next((a for a, n in _boundaries()[1].items() if n == name), name)
    return {"abbr": abbr, "name": name}


# ---------------------------------------------------------------- horizon geometry
def bennett_refraction(apparent_alt):
    """Refraction in degrees for an apparent altitude in degrees (Bennett 1982)."""
    h = np.maximum(apparent_alt, -1.0)
    r = (1.0 / np.tan(np.radians(h + 7.31 / (h + 4.4)))) / 60.0
    return float(r) if np.ndim(r) == 0 else r


def saemundsson_refraction(true_alt):
    """Refraction in degrees for a true (geometric) altitude in degrees (Saemundsson 1986)."""
    h = np.maximum(true_alt, -1.0)
    r = (1.02 / np.tan(np.radians(h + 10.3 / (h + 5.11)))) / 60.0
    return float(r) if np.ndim(r) == 0 else r


def rising_azimuth_arr(dec, lat: float, horizon_alt: float = 0.0, refraction: bool = True, sun: bool = False) -> np.ndarray:
    """Azimuths (degrees east of north) where bodies of these declinations rise; NaN if they never rise or never set."""
    h = horizon_alt - (bennett_refraction(horizon_alt) if refraction else 0.0)
    if sun:
        h -= SUN_SEMIDIAMETER  # first gleam of the upper limb
    phi, hr = math.radians(lat), math.radians(h)
    d = np.radians(np.asarray(dec, dtype=float))
    c = (np.sin(d) - math.sin(phi) * math.sin(hr)) / (math.cos(phi) * math.cos(hr))
    with np.errstate(invalid="ignore"):
        return np.where(np.abs(c) <= 1, np.degrees(np.arccos(np.clip(c, -1, 1))), np.nan)


def rising_azimuth(dec: float, lat: float, horizon_alt: float = 0.0, refraction: bool = True, sun: bool = False):
    v = float(rising_azimuth_arr([dec], lat, horizon_alt, refraction, sun)[0])
    return None if math.isnan(v) else v


def _meridian(dec, lat: float, side: str, culmination: str, refraction: bool):
    """Apparent meridian altitudes, and masks: which used the upper crossing, which the lower, and where each falls."""
    if side not in ("auto", "north", "south"):
        raise SkyError("Side must be 'north', 'south' or 'auto'.")
    if culmination not in ("any", "upper", "lower"):
        raise SkyError("Culmination must be 'upper', 'lower' or 'any'.")
    dec = np.asarray(dec, dtype=float)
    up_alt, up_south = 90.0 - np.abs(lat - dec), dec < lat
    lo_alt, lo_north = np.abs(lat + dec) - 90.0, lat + dec > 0
    use_up = (culmination in ("any", "upper")) & ((side == "auto") | (up_south == (side == "south")))
    use_lo = ~use_up & (culmination in ("any", "lower")) & ((side == "auto") | (lo_north == (side == "north")))
    alt = np.where(use_up, up_alt, np.where(use_lo, lo_alt, np.nan))
    alt = np.where(alt < -1, np.nan, alt)
    if refraction:
        alt = alt + np.where(np.isnan(alt), 0.0, saemundsson_refraction(np.nan_to_num(alt, nan=0.0)))
    return alt, use_up, use_lo, up_south, lo_north


def meridian_altitude_arr(dec, lat: float, side: str = "auto", culmination: str = "any", refraction: bool = True):
    """Apparent meridian altitudes (NaN where the requested crossing doesn't exist) and the side of each."""
    alt, use_up, use_lo, up_south, lo_north = _meridian(dec, lat, side, culmination, refraction)
    sides = np.where(use_up, np.where(up_south, "south", "north"), np.where(use_lo, np.where(lo_north, "north", "south"), ""))
    return alt, sides, np.where(use_up, "upper", np.where(use_lo, "lower", ""))


def meridian_altitude(dec: float, lat: float, side: str = "auto", culmination: str = "any", refraction: bool = True) -> dict | None:
    """Apparent altitude where a body crosses the meridian.
    side: 'south', 'north' or 'auto' (wherever its upper culmination falls).
    culmination: 'upper', 'lower' (below the pole, for circumpolar stars) or 'any' (upper if it falls on that side, else lower)."""
    alt, sides, kinds = meridian_altitude_arr([dec], lat, side, culmination, refraction)
    if math.isnan(alt[0]):
        return None
    return {"alt": float(alt[0]), "side": str(sides[0]), "culmination": str(kinds[0])}


def _target_decs(target: float, lat: float, quantity: str, side: str, horizon_alt: float, refraction: bool, culmination: str) -> list[float]:
    """The declinations at which the quantity equals the target. A star's declination changes smoothly, while its azimuth
    and altitude stop at the horizon and jump when it passes overhead, so `when` searches on declination."""
    if quantity == "declination":
        return [target]
    phi = math.radians(lat)
    if quantity == "rising_azimuth":
        h = math.radians(horizon_alt - (bennett_refraction(horizon_alt) if refraction else 0.0))
        s = math.sin(phi) * math.sin(h) + math.cos(phi) * math.cos(h) * math.cos(math.radians(target))
        found = [math.degrees(math.asin(max(-1.0, min(1.0, s))))]
    else:
        lo, hi = -1.0, 90.0  # the true altitude that refraction lifts to the target
        for _ in range(60):
            mid = (lo + hi) / 2
            if mid + (saemundsson_refraction(mid) if refraction else 0.0) < target:
                lo = mid
            else:
                hi = mid
        found = [lat - 90 + lo, lat + 90 - lo, 90 + lo - lat, -90 - lo - lat]  # upper south and north, lower north and south
    found = sorted({round(d, 9) for d in found if -90 <= d <= 90})
    vals = _quantity(found, lat, quantity, side, horizon_alt, refraction, culmination)
    return [d for d, v in zip(found, vals) if abs(v - target) < 1e-4]  # only those on the side and crossing asked for


def _quantity(decs, lat, quantity, side="auto", horizon_alt=0.0, refraction=True, culmination="any"):
    if quantity == "declination":
        return np.asarray(decs, dtype=float)
    if quantity == "rising_azimuth":
        return rising_azimuth_arr(decs, lat, horizon_alt, refraction)
    if quantity == "meridian_altitude":
        return _meridian(decs, lat, side, culmination, refraction)[0]
    raise SkyError("Quantity must be 'rising_azimuth', 'meridian_altitude' or 'declination'.")


# ---------------------------------------------------------------- uncertainty
def _deg(x: float) -> str:
    """Degrees for prose, to a sensible precision: 0.004, 0.82, 3.3, 50."""
    return f"{x:.3f}" if x < 0.1 else f"{x:.2f}" if x < 1 else f"{x:.1f}" if x < 10 else f"{x:.0f}"


def earth_model(year: float) -> dict:
    sp = dt.earth_model_spread([float(year)])
    measured = bool(sp["flattening_measured"][0])
    out = {"spread_deg": round(float(sp["degrees"][0]), 3), "tides_deg": round(float(sp["tides"][0]), 3),
           "flattening_deg": round(float(sp["flattening"][0]), 3) if measured else None,
           "flattening_if_trend_continued_deg": None if measured else round(float(sp["flattening_if_trend_continued"][0]), 1),
           "source": "Vondrák et al. 2011 (ERFA)" if year >= -15000 else ("Laskar La2004 with La2010" if year <= -25000 else
                                                                         "a blend of Vondrák et al. 2011 and Laskar La2004")}
    if year > 2000:
        out["note"] = "Future dates use the IAU-linked model only; there's no second model to compare it with."
    elif measured:
        out["note"] = (f"Published models of Earth's wobble agree to within {_deg(out['spread_deg'])}° at this date, "
                       "so star positions could shift by up to that much between them.")
    else:
        trend = out["flattening_if_trend_continued_deg"]
        turned = f"turned by up to {_deg(trend)}°" if trend < 180 else "turned to face any direction"
        out["note"] = (f"Laskar's solutions agree to within {_deg(out['tides_deg'])}° here, but that leaves out one known unknown: how Earth's "
                       f"flattening changed through the ice ages. If it had kept changing at today's measured rate, the sky would be "
                       f"{turned}. Nobody knows where between those two figures the truth lies, so treat any alignment at this date as tentative.")
    return out


def _star_uncertainty(cat: str, i: int, year: float) -> float:
    return float(sc.uncertainty(cat, year, [i])["radius_deg"][0])


# ---------------------------------------------------------------- whole-sky report
def compute(lat: float, year: float, horizon_alt: float = 0.0, stars: list[str] | None = None, refraction: bool = True,
            catalogue: str | None = None, mag_limit: float = 5.0, limit: int = 250) -> dict:
    _check_lat(lat)
    _check_year(year)
    year = float(year)
    deep = is_deep(year)
    cat = _catalogue_for(year, catalogue)
    if stars:
        try:
            idx = np.array([sc.find(n, cat) for n in stars])
        except sc.CatalogueError as exc:
            raise SkyError(str(exc)) from None
    else:
        idx = np.arange(sc.arrays(cat)["n"])
    pos = sc.positions(cat, year, idx)
    if cat == "full" and not stars:
        keep = np.nan_to_num(pos["vmag_then"], nan=99) <= mag_limit
        order = np.argsort(pos["vmag_then"][keep])[: max(1, min(limit, 2000))]
        sel = np.where(keep)[0][order]
        idx = idx[sel]
        pos = {k: (v[sel] if isinstance(v, np.ndarray) else v) for k, v in pos.items()}
    v_date = np.einsum("ij,nj->ni", frame([year], bias=True)[0], pos["vec"])
    ra, dec = _radec(v_date)
    consts = _constellations(ra, dec, year)
    az = rising_azimuth_arr(dec, lat, horizon_alt, refraction)
    up_alt, up_side, _ = meridian_altitude_arr(dec, lat, "auto", "upper", refraction)
    lo_alt, _, _ = meridian_altitude_arr(dec, lat, "auto", "lower", refraction)
    # Halfway between a star's highest and lowest altitude: above the horizon if it never sets, below if it never rises.
    middle = np.copysign(np.minimum(abs(lat), np.abs(dec)), lat * dec)
    true_horizon = horizon_alt - (bennett_refraction(horizon_alt) if refraction else 0.0)
    unc = sc.uncertainty(cat, year, idx) if deep else None
    ss = sc.stars(cat)
    rows = []
    for k, i in enumerate(idx):
        s = ss[int(i)]
        a = None if math.isnan(az[k]) else float(az[k])
        row = {"name": s["name"], "vmag": s.get("vmag"), "ra": round(float(ra[k]), 4), "dec": round(float(dec[k]), 4),
               "constellation": consts[k],
               "rising_azimuth": None if a is None else round(a, 2), "setting_azimuth": None if a is None else round(360 - a, 2),
               "never_sets": bool(a is None and middle[k] > true_horizon),
               "upper_culmination": None if math.isnan(up_alt[k]) else {"alt": round(float(up_alt[k]), 2), "side": str(up_side[k]), "culmination": "upper"},
               "lower_culmination": None if math.isnan(lo_alt[k]) else round(float(lo_alt[k]), 2)}
        if deep or cat == "full":
            vt = pos["vmag_then"][k]
            row.update({"vmag_then": None if math.isnan(vt) else round(float(vt), 2), "distance_pc_then": round(float(pos["distance_pc"][k]), 1),
                        "designation": s.get("designation") or None, "flags": sc.flags(cat, int(i))})
        if unc is not None:
            row.update({"uncertainty_deg": round(float(unc["radius_deg"][k]), 2),
                        "vmag_range": [round(float(unc["mag_lo"][k]), 2), round(float(unc["mag_hi"][k]), 2)]})
        rows.append(row)
    eps = obliquity(year)
    sun = {}
    for key, lon in (("march_equinox", 0.0), ("june_solstice", 90.0), ("september_equinox", 180.0), ("december_solstice", 270.0)):
        sra, sdec = ecliptic_point_radec(lon, year)
        saz = rising_azimuth(sdec, lat, horizon_alt, refraction, sun=True)
        noon = meridian_altitude(sdec, lat, "auto", "upper", refraction)  # None in polar night
        sun[key] = {"dec": round(sdec, 3), "rising_azimuth": None if saz is None else round(saz, 2),
                    "setting_azimuth": None if saz is None else round(360 - saz, 2),
                    "noon_altitude": None if noon is None else round(noon["alt"], 2),
                    "constellation": constellation(sra, sdec, year)["name"]}
    notes = ["Positions follow each star's own motion through space and Earth's long-term precession; nutation and aberration are ignored.",
             "Azimuths are degrees east of true north. Stars are rarely visible right at the horizon; dim stars appear only a few degrees up."]
    out = {"year": year, "year_label": year_label(year), "lat": lat, "horizon_alt": horizon_alt, "refraction": refraction,
           "catalogue": cat, "deep_time": deep, "obliquity": round(eps, 4), "equinox_constellation": sun["march_equinox"]["constellation"],
           "sun": sun, "stars": rows, "earth_model": earth_model(year), "notes": notes}
    if deep:
        out["notes"] = notes + [
            "Constellation names say which region of today's sky map a position falls in; the figures themselves had not formed or had already dissolved.",
            "Each star's ± is a 90% error radius from its measured parallax, proper motion and radial velocity. 'Then' is its brightness at "
            "that date from its changed distance.",
            "Earth's orientation before 25,000 BC comes from Laskar's La2004 solution. See the Earth-model note for how far models disagree."]
        out["flag_text"] = sc.FLAG_TEXT
    return out


# ---------------------------------------------------------------- over time
def quantity_series(name: str, lat: float, quantity: str, years, side: str = "auto", horizon_alt: float = 0.0, refraction: bool = True,
                    culmination: str = "any", catalogue: str | None = None):
    _check_lat(lat)
    years = np.asarray(years, dtype=float)
    if name.lower() in ("sun", "sun at june solstice", "sun at december solstice"):
        raise SkyError("Use the star catalogue names here; the Sun's positions are in the whole-sky report.")
    _, decs = star_radec(name, years, catalogue)
    return _quantity(np.atleast_1d(decs), lat, quantity, side, horizon_alt, refraction, culmination)


def _reaches(dec_at, target: float, years, diff) -> list[int]:
    """Years, to within about half a year, when a star's declination passes the target; `diff` is how far off it is at each of `years`."""
    spans = list(zip(years[:-1], years[1:], diff[:-1], diff[1:]))
    # Where the declination turns back close to the target, it may pass it twice between two sampled dates.
    size, step = np.abs(diff), np.abs(np.diff(diff))
    turns = (diff[1:-1] * diff[:-2] > 0) & (diff[1:-1] * diff[2:] > 0) & (size[1:-1] <= size[:-2]) & (size[1:-1] <= size[2:]) \
        & (size[1:-1] <= np.maximum(step[:-1], step[1:]))
    for k in np.where(turns)[0] + 1:
        lo, hi, sign = years[k - 1], years[k + 1], np.sign(diff[k])
        for _ in range(4):
            ys = np.linspace(lo, hi, 33)
            f = dec_at(ys) - target
            b = int(np.argmin(sign * f))
            if sign * f[b] <= 0:
                spans += [(years[k - 1], ys[b], diff[k - 1], f[b]), (ys[b], years[k + 1], f[b], diff[k + 1])]
                break
            lo, hi = ys[max(b - 1, 0)], ys[min(b + 1, 32)]
    out = []
    for lo, hi, flo, fhi in spans:
        if flo * fhi > 0 or (flo == 0 and lo > years[0]):
            continue
        while hi - lo >= 0.5:
            mid = (lo + hi) / 2
            fm = float(dec_at([mid])[0]) - target
            if flo * fm <= 0:
                hi = mid
            else:
                lo, flo = mid, fm
        out.append(round((lo + hi) / 2))
    return out


def when(name: str, lat: float, quantity: str, target: float, side: str = "auto", from_year: float = -15000,
         to_year: float = 2000, step: float = 50.0, horizon_alt: float = 0.0, refraction: bool = True, culmination: str = "any",
         catalogue: str | None = None) -> dict:
    """Years when a star's rising azimuth, meridian altitude or declination equals the target value."""
    _check_year([from_year, to_year])
    if to_year <= from_year:
        raise SkyError("The end year must be after the start year.")
    cat, i = _resolve(name, catalogue or ("full" if is_deep(from_year) else None))
    step = max(step, (to_year - from_year) / 1200)
    years = np.minimum(np.arange(from_year, to_year + step / 2, step), MAX_YEAR)
    vals = quantity_series(name, lat, quantity, years, side, horizon_alt, refraction, culmination, cat)
    diff = vals - target
    dec_at = lambda ys: star_radec(name, np.asarray(ys), cat)[1]  # noqa: E731
    decs, found = dec_at(years), []
    for d in _target_decs(target, lat, quantity, side, horizon_alt, refraction, culmination):
        found += _reaches(dec_at, d, years, decs - d)
    crossings = []
    for y in sorted(found):
        c = {"year": y, "year_label": year_label(y)}
        if is_deep(y):
            c["star_uncertainty_deg"] = round(_star_uncertainty(cat, i, y), 2)
            c["earth_model"] = earth_model(y)
        crossings.append(c)
    valid = ~np.isnan(diff)
    closest = None
    if valid.any():
        idx = int(np.nanargmin(np.abs(diff)))
        closest = {"year": int(years[idx]), "year_label": year_label(years[idx]), "value": round(float(vals[idx]), 3),
                   "off_by": round(float(diff[idx]), 3)}
    sample = max(1, len(years) // 240)
    series = [[int(y), None if np.isnan(v) else round(float(v), 3)] for y, v in zip(years[::sample], vals[::sample])]
    out = {"star": sc.stars(cat)[i]["name"], "catalogue": cat, "quantity": quantity, "target": target, "side": side, "culmination": culmination,
           "lat": lat, "from_year": from_year, "to_year": to_year, "crossings": crossings, "closest": closest, "series": series}
    if is_deep(from_year):
        out["note"] = ("In deep time a crossing can move by thousands of years if Earth's precession phase is off; each crossing "
                       "carries the star's own error radius and the Earth-model spread at that date.")
    return out


# ---------------------------------------------------------------- look-elsewhere check
def _sky_decs(cat: str, years):
    """For each year (rows) and every star in the catalogue (columns): its declination and magnitude then."""
    years = np.atleast_1d(np.asarray(years, dtype=float))
    decs = np.empty((len(years), sc.arrays(cat)["n"]))
    mags = np.empty_like(decs)
    frames = frame(years, bias=True)
    for r, y in enumerate(years):
        pos = sc.positions(cat, y)
        decs[r] = _radec(np.einsum("ij,nj->ni", frames[r], pos["vec"]))[1]
        mags[r] = pos["vmag_then"]
    return decs, mags


@lru_cache(maxsize=64)
def _sky_at(cat: str, year: float):
    """_sky_decs for one date: a site page asks about the same few dates for every axis."""
    decs, mags = (x[0] for x in _sky_decs(cat, [year]))
    decs.flags.writeable = mags.flags.writeable = False
    return decs, mags


def stars_considered(year: float, max_vmag: float | None = None, catalogue: str | None = None) -> int:
    """How many stars `matches` looks at for a date."""
    cat = _catalogue_for(year, catalogue)
    return int(_bright_mask(cat, _sky_at(cat, float(year))[1], max_vmag)[0].sum())


def _sky_values(cat: str, years, lat, quantity, side, horizon_alt=0.0, refraction=True):
    """As _sky_decs, with the quantity's value in place of the declination."""
    decs, mags = _sky_decs(cat, years)
    return _in_blocks(decs, lat, quantity, side, horizon_alt, refraction), mags


def _in_blocks(decs, *args):
    """_quantity for a years-by-stars table, some 50,000 cells at a time so its working arrays stay small."""
    out, rows = np.empty_like(decs), max(1, 50_000 // decs.shape[1])
    for k in range(0, len(decs), rows):
        out[k:k + rows] = _quantity(decs[k:k + rows], *args)
    return out


def _bright_mask(cat, mags, max_vmag):
    if max_vmag is None:
        max_vmag = DEEP_MAX_VMAG if cat == "full" else None
    if max_vmag is None:
        return np.ones_like(mags, dtype=bool), None
    return np.nan_to_num(mags, nan=99) <= max_vmag, max_vmag


def matches(lat: float, year: float, quantity: str, value: float, tolerance: float = 1.0, side: str = "south",
            horizon_alt: float = 0.0, max_vmag: float | None = None, refraction: bool = True, catalogue: str | None = None) -> list[dict]:
    """Every catalogue star whose rising azimuth or meridian altitude lies within the tolerance of the value.
    With the full catalogue, only stars brighter than max_vmag (default 4) at that date count."""
    _check_lat(lat)
    _check_year(year)
    if quantity not in ("rising_azimuth", "meridian_altitude"):
        raise SkyError("Quantity must be 'rising_azimuth' or 'meridian_altitude'.")
    cat = _catalogue_for(year, catalogue)
    decs, mags = _sky_at(cat, float(year))
    vals = _quantity(decs, lat, quantity, side, horizon_alt, refraction)
    bright, _ = _bright_mask(cat, mags, max_vmag)
    ss = sc.stars(cat)
    hit = np.where(bright & (np.abs(vals - value) <= tolerance))[0]
    out = [{"name": ss[i]["name"], "hip": ss[i].get("hip"), "vmag": ss[i].get("vmag"),
            "vmag_then": None if math.isnan(mags[i]) else round(float(mags[i]), 2),
            "value": round(float(vals[i]), 3), "off_by": round(float(vals[i] - value), 3)} for i in hit]
    return sorted(out, key=lambda r: abs(r["off_by"]))


def nearest_pole(year: float, max_vmag: float = DEEP_MAX_VMAG) -> dict | None:
    """The star nearest the north celestial pole, out of every star at least this bright at the date."""
    _check_year(year)
    decs, mags = _sky_at("full", float(year))
    bright = np.where(np.nan_to_num(mags, nan=99) <= max_vmag)[0]
    if not len(bright):
        return None
    i = int(bright[np.argmax(decs[bright])])
    return {"name": sc.stars("full")[i]["name"], "vmag": round(float(mags[i]), 2), "from_pole_deg": round(90 - float(decs[i]), 2),
            "stars_considered": len(bright)}


def baseline_window(year: float) -> dict:
    """The period `baseline` should sample for a match at this date: its usual one, widened to hold the date;
    in deep time, one precession cycle either side."""
    if is_deep(year):
        return {"from_year": max(MIN_YEAR, year - 26_000), "to_year": min(2000.0, year + 26_000)}
    if -11999 <= year <= 2000:
        return {}
    return {"from_year": min(-11999, year), "to_year": max(2000, year)}


def baseline(lat: float, quantity: str, value: float, tolerance: float = 1.0, side: str = "south",
             from_year: float = -11999, to_year: float = 2000, step: float = 250.0, horizon_alt: float = 0.0,
             max_vmag: float | None = None, catalogue: str | None = None) -> dict:
    """How often at least one catalogue star lines up with this direction, sampled across the period.
    A high rate means a match by some bright star is expected whatever the builders intended."""
    _check_year([from_year, to_year])
    cat = _catalogue_for(from_year, catalogue)
    step = max(step, (to_year - from_year) / 400)
    years = np.arange(from_year, to_year + 1, step)
    vals, mags = _sky_values(cat, years, lat, quantity, side, horizon_alt)
    bright, limit = _bright_mask(cat, mags, max_vmag)
    hits = bright & (np.abs(vals - value) <= tolerance)
    counts = hits.sum(axis=1)
    return {"catalogue": cat, "stars_checked": int(bright.any(axis=0).sum()), "brighter_than": limit, "years_sampled": len(years),
            "share_with_a_match": round(float((counts > 0).mean()), 3), "average_matches": round(float(counts.mean()), 3),
            "from_year": from_year, "to_year": to_year, "tolerance": tolerance}


@lru_cache(maxsize=4)
def _bright_table(cat: str, years: tuple):
    """Declinations at each year (rows) of the stars bright enough to count at any of them (columns), when each one counts,
    and the magnitude limit. Most checks on file ask about the same period, so it's kept."""
    decs, mags = _sky_decs(cat, years)
    bright, limit = _bright_mask(cat, mags, None)
    some = bright.any(axis=0)
    return decs[:, some], bright[:, some], limit


def alignment_check(spec: dict) -> dict:
    """Evaluate a set of claimed alignments: for each, when it fits, how well it fits at the years in question,
    and how many other catalogue stars would fit at those years."""
    site = spec["site"]
    lat = float(site["lat"])
    tol = float(spec.get("tolerance", 1.0))
    years = [float(y) for y in spec.get("years", [])]
    from_year = float(spec.get("from_year", -13000))
    to_year = float(spec.get("to_year", 2000))
    if years and min(years) < from_year:
        from_year = max(MIN_YEAR, min(years) - 2000)
    cat = spec.get("catalogue")
    rows = []
    for t in spec["targets"]:
        quantity = t.get("quantity", "meridian_altitude")
        side = t.get("side", "auto")
        w = when(t["star"], lat, quantity, float(t["value"]), side, from_year, to_year, 25.0, catalogue=cat)
        scat, si = _resolve(t["star"], w["catalogue"])
        own = {w["star"], sc.stars(scat)[si].get("hip")}  # the two star lists can name one star differently
        at = []
        for y in years:
            v = float(quantity_series(t["star"], lat, quantity, [y], side, catalogue=scat)[0])
            others = [m["name"] for m in matches(lat, y, quantity, float(t["value"]), tol, side, catalogue=cat)
                      if m["name"] not in own and m["hip"] not in own]
            entry = {"year": y, "year_label": year_label(y), "value": None if math.isnan(v) else round(v, 2),
                     "off_by": None if math.isnan(v) else round(v - float(t["value"]), 2), "other_stars_within_tolerance": others,
                     "stars_considered": stars_considered(y, catalogue=cat)}
            if is_deep(y):
                entry["star_uncertainty_deg"] = round(_star_uncertainty(scat, si, y), 2)
                entry["earth_model"] = earth_model(y)
            at.append(entry)
        rows.append({"label": t.get("label", t["star"]), "star": w["star"], "quantity": quantity, "side": side,
                     "value": float(t["value"]), "fits_in": w["crossings"], "closest": w["closest"], "at_years": at})
    # How often would some catalogue star sit in every claimed direction at once, in a random century?
    gcat = _catalogue_for(from_year, cat)
    gstep = max(100.0, (to_year - from_year) / 600)
    grid = np.arange(from_year + 1, to_year + 1, gstep)

    def joint(jcat):
        all_hit = np.ones(len(grid), dtype=bool)
        decs, bright, limit = _bright_table(jcat, tuple(grid))
        for t in spec["targets"]:
            vals = _in_blocks(decs, lat, t.get("quantity", "meridian_altitude"), t.get("side", "auto"))
            all_hit &= (bright & (np.abs(vals - float(t["value"])) <= tol)).any(axis=1)
        return {"share_of_centuries": round(float(all_hit.mean()), 3), "centuries_sampled": len(grid), "step_years": gstep, "catalogue": jcat,
                "stars_checked": decs.shape[1], "brighter_than": limit, "matching_centuries": [year_label(y) for y in grid[all_hit]][:40]}

    return {"site": site, "tolerance": tol, "rows": rows, "joint_baseline": joint(gcat),
            "joint_baseline_full": joint("full") if gcat == "classic" else None,
            "notes": ["'Other stars within tolerance' lists catalogue stars that would fit the same direction at that date.",
                      "The joint baseline is how often some bright star fits every direction at once, by any star, in the period checked. "
                      "A low share means a simultaneous fit is unusual; it doesn't show what the builders intended.",
                      "'joint_baseline_full' is the same figure for every star to magnitude 4. More stars mean more chance fits."]}


# ---------------------------------------------------------------- the precession wheel
def _equinox_constellation(year: float) -> str:
    ra, dec = ecliptic_point_radec(0.0, year)
    return constellation(ra, dec, year)["name"]


def precession(from_year: float = -12999, to_year: float = 3000, step: float = 100.0, at: float | None = None) -> dict:
    """The celestial pole's path among the stars, and the constellation behind the March equinox Sun over time.
    Ages use the IAU constellation boundaries, which are unequal; astrological ages of equal 30-degree signs fall on other dates.
    `at` places the stars where they were at that date (in the J2000 frame), with error radii in deep time."""
    _check_year([from_year, to_year])
    years = np.append(np.arange(from_year, to_year, step), to_year)
    rp = frame(years)
    ra, dec = _radec(rp[:, 2, :])  # the pole of date, in the J2000 frame
    ages, cur, start = [], _equinox_constellation(years[0]), float(years[0])
    for y0, y1 in zip(years[:-1], years[1:]):
        nxt = _equinox_constellation(y1)
        if nxt != cur:
            lo, hi = float(y0), float(y1)
            while hi - lo > 1:
                mid = (lo + hi) / 2
                if _equinox_constellation(mid) == cur:
                    lo = mid
                else:
                    hi = mid
            edge = round(hi)
            ages.append({"constellation": cur, "from": int(start), "to": edge})
            cur, start = nxt, edge
    ages.append({"constellation": cur, "from": int(start), "to": int(years[-1])})
    for a in ages:
        a["from_label"], a["to_label"] = year_label(a["from"]), year_label(a["to"])
    epoch = 2000.0 if at is None else float(at)
    _check_year(epoch)
    cat = "full" if is_deep(epoch) else "classic"
    pos = sc.positions(cat, epoch)
    sra, sdec = _radec(pos["vec"])
    keep = np.arange(len(sra)) if cat == "classic" else np.where(np.nan_to_num(pos["vmag_then"], nan=99) <= 3.5)[0]
    unc = sc.uncertainty(cat, epoch, keep)["radius_deg"] if is_deep(epoch) else np.zeros(len(keep))
    ss = sc.stars(cat)
    stars = [{"name": ss[i]["name"], "ra": round(float(sra[i]), 3), "dec": round(float(sdec[i]), 3),
              "vmag": None if math.isnan(pos["vmag_then"][i]) else round(float(pos["vmag_then"][i]), 2),
              "uncertainty_deg": round(float(u), 2)} for i, u in zip(keep, unc)]
    return {"pole_path": [[int(y), round(float(r), 3), round(float(d), 3)] for y, r, d in zip(years, ra, dec)],
            "ecliptic_pole": [270.0, 66.5607], "ages": ages, "stars": stars, "stars_at": epoch, "stars_at_label": year_label(epoch),
            "note": "Ages use the IAU constellation boundaries, which are unequal in size. Astrological ages use equal 30° signs and fall on different dates."}
