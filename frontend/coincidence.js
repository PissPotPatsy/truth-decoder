/* The coincidence test: how often would numbers of similar size "encode" the same constants by chance?
   Observed: which target constants the measurements match under the allowed rules.
   Null model: replace every measurement with a random value within a factor `spread` of it (log-uniform),
   apply the same rules, and count matches. The p-value is the share of random sets that do at least as well.
   Runs in the browser and in Node (for tests). */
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

  function parseLines(text) {
    return String(text || "").split(/\n/).map((l) => l.trim()).filter((l) => l && !l.startsWith("#")).map((line, i) => {
      const m = line.match(/^(.*?)[=:]\s*([-+0-9.eE]+)\s*$/);
      return m ? { name: m[1].trim() || `Value ${i + 1}`, value: Number(m[2]) } : { name: `Value ${i + 1}`, value: Number(line) };
    }).filter((x) => Number.isFinite(x.value));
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

  function countHits(cands, sortedTargets, logTol, collect) {
    const hit = new Map();
    for (const [lc, label] of cands) {
      const t = nearest(sortedTargets, lc);
      const err = Math.abs(lc - t[0]);
      if (err <= logTol && (!hit.has(t[1]) || err < hit.get(t[1]).err)) hit.set(t[1], { err, label, lc });
      if (!collect && hit.size === sortedTargets.length) break;
    }
    return hit;
  }

  function analyze(opts) {
    const o = { tolerance: 0.005, multipliers: true, decimalShift: false, spread: 2, simulations: 2000, seed: 1, ...opts };
    const ms = (o.measurements || []).filter((m) => m && Number.isFinite(m.value));
    if (!ms.length) throw new Error("Enter at least one measurement.");
    if (ms.length > 16) throw new Error("Use at most 16 measurements.");
    if (ms.some((m) => m.value <= 0)) throw new Error("Measurements must be positive numbers.");
    const ts = (o.targets || []).filter((t) => t && t.value > 0);
    if (!ts.length) throw new Error("Choose at least one constant to look for.");
    const tol = Math.min(Math.max(Number(o.tolerance), 0.0001), 0.1);
    const sims = Math.min(Math.max(Math.round(o.simulations), 100), 20000);
    const logTol = Math.log(1 + tol);
    const sortedTargets = ts.map((t) => [Math.log(t.value), t.name]).sort((a, b) => a[0] - b[0]);
    const byName = Object.fromEntries(ts.map((t) => [t.name, t.value]));

    const values = ms.map((m) => m.value);
    const obs = countHits(candidates(values, ms.map((m) => m.name), o.multipliers, o.decimalShift), sortedTargets, logTol, true);
    const matches = [...obs.entries()].map(([target, h]) => ({ target, expression: h.label, value: Math.exp(h.lc),
      errorPct: Math.abs(Math.exp(h.lc) / byName[target] - 1) * 100 })).sort((a, b) => a.errorPct - b.errorPct);

    const rand = rng(o.seed);
    const logSpread = Math.log(Math.max(1.01, o.spread));
    const histogram = new Array(ts.length + 1).fill(0);
    const perTarget = Object.fromEntries(ts.map((t) => [t.name, 0]));
    let atLeast = 0, total = 0;
    for (let s = 0; s < sims; s++) {
      const rv = values.map((v) => v * Math.exp((rand() * 2 - 1) * logSpread));
      const h = countHits(candidates(rv, null, o.multipliers, o.decimalShift), sortedTargets, logTol, false);
      histogram[h.size]++;
      total += h.size;
      if (h.size >= obs.size) atLeast++;
      for (const k of h.keys()) perTarget[k]++;
    }
    const nCand = candidates(values, null, o.multipliers, o.decimalShift).length;
    return {
      observed: { hits: obs.size, matches }, targets: ts.length, candidates: nCand,
      expected: total / sims, pValue: (atLeast + 1) / (sims + 1), histogram, simulations: sims,
      chancePerTarget: Object.fromEntries(Object.entries(perTarget).map(([k, v]) => [k, v / sims])),
      settings: { tolerance: tol, multipliers: !!o.multipliers, decimalShift: !!o.decimalShift, spread: o.spread, seed: o.seed },
    };
  }

  const api = { analyze, parseLines, DEFAULT_TARGETS, PRECESSION_TARGETS };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.TDCoincidence = api;
})(typeof window !== "undefined" ? window : globalThis);
