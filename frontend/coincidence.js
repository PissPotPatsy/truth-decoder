/* The coincidence test: how often would numbers of similar size "encode" the same constants by chance?
   Observed: which target constants the measurements match under the allowed rules.
   Null model: replace every measurement with a random value within a factor `spread` of it (log-uniform),
   apply the same rules, and count matches. The p-value is the share of random sets that do at least as well.
   Runs in the browser, in a Web Worker and in Node (for tests and the command line), so it never touches the page. */
(function (root) {
  const DEFAULT_TARGETS = [
    { name: "pi", value: Math.PI }, { name: "phi (golden ratio)", value: (1 + Math.sqrt(5)) / 2 },
    { name: "e", value: Math.E }, { name: "square root of 2", value: Math.SQRT2 },
    { name: "square root of 3", value: Math.sqrt(3) }, { name: "square root of 5", value: Math.sqrt(5) },
  ];
  // Numbers said to encode precession (the traditional Great Year of 25,920 years; the modern value is about 25,770).
  const PRECESSION_TARGETS = [
    { name: "72 (years per degree)", value: 72 }, { name: "108", value: 108 }, { name: "432", value: 432 },
    { name: "2,160 (years per age)", value: 2160 }, { name: "25,920 (the Great Year)", value: 25920 },
  ];
  const MULTIPLIERS = [[1, ""], [2, " × 2"], [3, " × 3"], [4, " × 4"], [1 / 2, " ÷ 2"], [1 / 3, " ÷ 3"], [1 / 4, " ÷ 4"]];
  const SHIFTS = [[1, ""], [10, " × 10"], [100, " × 100"], [1000, " × 1000"], [0.1, " ÷ 10"], [0.01, " ÷ 100"], [0.001, " ÷ 1000"]];

  function rng(seed) {
    let a = seed >>> 0;
    return () => { a = (a + 0x6D2B79F5) >>> 0; let t = a; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
  }

  // One spelling for each length unit, so lengths in different units can be told apart. Other units (degrees, tonnes) pass through.
  const LENGTHS = { mm: "mm", millimetre: "mm", millimeter: "mm", cm: "cm", centimetre: "cm", centimeter: "cm", m: "m", metre: "m", meter: "m", km: "km",
    kilometre: "km", kilometer: "km", in: "in", inch: "in", inche: "in", '"': "in", "″": "in", ft: "ft", foot: "ft", feet: "ft", "'": "ft", "′": "ft",
    yd: "yd", yard: "yd", mile: "mile", cubit: "cubit" };
  const lengthUnit = (unit) => { const u = String(unit || "").toLowerCase().replace(/\.$/, ""); return LENGTHS[u] || LENGTHS[u.replace(/s$/, "")]; };

  // "1,234", "146.6 m" or "921.44 (metres)" as { value, unit }; null when any of it can't be read.
  function parseNumber(text) {
    const m = String(text ?? "").trim().match(/^([-+]?(?:\d{1,3}(?:,\d{3})+|\d+(?!\d*,)|(?=\.\d))(?:\.\d*)?(?:[eE][-+]?\d+)?)\s*(.*)$/);
    if (!m) return null;
    const bracketed = m[2].match(/^\(([^)]*)\)$/), unit = (bracketed ? bracketed[1] : m[2].replace(/\s*\([^)]*\)$/, "")).trim();
    if (unit && !/^(?:[a-zµμ][a-zµμ²³0-9/.]*(?: [a-z]+)?|[°"'″′])$/i.test(unit)) return null;
    if (/^(?:hundred|thousand|million|billion|trillion|k|bn|e|x)\b/i.test(unit)) return null;
    const value = Number(m[1].replace(/,/g, ""));
    return Number.isFinite(value) ? { value, unit } : null;
  }

  // One measurement per line, as name = value. Lines that can't be read are listed in the result's `skipped`.
  function parseLines(text) {
    const out = [], skipped = [];
    String(text || "").split(/\n/).map((l) => l.trim()).filter((l) => l && !l.startsWith("#")).forEach((line, i) => {
      const m = line.match(/^(.*?)[=:]\s*([^=:]+)$/), n = parseNumber(m ? m[2] : line);
      if (!n) skipped.push(line);
      else out.push({ name: (m && m[1].trim()) || `Value ${i + 1}`, value: n.value, ...(n.unit ? { unit: n.unit } : {}) });
    });
    return Object.defineProperty(out, "skipped", { value: skipped });
  }

  // Every number the rules can build from one set of measurements: values and ratios, times the allowed factors.
  function candidates(values, names, multipliers, decimalShift) {
    const mults = multipliers ? MULTIPLIERS : [MULTIPLIERS[0]];
    const shifts = decimalShift ? SHIFTS : [SHIFTS[0]];
    const out = [];
    const push = (v, label) => {
      for (const [m, ml] of mults) for (const [s, sl] of shifts) out.push([Math.log(v * m * s), names ? label + ml + sl : null]);
    };
    for (let i = 0; i < values.length; i++) {
      push(values[i], names && names[i]);
      for (let j = 0; j < values.length; j++) if (i !== j) push(values[i] / values[j], names && `${names[i]} ÷ ${names[j]}`);
    }
    return out;
  }

  function nearest(sortedLogs, x) {
    let lo = 0, hi = sortedLogs.length - 1;
    while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (sortedLogs[mid][0] < x) lo = mid; else hi = mid; }
    return Math.abs(sortedLogs[lo][0] - x) <= Math.abs(sortedLogs[hi][0] - x) ? sortedLogs[lo] : sortedLogs[hi];
  }

  function countHits(cands, sortedTargets, logTol) {
    const hit = new Map();
    for (const [lc, label] of cands) {
      const t = nearest(sortedTargets, lc);
      const err = Math.abs(lc - t[0]);
      if (err <= logTol && (!hit.has(t[1]) || err < hit.get(t[1]).err)) hit.set(t[1], { err, label, lc });
    }
    return hit;
  }

  // How many targets a value or ratio times any factor hits; hitAt marks which. Works in logarithms, with no array per random set.
  // ids gives targets that share a name one place, so they count once.
  function fastHits(lv, factors, tl, ids, tol, hitAt, mark) {
    let n = 0;
    const last = tl.length - 1;
    for (let i = 0; i < lv.length; i++) for (let j = -1; j < lv.length; j++) {
      if (i === j) continue;
      const base = j < 0 ? lv[i] : lv[i] - lv[j];
      for (let k = 0; k < factors.length; k++) {
        const x = base + factors[k];
        let lo = 0, hi = last;
        while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (tl[mid] < x) lo = mid; else hi = mid; }
        const t = Math.abs(tl[lo] - x) <= Math.abs(tl[hi] - x) ? lo : hi;
        if (Math.abs(tl[t] - x) <= tol && hitAt[ids[t]] !== mark) { hitAt[ids[t]] = mark; if (++n === tl.length) return n; }
      }
    }
    return n;
  }

  function analyze(opts) {
    const o = { tolerance: 0.005, multipliers: true, decimalShift: false, spread: 2, simulations: 2000, seed: 1, ...opts };
    for (const k of ["tolerance", "spread", "simulations"]) if (!Number.isFinite(Number(o[k]))) throw new Error(`The ${k} must be a number.`);
    const ms = (o.measurements || []).filter((m) => m && Number.isFinite(m.value));
    if (!ms.length) throw new Error("Enter at least one measurement.");
    if (ms.length > 16) throw new Error("Use at most 16 measurements.");
    if (ms.some((m) => m.value <= 0)) throw new Error("Measurements must be positive numbers.");
    const units = [...new Set(ms.map((m) => lengthUnit(m.unit)).filter(Boolean))];
    if (units.length > 1) throw new Error(`The measurements are in different units (${units.join(", ")}). Convert them to one unit first.`);
    const ts = (o.targets || []).filter((t) => t && t.value > 0);
    if (!ts.length) throw new Error("Choose at least one constant to look for.");
    const tol = Math.min(Math.max(Number(o.tolerance), 0.0001), 0.1);
    const sims = Math.min(Math.max(Math.round(o.simulations), 100), 20000);
    const logTol = Math.log(1 + tol);
    const sortedTargets = ts.map((t) => [Math.log(t.value), t.name]).sort((a, b) => a[0] - b[0]);
    const byName = Object.fromEntries(ts.map((t) => [t.name, t.value]));

    const values = ms.map((m) => m.value);
    const obs = countHits(candidates(values, ms.map((m) => m.name), o.multipliers, o.decimalShift), sortedTargets, logTol);
    const matches = [...obs.entries()].map(([target, h]) => ({ target, expression: h.label, value: Math.exp(h.lc),
      errorPct: Math.abs(Math.exp(h.lc) / byName[target] - 1) * 100 })).sort((a, b) => a.errorPct - b.errorPct);

    const rand = rng(o.seed);
    const logSpread = Math.log(Math.max(1.01, o.spread));
    const histogram = new Array(ts.length + 1).fill(0);
    const perTarget = Object.fromEntries(ts.map((t) => [t.name, 0]));
    const targetNames = Object.keys(perTarget), tl = Float64Array.from(sortedTargets, (t) => t[0]);
    const ids = sortedTargets.map((t) => targetNames.indexOf(t[1])), hitAt = new Int32Array(targetNames.length);
    const factorLogs = [];
    for (const [m] of o.multipliers ? MULTIPLIERS : [MULTIPLIERS[0]]) for (const [sh] of o.decimalShift ? SHIFTS : [SHIFTS[0]]) factorLogs.push(Math.log(m * sh));
    let atLeast = 0, total = 0;
    for (let s = 0; s < sims; s++) {
      const rv = values.map((v) => v * Math.exp((rand() * 2 - 1) * logSpread));
      const hits = fastHits(rv.map(Math.log), factorLogs, tl, ids, logTol, hitAt, s + 1);
      histogram[hits]++;
      total += hits;
      if (hits >= obs.size) atLeast++;
      for (let t = 0; t < hitAt.length; t++) if (hitAt[t] === s + 1) perTarget[targetNames[t]]++;
    }
    const nCand = candidates(values, null, o.multipliers, o.decimalShift).length;
    return {
      observed: { hits: obs.size, matches }, targets: ts.length, candidates: nCand,
      expected: total / sims, pValue: (atLeast + 1) / (sims + 1), histogram, simulations: sims,
      chancePerTarget: Object.fromEntries(Object.entries(perTarget).map(([k, v]) => [k, v / sims])),
      settings: { tolerance: tol, multipliers: !!o.multipliers, decimalShift: !!o.decimalShift, spread: o.spread, seed: o.seed },
    };
  }

  const api = { analyze, parseLines, parseNumber, DEFAULT_TARGETS, PRECESSION_TARGETS };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.TDCoincidence = api;
})(typeof window !== "undefined" ? window : globalThis);
