"""Earth's orientation in deep time, from Laskar's numerical solutions.

The precession model the sky engine uses for recent dates (Vondrák, Capitaine and Wallace 2011, through ERFA) is
built for +/-200,000 years. For older dates, the orientation of Earth's axis comes from Laskar's numerical solutions,
the standard in paleoclimate work:
- La2004 (Laskar et al. 2004): obliquity and the longitude of perihelion measured from the moving equinox.
- La2010a (Laskar et al. 2011): the orbit's plane and perihelion in a fixed (invariant) frame.
Together they fix the equinox and the pole of each date relative to the stars. The rotation from the J2000 frame
to each date is built from the two solutions, sampled every 1,000 years and interpolated with cubic splines.

Between 15,000 BC and 25,000 BC the two models are blended, so results don't jump. The spread between published
models (Vondrák 2011 where it applies, La2004, and La93 with and without tidal dissipation) is reported as the
Earth-model uncertainty for each date.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import erfa
import numpy as np
from scipy.interpolate import CubicSpline
from scipy.spatial.transform import Rotation

DEEP = Path(__file__).resolve().parent.parent / "seed" / "deep"
DEEP_MIN_YEAR = -999_999           # 1,000,000 BC: the start of the data shipped with the app
VONDRAK_LIMIT = -198_000           # the IAU-linked model is built for +/-200,000 years
BLEND_FROM, BLEND_TO = -15_000.0, -25_000.0
SOLUTIONS = {
    "la2004": ("la2004_insol.txt", "La2004 (Laskar et al. 2004)"),
    "la93_11": ("la93_11_insol.txt", "La93 with tidal dissipation (Laskar et al. 1993)"),
    "la93_01": ("la93_01_insol.txt", "La93 without tidal dissipation (Laskar et al. 1993)"),
}


def _table(name: str, ncols: int) -> np.ndarray:
    rows = []
    for line in (DEEP / name).read_text(encoding="utf-8").splitlines():
        if line.startswith("#") or not line.strip():
            continue
        rows.append([float(x) for x in line.split()[:ncols]])
    return np.array(rows)


@lru_cache(maxsize=4)
def _splines(solution: str = "la2004"):
    """Cubic splines, against time in kyr, of the equinox and pole of date in the invariant frame, plus obliquity."""
    insol = _table(SOLUTIONS[solution][0], 4)
    orbit = _table("la2010a_orbit.txt", 7)
    n = min(len(insol), len(orbit))
    insol, orbit = insol[:n][::-1], orbit[:n][::-1]  # ascending time
    if not np.allclose(insol[:, 0], orbit[:, 0]):
        raise RuntimeError("The deep-time tables are misaligned.")
    t, eps, pibar = insol[:, 0], insol[:, 2], insol[:, 3]
    k, h, q, p = orbit[:, 3], orbit[:, 4], orbit[:, 5], orbit[:, 6]
    inc, node, varpi = 2 * np.arcsin(np.hypot(q, p)), np.arctan2(p, q), np.arctan2(h, k)
    normal = np.stack([np.sin(inc) * np.sin(node), -np.sin(inc) * np.cos(node), np.cos(inc)], 1)
    w = varpi - node
    cw, sw, cn, sn, ci, si = np.cos(w), np.sin(w), np.cos(node), np.sin(node), np.cos(inc), np.sin(inc)
    perihelion = np.stack([cn * cw - sn * ci * sw, sn * cw + cn * ci * sw, si * sw], 1)
    # The equinox lies `pibar` behind the perihelion, measured in the orbit plane of date.
    equinox = perihelion * np.cos(pibar)[:, None] - np.cross(normal, perihelion) * np.sin(pibar)[:, None]
    pole = normal * np.cos(eps)[:, None] + np.cross(normal, equinox) * np.sin(eps)[:, None]
    return {"t": t, "equinox": CubicSpline(t, equinox), "pole": CubicSpline(t, pole), "eps": CubicSpline(t, eps),
            "equinox0": equinox[-1], "pole0": pole[-1]}


def _frame_rows(equinox, pole):
    pole = pole / np.linalg.norm(pole, axis=-1, keepdims=True)
    equinox = equinox - pole * np.sum(equinox * pole, axis=-1, keepdims=True)
    equinox = equinox / np.linalg.norm(equinox, axis=-1, keepdims=True)
    return np.stack([equinox, np.cross(pole, equinox), pole], axis=-2)


def laskar_matrix(years, solution: str = "la2004") -> np.ndarray:
    """Rotation from the J2000 mean equator and equinox to the mean equator and equinox of date (n, 3, 3)."""
    s = _splines(solution)
    t = (np.atleast_1d(np.asarray(years, dtype=float)) - 2000.0) / 1000.0
    if np.any(t < s["t"][0] - 1e-9) or np.any(t > 1e-6):
        raise ValueError("Laskar's solution is loaded for the last million years only.")
    rows_t = _frame_rows(s["equinox"](t), s["pole"](t))
    rows_0 = _frame_rows(s["equinox0"], s["pole0"])
    return np.einsum("nij,kj->nik", rows_t, rows_0)


def laskar_obliquity(years, solution: str = "la2004") -> np.ndarray:
    t = (np.atleast_1d(np.asarray(years, dtype=float)) - 2000.0) / 1000.0
    return np.degrees(_splines(solution)["eps"](t))


def _vondrak(years):
    return np.atleast_3d(erfa.ltp(np.atleast_1d(np.asarray(years, dtype=float)))).reshape(-1, 3, 3)


def _vondrak_obliquity(years):
    years = np.atleast_1d(np.asarray(years, dtype=float))
    rp = _vondrak(years)
    pole = np.atleast_2d(erfa.ltpecl(years)).reshape(-1, 3)
    return np.degrees(np.arccos(np.clip(np.einsum("nij,nj->ni", rp, pole)[:, 2], -1, 1)))


def _weight(years):
    """0 where the recent model applies, 1 where Laskar's applies, linear in between."""
    y = np.atleast_1d(np.asarray(years, dtype=float))
    return np.clip((BLEND_FROM - y) / (BLEND_FROM - BLEND_TO), 0.0, 1.0)


def frame(years) -> np.ndarray:
    """The engine's rotation from J2000 to the mean frame of each date (no ICRS frame bias)."""
    y = np.atleast_1d(np.asarray(years, dtype=float))
    w = _weight(y)
    out = np.empty((len(y), 3, 3))
    recent, deep, mix = w == 0, w == 1, (w > 0) & (w < 1)
    if recent.any():
        out[recent] = _vondrak(y[recent])
    if deep.any():
        out[deep] = laskar_matrix(y[deep])
    if mix.any():
        rv, rl = _vondrak(y[mix]), laskar_matrix(y[mix])
        rel = Rotation.from_matrix(np.einsum("nji,njk->nik", rv, rl)).as_rotvec()
        out[mix] = np.einsum("nij,njk->nik", rv, Rotation.from_rotvec(w[mix][:, None] * rel).as_matrix())
    return out


def obliquity(years) -> np.ndarray:
    y = np.atleast_1d(np.asarray(years, dtype=float))
    w = _weight(y)
    out = np.empty(len(y))
    if (w < 1).any():
        out[w < 1] = _vondrak_obliquity(y[w < 1])
    if (w > 0).any():
        lk = laskar_obliquity(y[w > 0])
        out[w > 0] = np.where(w[w > 0] == 1, lk, (1 - w[w > 0]) * out[w > 0] + w[w > 0] * lk)
    return out


def _angle(a, b) -> np.ndarray:
    """Rotation angle (degrees) between two stacks of rotation matrices."""
    rel = np.einsum("nji,njk->nik", a, b)
    return np.degrees(np.arccos(np.clip((np.trace(rel, axis1=1, axis2=2) - 1) / 2, -1, 1)))


def earth_model_spread(years) -> dict:
    """How far published models of Earth's orientation disagree at each date, as a rotation angle in degrees.
    Two effects are measured separately:
    - flattening: the IAU-linked model (Vondrák 2011) assumes Earth's flattening keeps changing at today's measured rate;
      Laskar's solutions hold it fixed. Measured as the rotation between the two, where the IAU model applies.
    - tides: La93 with and without tidal dissipation, which differ only in how tides slow Earth's spin.
    Stars can shift by up to the total between models. Beyond 198,000 years the flattening effect can't be measured,
    so the total understates the real uncertainty there."""
    y = np.atleast_1d(np.asarray(years, dtype=float))
    flattening, tides = np.zeros(len(y)), np.zeros(len(y))
    past = y <= 2000.0
    both = past & (y >= VONDRAK_LIMIT)
    if both.any():
        flattening[both] = _angle(_vondrak(y[both]), laskar_matrix(y[both]))
    if past.any():
        tides[past] = _angle(laskar_matrix(y[past], "la93_01"), laskar_matrix(y[past], "la93_11"))
    trend = np.minimum(FLATTENING_TREND * ((2000.0 - y) / 1000.0) ** 2, 180.0)  # half a circle: the sky could face any way
    return {"degrees": flattening + tides, "flattening": flattening, "tides": tides,
            "flattening_measured": y >= VONDRAK_LIMIT, "flattening_if_trend_continued": np.where(y < VONDRAK_LIMIT, trend, flattening)}


def _fit_flattening_trend() -> float:
    """Degrees per kyr^2: the flattening disagreement grows about quadratically; fitted over 50,000-198,000 years."""
    y = np.linspace(-48_000, VONDRAK_LIMIT, 40)
    f = _angle(_vondrak(y), laskar_matrix(y))
    t2 = ((2000.0 - y) / 1000.0) ** 2
    return float(np.sum(f * t2) / np.sum(t2 * t2))


FLATTENING_TREND = _fit_flattening_trend()

SOURCES = [
    "Laskar, J. et al. 2004, A long-term numerical solution for the insolation quantities of the Earth, A&A 428, 261 (La2004).",
    "Laskar, J., Fienga, A., Gastineau, M. and Manche, H. 2011, La2010: a new orbital solution for the long-term motion of the Earth, A&A 532, A89.",
    "Laskar, J., Joutel, F. and Boudin, F. 1993, Orbital, precessional and insolation quantities for the Earth from -20 Myr to +10 Myr, A&A 270, 522 (La93).",
    "Vondrák, J., Capitaine, N. and Wallace, P. 2011, New precession expressions, valid for long time intervals, A&A 534, A22.",
    "Data: Astronomical Solutions for Earth Paleoclimates, IMCCE, http://vo.imcce.fr/insola/earth/online/earth/earth.html",
]
