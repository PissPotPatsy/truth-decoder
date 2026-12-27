"""How much stone weather takes, both ways: the loss to expect for an age, and the ages that suit a measured loss.

loss = Σ over climate periods [ rate × (rain / 600 mm)^b × years × share of time in the open ]

The rate is drawn from field records of dated buildings (seed/physical/erosion.json), which scatter widely, so every
answer is a 90% range from thousands of draws with a fixed seed: the same question always gets the same answer. The
model's own test record goes out with each answer. Read-only: nothing here touches a claim or its verdict."""
from __future__ import annotations

import json
import math
import threading
from functools import lru_cache
from pathlib import Path

import numpy as np

from app import materials

PATH = Path(__file__).resolve().parents[1] / "seed" / "physical" / "erosion.json"
REF_RAIN, DRIEST = 600.0, 20.0  # mm a year; drier places count as 20 in the fit
RUNS, SEED = 20_000, 20261226
OLDEST, NOW = -100_000, 2026
MATCH = 0.3  # how closely a draw must match the measured depth: a spread of 0.3 in natural logs, about 35%
GROUP = {"limestone": "carbonate", "marble": "carbonate", "sandstone": "sandstone", "granite": "hard_igneous", "andesite": "hard_igneous", "basalt": "hard_igneous", "tuff": "tuff"}
CLASSES = {"carbonate": "Limestone and marble", "soft_limestone": "Soft limestone", "sandstone": "Sandstone", "hard_igneous": "Granite, andesite and basalt", "tuff": "Volcanic tuff"}
# Which records a stone on file is worn like. "own" kinds are in the records themselves; the others are stand-ins.
WEARS_LIKE = {**GROUP, "travertine": "carbonate", "oolitic_limestone": "carbonate", "granodiorite": "hard_igneous", "gneiss": "hard_igneous", "rhyolite": "hard_igneous", "dolerite": "hard_igneous",
              "gabbro": "hard_igneous", "diorite": "hard_igneous", "porphyry": "hard_igneous", "scoria": "tuff"}
# Giza's own limestone is one of the three soft limestone records, so every stone from there is reckoned as soft, wherever it is asked about.
SOFT_STONES = ("mokattam_limestone", "great_pyramid_backing_limestone", "khafre_backing_limestone", "menkaure_backing_limestone")
NEAREST_RECORD = {"silcrete": "maryland_quartzite", "quartzite": "maryland_quartzite"}
CUT = math.exp(-1.645 ** 2 / 2)  # a date is in the 90% range when it fits at least this share (26%) as well as the best date of all: the usual likelihood-ratio cut
RANGE_RULE = f"A date is in the range when it fits at least {CUT:.0%} as well as the best date of all, the usual cut for a 90% range, so it doesn't matter which other dates you list."
SMALLEST_LOSS = 0.001  # mm
STEP = 0.2  # the search for dates moves on whenever the loss has changed by about this much, in natural logs; a match is never narrower than 0.3
TRIAL_LOSSES = (100, 300, 1000)  # mm, for the Sphinx, where nobody has measured one: shown side by side, because which date fits best depends on the figure picked
TRIAL_NOTE = "No loss has been measured for the walls or the body of the Sphinx. These three are trial figures, so you can see how the answer turns on the loss."
NEAR_KM = 400  # a rain history is used for places this close to where it was sampled

_lock = threading.Lock()
_loaded: Erosion | None = None


class ErosionError(ValueError):
    """The question can't be worked out as asked; the message says why."""


class Erosion:
    def __init__(self, data: dict):
        self.about, self.soft, self.rates = data["about"], data["soft_limestone"], data["rates"]
        self.climates, self.validation = data["climates"], data.get("validation")
        self.presets = {p["id"]: p for p in data["presets"]}
        self.climate = {c["id"]: c for c in self.climates}
        self.rate = {r["id"]: r for r in self.rates}
        for r in self.rates:
            r.setdefault("check", "unconfirmed")


def load() -> Erosion:
    global _loaded
    if _loaded is None:
        with _lock:
            if _loaded is None:
                _loaded = Erosion(json.loads(PATH.read_text(encoding="utf-8")))
    return _loaded


def forget() -> None:
    """Read the file again next time (the build script writes it in two steps)."""
    global _loaded
    _loaded = None
    fit.cache_clear()
    wear_of.cache_clear()


# ---------------------------------------------------------------- rates from the records
def mid(r: dict) -> float:
    """The middle of a record on a log scale; an upper limit alone counts as half of it."""
    return r["high"] / 2 if r.get("low") is None else math.sqrt(max(r["low"], 0.1) * r["high"])


def _log_rain(r: dict) -> float:
    return math.log10(max(r["rain"], DRIEST) / REF_RAIN)


@lru_cache(maxsize=64)
def fit(without: frozenset = frozenset()) -> tuple[dict, float, float]:
    """({kind: mean, spread, error of the mean and number of records, in log10 mm per 1,000 years}, rain exponent, its error)."""
    rows = [r for r in load().rates if r.get("fit") and r["rock"] in GROUP and r["id"] not in without]
    kinds = sorted({GROUP[r["rock"]] for r in rows})
    y = np.array([math.log10(mid(r)) for r in rows])
    x = np.zeros((len(rows), len(kinds) + 1))
    for i, r in enumerate(rows):
        x[i, kinds.index(GROUP[r["rock"]])], x[i, -1] = 1, _log_rain(r)
    c, *_ = np.linalg.lstsq(x, y, rcond=None)
    left = y - x @ c
    cov = (left @ left) / (len(rows) - len(kinds) - 1) * np.linalg.inv(x.T @ x)
    out = {}
    for j, k in enumerate(kinds):
        e = left[x[:, j] == 1]
        out[k] = {"mean": float(c[j]), "n": len(e), "sd": math.sqrt(e @ e / max(len(e) - 1, 1)), "se": math.sqrt(cov[j, j])}
    return out, float(c[-1]), math.sqrt(cov[-1, -1])


def _log_rates(kind: str, rng, n: int) -> tuple[np.ndarray, float]:
    """Draws of log10(mm per 1,000 years), and the rain those records stand for."""
    if kind == "soft_limestone":
        soft = load().soft
        rows = [load().rate[i] for i in soft["records"]]
        draws = np.mean([math.log10(mid(r)) for r in rows]) + rng.normal(0, soft["log10_sd"], n)
        return draws, REF_RAIN * 10 ** float(np.mean([_log_rain(r) for r in rows]))
    v = fit()[0][kind]
    return v["mean"] + rng.normal(0, v["se"], n) + rng.standard_t(v["n"] - 1, n) * v["sd"], REF_RAIN


def _pct(a, digits: int = 3) -> dict:
    lo, m, hi = np.percentile(a, [5, 50, 95])
    return {"p5": _sig(lo, digits), "median": _sig(m, digits), "p95": _sig(hi, digits)}


def _sig(x, digits: int = 3) -> float:
    x = float(x)
    return 0.0 if x == 0 or not math.isfinite(x) else round(x, digits - 1 - math.floor(math.log10(abs(x))))


def say_year(y: float) -> str:
    """-3000 is "3000 BC". There is no year 0, so 0 reads as 1 BC."""
    n = round(y)
    return f"AD {n}" if n > 0 else f"{max(-n, 1):,} BC" if n <= -10_000 else f"{max(-n, 1)} BC"


# ---------------------------------------------------------------- the test record
def _tested(r: dict, n: int) -> tuple[np.ndarray, int]:
    """Rates foreseen for one record from the records of other places only."""
    place = r.get("place") or r["id"]
    kinds, b, b_err = fit(frozenset(x["id"] for x in load().rates if x.get("fit") and (x.get("place") or x["id"]) == place))
    v, rng = kinds[GROUP[r["rock"]]], np.random.default_rng([SEED, load().rates.index(r)])
    return 10 ** (v["mean"] + rng.normal(0, v["se"], n) + rng.standard_t(max(v["n"] - 1, 2), n) * v["sd"] + rng.normal(b, b_err, n) * _log_rain(r)), v["n"]


def validate() -> dict:
    """Every structure of known age, foreseen from the others. Misses are kept."""
    rows = []
    for r in (r for r in load().rates if r.get("tested_as")):
        draws, used = _tested(r, 40_000)
        ka, m = r["years"] / 1000, mid(r)
        p5, p50, p95 = np.percentile(draws, [5, 50, 95])
        ages = _pct(m * ka / draws * 1000)
        rows.append({"structure": r["tested_as"], "rate_id": r["id"], "rock": r["rock"], "years": r["years"], "measured_mm": {"low": r.get("low") and _sig(r["low"] * ka), "mid": _sig(m * ka), "high": _sig(r["high"] * ka)},
                     "foreseen_mm": {"p5": _sig(p5 * ka), "median": _sig(p50 * ka), "p95": _sig(p95 * ka)}, "inside": bool(p5 <= m <= p95), "times_off": _sig(max(p50 / m, m / p50)),
                     "direction": "too high" if p50 > m else "too low", "age_from_loss": ages, "records_used": used})
    inside, off = 0, []
    fitted = [r for r in load().rates if r.get("fit") and r["rock"] in GROUP]
    for r in fitted:
        p5, p50, p95 = np.percentile(_tested(r, 8000)[0], [5, 50, 95])
        inside, off = inside + bool(p5 <= mid(r) <= p95), [*off, abs(math.log10(p50 / mid(r)))]
    return {"results": rows, "inside": sum(r["inside"] for r in rows), "total": len(rows), "typical_times_off": _sig(float(np.median([r["times_off"] for r in rows]))),
            "all_inside": inside, "all_total": len(fitted), "all_typical_times_off": _sig(10 ** float(np.median(off)))}


def records_of(kind: str) -> int:
    return len(load().soft["records"]) if kind == "soft_limestone" else fit()[0][kind]["n"]


def record(*kinds: str) -> dict:
    """The test record in a line or two, for every answer. A kind of stone that no test structure is made of is said to be untested."""
    v = load().validation
    tested = {GROUP[r["rock"]] for r in v["results"]}
    blind = [k for k in dict.fromkeys(kinds) if k not in tested]
    untested = " ".join(f"{CLASSES[k]}: its rate has not been tested. All {records_of(k)} field records went into it, so nothing was left to check it against."
                        + (" Reckoned as ordinary limestone, soft stone came out far too slow, so it has its own rate." if k == "soft_limestone" else "") for k in blind)
    if blind and len(blind) == len(set(kinds)):
        return {"inside": None, "total": 0, "untested": blind, "text": untested}
    worst = max(v["results"], key=lambda r: r["times_off"])
    others = f"{untested} The other stones: t" if blind else "T"
    return {"inside": v["inside"], "total": v["total"], "untested": blind, "typical_times_off": v["typical_times_off"], "worst": {k: worst[k] for k in ("structure", "times_off", "direction")},
            "text": f"{others}ested on {v['total']} structures of known age: {v['inside']} fell inside the 90% range. A typical miss for them is a factor of {v['typical_times_off']:.1f} (over all {v['all_total']} field records, {v['all_typical_times_off']:.1f}); the worst, the {worst['structure']}, came out {worst['times_off']:.0f} times {worst['direction']}."}


# ---------------------------------------------------------------- the sums
def _at(periods: list[dict], year: float) -> int:
    """The period a year falls in, or the nearest one when the list has a gap."""
    return min(range(len(periods)), key=lambda i: max(periods[i]["from"] - year, year - periods[i]["to"], 0))


def kind_of(stone: dict) -> tuple[str | None, bool]:
    """(which records a stone wears like, whether they include its own rock)."""
    if stone["id"] in SOFT_STONES:
        return "soft_limestone", True
    return WEARS_LIKE.get(stone["rock"]), stone["rock"] in GROUP


def _kind(q: dict) -> tuple[str, dict | None, list[str]]:
    stone, notes = materials.load().stone.get(q.get("stone") or "") or materials.find(q.get("stone")), []
    kind = q.get("rate_class")
    if kind and kind not in CLASSES:
        raise ErosionError(f"There's no kind of stone called '{kind}' here. Use one of: {', '.join(CLASSES)}.")
    if kind:
        return kind, stone, notes
    if stone is None and (ask := materials.unsure(q.get("stone"))):
        raise ErosionError(ask)
    if q.get("stone") and stone is None:
        raise ErosionError(f"No stone on file matches '{str(q['stone'])[:80]}'. See /api/materials, or give your own rate.")
    if stone is None:
        raise ErosionError("Choose a stone, or give your own rate in mm per 1,000 years.")
    kind, own = kind_of(stone)
    if kind is None:
        raise ErosionError(f"No field record of wear is on file for {stone['rock'].replace('_', ' ')}. Give your own rate in mm per 1,000 years to use the sums.")
    if not own:
        notes.append(f"No field record for {stone['rock'].replace('_', ' ')}: the rates are those of {CLASSES[kind].lower()}, an estimate from a similar stone.")
    return kind, stone, notes


def _turns(periods: list[dict]) -> list[float]:
    """The years where one period hands over to the next. A gap is shared between its neighbours, so it turns in the middle."""
    rows = sorted(periods, key=lambda p: p["from"])
    return [(a["to"] + b["from"]) / 2 for a, b in zip(rows, rows[1:])]


def _apart(periods: list[dict]) -> None:
    rows = sorted(periods, key=lambda p: (p["from"], p["to"]))
    for p in rows:
        if p["from"] >= p["to"]:
            raise ErosionError(f"Each period must start before it ends: {say_year(p['from'])} to {say_year(p['to'])} doesn't.")
    for a, b in zip(rows, rows[1:]):
        if a["to"] > b["from"]:
            raise ErosionError(f"Two periods overlap: {say_year(a['from'])} to {say_year(a['to'])}, and {say_year(b['from'])} to {say_year(b['to'])}. Each year can be in only one.")


class _Past:
    """What weather has taken between any year and the end, for every draw. It is cut only where the rain or the cover
    changes, never at the years asked about, so asking about one year can't move the answer for another."""

    def __init__(self, end: float, turns: list[float], step):
        self.cuts = sorted({OLDEST, end, *(t for t in turns if OLDEST < t < end)}, reverse=True)
        self.each = [step((new + old) / 2) for new, old in zip(self.cuts, self.cuts[1:])]  # (loss before the rate, years in the open, rain on the face) per year
        self.sums = [tuple(np.zeros(RUNS) for _ in range(3))]
        for new, old, each in zip(self.cuts, self.cuts[1:], self.each):
            self.sums.append(tuple(total + (new - old) * x for total, x in zip(self.sums[-1], each)))

    def since(self, year: float, what: int = 0) -> np.ndarray:
        i = next(i for i, old in enumerate(self.cuts[1:]) if year >= old)
        return self.sums[i][what] + (self.cuts[i] - year) * self.each[i][what]

    def years(self, per_year: np.ndarray, kernel) -> list[float]:
        """Years worth trying, youngest first: close together where the loss changes fast, far apart where it hardly moves.
        A few draws are enough to leave out the years whose fit is next to nothing."""
        few = slice(None, None, RUNS // 200)
        rate = per_year[few]
        tried, logs, rough = [], [], []
        for i, (new, old) in enumerate(zip(self.cuts, self.cuts[1:])):
            span = new - old
            back = np.geomspace(min(1e-6 if i == 0 else 1e-3, span / 2), span, 220 if i == 0 else 130)
            mm = (self.sums[i][0][few][:, None] + self.each[i][0][few][:, None] * back) * rate[:, None]
            tried.append(new - back)
            logs.append(np.percentile(np.log(np.maximum(mm, 1e-9)), [5, 50, 95], axis=0))
            rough.append(kernel(mm).mean(axis=0))
        tried, logs, rough = np.concatenate(tried), np.concatenate(logs, axis=1), np.concatenate(rough)
        keep, last = [0], logs[:, 0]
        for j in range(1, len(tried)):
            if j == len(tried) - 1 or np.abs(logs[:, j + 1] - last).max() > STEP:
                keep.append(j)
                last = logs[:, j]
        hopeless = rough.max() / 1000
        return [float(tried[j]) for j in keep if rough[j] > hopeless or j in (0, len(tried) - 1)]


def _ages(past: _Past, per_year: np.ndarray, measured: list | tuple) -> dict:
    """Which years suit a loss. The best year is looked for all the way back to the oldest the app allows, whatever dates
    are on offer, and a year is in when it fits at least CUT as well as that one."""
    if not 0 < measured[0] <= measured[1]:
        raise ErosionError("The measured loss needs two numbers above 0, the lower one first.")
    if measured[0] < SMALLEST_LOSS:
        raise ErosionError(f"The measured loss needs to be at least {SMALLEST_LOSS} mm.")
    log_m = math.log(measured[0]) / 2 + math.log(measured[1]) / 2
    width = max(MATCH, math.log(measured[1] / measured[0]) / (2 * 1.645))
    m = math.exp(log_m)

    def kernel(mm: np.ndarray) -> np.ndarray:
        z = (np.log(np.maximum(mm, 1e-9)) - log_m) / width
        return np.exp(-0.5 * z * z)

    def suits(year: float) -> float:
        return float(np.mean(kernel(per_year * past.since(year))))

    most = per_year * past.since(OLDEST)
    if not most.any():
        return {"m": m, "fit": lambda _y: 0.0, "age": None, "note": "The stone was covered the whole time in these sums, so weather took nothing and no date suits a loss."}
    if np.mean(most >= m * math.exp(-1.645 * width)) < 0.01:
        return {"m": m, "fit": lambda _y: 0.0, "age": None,
                "note": f"The model can't reach this loss: even from {say_year(OLDEST)}, fewer than 1 run in 100 comes near it, so it gives no age. The stone may wear faster than the records here, or the loss may not be weathering."}

    years = past.years(per_year, kernel)
    fits = [suits(y) for y in years]
    top = max(fits)
    best, peak = 0.0, years[0]
    for i, f in enumerate(fits):  # home in on every summit that could be the highest
        if f < 0.95 * top or f < max(fits[max(i - 1, 0)], fits[min(i + 1, len(fits) - 1)]):
            continue
        old, new = years[min(i + 1, len(years) - 1)], years[max(i - 1, 0)]
        found = max((f, years[i]), *((suits(y), y) for y in np.linspace(old, new, 9)))
        half = (new - old) / 8
        for _ in range(4):
            half /= 2
            found = max(found, *((suits(y), y) for y in (max(found[1] - half, OLDEST), min(found[1] + half, years[0]))))
        if found[0] > best:
            best, peak = found

    def fit(year: float) -> float:
        return min(suits(year) / best, 1.0)

    def edge(inside: float, outside: float) -> float:
        while abs(inside - outside) > 0.2:
            half = (inside + outside) / 2
            inside, outside = (half, outside) if fit(half) >= CUT else (inside, half)
        return inside

    within = [i for i, f in enumerate(fits) if f / best >= CUT] or [min(range(len(years)), key=lambda i: abs(years[i] - peak))]
    first, last = within[-1], within[0]
    oldest = years[first] if first == len(years) - 1 else edge(years[first], years[first + 1])
    youngest = years[last] if last == 0 else edge(years[last], years[last - 1])
    open_ended = first == len(years) - 1
    return {"m": m, "fit": fit, "age": {"from": round(oldest), "to": round(youngest), "best": round(peak), "tried_from": OLDEST, "tried_to": round(past.cuts[0]), "reaches_oldest": open_ended},
            "note": f"Dates before {say_year(OLDEST)} would fit too: wear alone sets no upper limit on the age here." if open_ended else None}


def run(q: dict) -> dict:
    """One question: {stone | rate_class | rate, region | rain, exposure, starts, measured_mm, trial_mm, process, runoff, buried_share, end_year}.
    try_from and try_to only set the years drawn in "curve"."""
    lib, notes, stone, kind = load(), [], None, None
    year = lambda y: -1 if y == 0 else y  # noqa: E731
    end = NOW if q.get("end_year") is None else year(q["end_year"])
    starts = [{**s, "year": year(s["year"])} for s in q.get("starts") or []]
    if not starts:
        raise ErosionError("Give at least one starting date.")
    if q.get("end_year") == 0 or q.get("try_from") == 0 or any(s["year"] == 0 for s in q["starts"]):
        notes.append("There is no year 0, so it was read as 1 BC.")
    if any(s["year"] >= end for s in starts):
        raise ErosionError(f"Every starting date must be before the end year, {say_year(end)}.")
    if any(s["year"] < OLDEST for s in starts):
        raise ErosionError(f"Dates run back to {say_year(OLDEST)}.")
    own_rate = q.get("rate")
    if own_rate:
        if not 0 < own_rate[0] <= own_rate[1]:
            raise ErosionError("Your own rate needs two numbers above 0, the lower one first.")
    else:
        kind, stone, more = _kind(q)
        notes += more
    region = q.get("region")
    if region and region not in lib.climate:
        raise ErosionError(f"There's no region called '{region}'. See /api/erosion for the list.")
    rain = q.get("rain") or (lib.climate[region]["slices"] if region else [])
    by_rain = q.get("process") == "rain"
    if by_rain and not rain:
        raise ErosionError("A rain-led sum needs a region or your own rain history.")
    if rain and min(s["year"] for s in starts) < min(r["from"] for r in rain):
        notes.append("The rain history starts later than your oldest date, so its first period was used for the time before.")
    if not rain:
        notes.append("No rain history given, so the rate was used as it is.")
    for r in rain:
        if not 0 <= r["low"] <= r["typical"] <= r["high"]:
            raise ErosionError("Each rain period needs low, typical and high figures in that order, 0 or more.")
    exposure = q.get("exposure") or []
    if not exposure:
        notes.append("Taken to stand fully in the open all the time.")
    if any(p["low"] > p["high"] for p in exposure):
        raise ErosionError("In each period the lowest share in the open can't be above the highest.")
    _apart(rain)
    _apart(exposure)
    runoff, buried = q.get("runoff") or 1.0, q.get("buried_share") or 0.0
    try_from = year(q["try_from"]) if q.get("try_from") is not None else min(-12_000, *(s["year"] for s in starts))
    try_to = min(end - 1, end - 100 if q.get("try_to") is None else q["try_to"])
    if try_from >= try_to:
        raise ErosionError("The oldest date to try must be before the youngest one.")

    rng = np.random.default_rng(SEED)
    if own_rate:
        lo, hi = math.log10(own_rate[0]), math.log10(own_rate[1])
        log_rate, ref = rng.normal((lo + hi) / 2, (hi - lo) / (2 * 1.645), RUNS), REF_RAIN
    else:
        log_rate, ref = _log_rates(kind, rng, RUNS)
        log_rate = np.clip(log_rate, -1, 3.7)  # never above 5,000 mm in 1,000 years
    b = rng.uniform(0.5, 1, RUNS) if by_rain else rng.normal(0, 0.2, RUNS)
    fall = [(rng.triangular(r["low"], r["typical"], r["high"], RUNS) if r["high"] > r["low"] else np.full(RUNS, float(r["low"]))) * runoff for r in rain]
    fall = [np.maximum(x, 0.01) for x in fall]
    pull = [np.exp(b * np.log(x / ref)) for x in fall]
    open_ = [rng.uniform(e["low"], e["high"], RUNS) if e["high"] > e["low"] else np.full(RUNS, float(e["low"])) for e in exposure]
    per_year = 10 ** log_rate / 1000
    ones = np.ones(RUNS)

    def step(when: float, cover: bool = True) -> tuple:
        share = open_[_at(exposure, when)] if exposure and cover else ones
        i = _at(rain, when) if rain else None
        return (share + (1 - share) * buried) * (1.0 if i is None else pull[i]), share, ones * 0 if i is None else share * fall[i]

    past = _Past(end, [*_turns(rain), *_turns(exposure)], step)
    carbonate = kind in ("carbonate", "soft_limestone")
    measured = q.get("measured_mm")
    suited = _ages(past, per_year, measured) if measured else None
    trials = [(mm, _ages(past, per_year, [mm, mm])) for mm in q.get("trial_mm") or []]
    judged = lambda found, y: {"fit": _sig(f := found["fit"](y)), "inside": bool(found["age"]) and f >= CUT}  # noqa: E731
    rows = []
    for s in starts:
        mm, y = per_year * past.since(s["year"]), past.since(s["year"], 1)
        row = {"year": s["year"], "label": s.get("label"), "side": s.get("side"), "loss_mm": _pct(mm), "open_years": _pct(y, 4),
               "rain_only_mm": _pct(past.since(s["year"], 2) * lib.about["rain_only"]["um_per_m"] / 1e6, 2) if carbonate and rain else None}
        if measured:
            row["reach"] = _sig(np.mean(mm >= suited["m"]), 2)
            row["rate_needed"] = _sig(suited["m"] / row["open_years"]["median"] * 1000) if row["open_years"]["median"] else None
            row.update(judged(suited, s["year"]))
        rows.append(row)
    curve = [{"year": round(float(y)), **_pct(per_year * past.since(float(y)))} for y in np.linspace(try_from, try_to, 40)]
    here = _Past(end, _turns(rain), lambda when: step(when, cover=False)) if exposure else past
    rate = {"mm_per_1000_years": _pct(per_year * 1000), "here_per_1000_years": _pct(per_year * here.since(end - 1000)) if end - 1000 >= OLDEST else None, "kind": kind, "name": "Your own rate" if own_rate else CLASSES[kind],
            "stone": stone and {"id": stone["id"], "name": stone["name"]}, "records": 0 if own_rate else records_of(kind), "note": lib.soft["note"] if kind == "soft_limestone" else None}
    compared = []
    for mm, found in trials:
        fits = [{"year": s["year"], "label": s.get("label"), "side": s.get("side"), **judged(found, s["year"])} for s in starts]
        compared.append({"loss_mm": mm, "starts": fits, "favours": max(fits, key=lambda x: x["fit"])["year"] if found["age"] else None, "age": found["age"], "age_note": found["note"]})
    return {"rate": rate, "region": region and {"id": region, "name": lib.climate[region]["name"]}, "process": "rain" if by_rain else "any", "end_year": end, "starts": rows, "curve": curve,
            "age": suited and suited["age"], "age_note": suited and suited["note"], "trials": compared, "range_rule": RANGE_RULE,
            "measured_mm": measured, "notes": notes, "validation": record(kind) if kind else {"inside": None, "total": 0, "untested": [], "text": "This is your own rate, so the app has nothing to test it against."}, "cannot_settle": cannot_settle(), "limits": lib.about["limits"], "range": "90%"}


def example_findings(p: dict) -> dict:
    """What the Sphinx example shows, in words, with every figure worked out here. The build writes it into the example."""
    q = {k: p[k] for k in ("rate_class", "region", "process", "exposure", "starts")}
    by_year = lambda rows: {s["year"]: s for s in rows}  # noqa: E731
    now, then = by_year(run({**q, "measured_mm": [1000, 1000]})["starts"]), by_year(run({**q, "measured_mm": [1000, 1000], "end_year": -1400})["starts"])
    wash = sorted(s["rain_only_mm"]["median"] for y, s in now.items() if y < -2500)
    top = max(s["rain_only_mm"]["p95"] for s in now.values())
    trials = run({**q, "trial_mm": TRIAL_LOSSES})["trials"]
    lean = lambda t: by_year(t["starts"])[-7000]["fit"] / by_year(t["starts"])[-2500]["fit"]  # noqa: E731
    low, high = float(TRIAL_LOSSES[0]), float(TRIAL_LOSSES[-1])  # the loss at which both dates fit equally well
    for _ in range(8):
        half = math.sqrt(low * high)
        low, high = (half, high) if lean(run({**q, "trial_mm": [half]})["trials"][0]) < 1 else (low, half)
    leans = [f"{t['loss_mm']:,} mm suits {say_year(t['favours'])} best" for t in trials]
    every = all(s["inside"] for t in trials for s in t["starts"])
    return {"can_settle": [
        f"Clean rain falling straight on the face is too weak in every chronology: about {now[-2500]['rain_only_mm']['median']:g} mm since 2500 BC and about {wash[0]:g} to {wash[-1]:g} mm (up to {top:g}) for the older dates. Rain could only do deep work as gathered run-off, or by loosening grains.",
        f"About {now[-2500]['rate_needed']:g} mm in 1,000 years would be needed for 1 m of loss since 2500 BC, and about {now[-7000]['rate_needed']:g} for a 7000 BC start. A 1960 study's 200 for the Great Pyramid sits nearer the second, but the time it averages over is unclear.",
        f"If 1 m was already gone by 1400 BC, the sums favour a 7000 BC start over 2500 BC by about {then[-7000]['fit'] / then[-2500]['fit']:.0f} times. This is a real point for the older side, if that depth is measured and if the stone was open all that time."],
        "cannot_settle": [
        f"The date. No loss has been measured, and the three trial losses lean different ways: of the dates compared, {', '.join(leans[:-1])} and {leans[-1]}." + (" Every date compared stays inside the 90% range each time." if every else ""),
        f"A 7000 BC start fits {lean(trials[0]):#.2g}, {lean(trials[1]):#.2g} and {lean(trials[2]):#.2g} times as well as 2500 BC at {trials[0]['loss_mm']:g}, {trials[1]['loss_mm']:g} and {trials[2]['loss_mm']:,} mm. The two fit equally well at about {round((low + high) / 2, -1):g} mm. All of that is less than the doubt in the rate itself.",
        "Whether hollows and fissures were dissolved in the rock long ago (karst) and laid open by quarrying (Gauri), or cut by later run-off (Schoch, Reader).",
        "How much sand cover protected or harmed the stone."]}


def cannot_settle() -> list[str]:
    return ["A date by itself. One stone can wear ten times faster than its neighbour, so depth alone can't pin down an age.",
            "Whether hollows and channels are older than the building: water may have opened them in the rock before anyone cut it.",
            "How long sand or a casing covered the stone, unless someone finds out separately."]


# ---------------------------------------------------------------- a stone, and a site's stones
def region_near(lat, lon) -> dict | None:
    if lat is None or lon is None:
        return None
    def km(c):
        a = math.sin(math.radians(c["lat"] - lat) / 2) ** 2 + math.cos(math.radians(lat)) * math.cos(math.radians(c["lat"])) * math.sin(math.radians(c["lon"] - lon) / 2) ** 2
        return 12742 * math.asin(math.sqrt(a))
    near = min(load().climates, key=km)
    return near if km(near) <= NEAR_KM else None


@lru_cache(maxsize=512)
def wear_of(kind: str, region: str | None = None, starts: tuple = ()) -> dict:
    """Wear in the open: per 1,000 years, and since each start (year, label, side)."""
    r = run({"rate_class": kind, "region": region, "starts": [{"year": NOW - 1000}, *({"year": y, "label": n, "side": s} for y, n, s in starts)]})
    return {"per_1000_years": r["starts"][0]["loss_mm"], "since": [{k: s[k] for k in ("year", "label", "side", "loss_mm")} for s in r["starts"][1:]]}


def dates_of(detail: dict) -> tuple:
    """A site's own dates as starting points, the alternative ones first: ((year, label, side), ...)."""
    found = [(d, "alternative") for d in detail.get("alternative_dates") or []] + [(detail.get("mainstream_date") or {}, "mainstream")]
    out = []
    for d, side in found:
        y = d.get("from_year") if d.get("from_year") is not None else d.get("to_year")
        if y is not None and OLDEST <= y < NOW:
            out.append((round(y), ", ".join(filter(None, [d.get("label"), d.get("proposed_by")])), side))
    return tuple(dict.fromkeys(out))[-7:]


def wear(stone_id: str, region: str | None = None, starts: tuple = ()) -> dict:
    """What weather takes from one stone, or why that isn't known."""
    stone = materials.load().stone[stone_id]
    kind, own = kind_of(stone)
    if kind:
        return {**wear_of(kind, region, starts), "kind": kind, "estimate": True, "records": records_of(kind),
                "note": f"Reckoned as {CLASSES[kind].lower()}, from {records_of(kind)} dated records" + ("." if own else ": an estimate from a similar stone.")}
    near = load().rate.get(NEAREST_RECORD.get(stone["rock"], ""))
    note = "No field record of wear is on file for this material."
    if near:
        note = f"No field record of wear is on file for this stone. The nearest is {near['stone']} at {near['location']}: at most {near['high']:g} mm in 1,000 years, one record."
    return {"per_1000_years": None, "since": [], "kind": None, "estimate": True, "records": 0, "note": note}


def info() -> dict:
    """Everything the page needs to ask a question: presets, rain histories, records and the test record."""
    lib = load()
    classes = [{"id": k, "name": n, "records": records_of(k), "record": record(k)["text"], **({"note": lib.soft["note"]} if k == "soft_limestone" else {}), "per_1000_years": wear_of(k)["per_1000_years"]}
               for k, n in CLASSES.items()]
    presets = [{**p, "trial_losses_mm": list(TRIAL_LOSSES), "trial_note": TRIAL_NOTE} if p["id"] == "sphinx" else p for p in lib.presets.values()]
    return {"about": lib.about, "classes": classes, "climates": lib.climates, "presets": presets, "rates": lib.rates, "validation": lib.validation, "record": record(), "cannot_settle": cannot_settle()}
