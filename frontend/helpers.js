/* Small helpers with no page in them, so Node can test them. */
(function (root) {
  const VIEWS = ["dashboard", "claims", "lexicon", "models", "decode", "coincidence", "anomalies", "sky", "sites", "constellation", "skills", "search", "subject", "library", "measurements"];

  function parseRoute(hash) {
    let h = String(hash || "").replace(/^#\/?/, "");
    try { h = decodeURIComponent(h); } catch (_) { /* a stray % typed by hand: use it as written */ }
    if (!h) return { view: "home" };
    if (h.startsWith("CLM-")) return { view: "claims", id: h };
    const [view, ...rest] = h.split("/");
    const id = rest.join("/") || null;
    if (view === "claim") return { view: "claims", id };
    return VIEWS.includes(view) ? { view, id } : { view: "home" };
  }

  function pageTitle(heading) {
    const h = String(heading || "").trim();
    return h ? `${h.length > 70 ? `${h.slice(0, 69)}…` : h} | Truth-Decoder` : "Truth-Decoder";
  }

  // The server's `detail` is a sentence, or a list of fields it turned down.
  function errorText(detail, fallback) {
    if (!detail) return fallback;
    if (!Array.isArray(detail)) return typeof detail === "string" ? detail : JSON.stringify(detail);
    return detail.map((x) => {
      const name = String(x.loc?.at(-1) ?? "Entry");
      const field = FIELD_WORDS[name] || name.replace(/_/g, " ").replace(/^./, (m) => m.toUpperCase());
      const text = String(x.msg || "not accepted").replace(/^(Value error, |Input )/, "").replace(/\.$/, "");
      return name === "body" ? `${text}.` : `${field}: ${text}.`;  // about the form as a whole, not one field
    }).join(" ");
  }
  const FIELD_WORDS = { url: "Link", doi: "DOI", q: "Search" };

  // A typed measurement: 49.9, 49,9 or 49.9°. NaN when it isn't a number, or could mean two things (1,234).
  function readNumber(text) {
    const t = String(text ?? "").trim().replace(/\s*°$/, "").replace(/^\u2212/, "-");
    if (!/^[-+]?(\d+([.,]\d+)?|[.,]\d+)$/.test(t) || /^[-+]?0*[1-9]\d*,\d{3}$/.test(t)) return NaN;
    return Number(t.replace(",", "."));
  }

  const linkHost = (url) => String(url).replace(/^https?:\/\//i, "").split("/")[0] || String(url);

  // Wikimedia serves pictures from upload.wikimedia.org; the author and licence are on the picture's own page.
  function wikiFilePage(src) {
    const m = String(src || "").match(/^https:\/\/upload\.wikimedia\.org\/wikipedia\/([a-z-]+)\/(?:thumb\/)?\w\/\w\w\/([^/?#]+)/);
    return m ? `https://${m[1] === "commons" ? "commons.wikimedia" : `${m[1]}.wikipedia`}.org/wiki/File:${m[2]}` : null;
  }

  const unreadLines = (text, parse) => String(text || "").split("\n").map((l) => l.trim())
    .filter((l) => l && !l.startsWith("#") && !parse(l).length);

  const degText = (x) => (x < 0.1 ? x.toFixed(3) : x < 1 ? x.toFixed(2) : x < 10 ? x.toFixed(1) : x.toFixed(0));
  // How far models of Earth's wobble disagree. Before the ice ages there's a sure lower figure and a possible upper one.
  function earthErrText(em) {
    if (em.flattening_deg != null) return `±${degText(em.spread_deg)}°`;
    const top = em.flattening_if_trend_continued_deg;
    return `±${degText(em.tides_deg)}° ${top >= 180 ? "up to any direction" : `to ${degText(top)}°`}`;
  }

  // A run that was rejected, or found nothing to weigh, gives no grade; the last verdict that has one still stands.
  // `passed` is the newer run that was passed over for it.
  function standingVerdict(latest, lastGraded) {
    const passed = latest && !latest.grade && lastGraded ? latest : null;
    return { verdict: passed ? lastGraded : latest || {}, passed };
  }
  const withStanding = (c) => (!c.grade && c.last_graded ? { ...c, grade: c.last_graded.grade, confidence: c.last_graded.confidence } : c);

  /* The colour steps of a map, five at most. Values are numbers, or ranges {lo, hi} placed by their middle. Two parts only
     get different colours when they differ by at least `smallest` and their ranges don't overlap, so a step can only fall in
     a gap that wide. By ratio when the figures span more than tenfold. A signed scale has a neutral middle step for
     differences too small to count. */
  function heatScale(values, { smallest = 0, signed = false } = {}) {
    const mid = (v) => (v && typeof v === "object" ? (v.lo + v.hi) / 2 : v);
    const items = values.filter((v) => Number.isFinite(mid(v))).map((v) => (typeof v === "object" ? { lo: v.lo, hi: v.hi, at: mid(v) } : { lo: v, hi: v, at: v })).sort((a, b) => a.at - b.at);
    if (!items.length) return { steps: [], stepOf: () => null };
    const xs = items.map((x) => x.at), lo = xs[0], hi = xs[xs.length - 1], ranged = values.some((v) => typeof v === "object");
    if (signed) {
      const small = smallest || 1e-9, top = Math.max(small * 2, Math.abs(lo), Math.abs(hi)), half = (small + top) / 2;
      const edges = [-top, -half, -small, small, half, top];
      const stepOf = (v) => { const x = mid(v); return Math.abs(x) < small ? 2 : x < 0 ? (x < -half ? 0 : 1) : x > half ? 4 : 3; };
      return { signed: true, stepOf, steps: edges.slice(0, 5).map((e, i) => ({ step: i, lo: e, hi: edges[i + 1], used: xs.some((v) => stepOf(v) === i) })) };
    }
    const ratio = lo > 0 && hi / lo > 10, wide = ratio ? Math.log : (x) => x;
    const gaps = [];
    for (let i = 1, top = items[0].hi; i < items.length; top = Math.max(top, items[i++].hi)) {
      if (xs[i] > xs[i - 1] && xs[i] - xs[i - 1] >= smallest - 1e-9 && (!ranged || top < Math.min(...items.slice(i).map((x) => x.lo)))) gaps.push((xs[i] + xs[i - 1]) / 2);
    }
    const n = Math.min(5, new Set(xs).size, smallest ? Math.max(1, Math.floor((hi - lo) / smallest + 1e-9)) : 5), cuts = new Set();
    for (let i = 1; i < n && gaps.length; i++) {
      const even = ratio ? lo * (hi / lo) ** (i / n) : lo + ((hi - lo) * i) / n;
      cuts.add(gaps.reduce((a, b) => (Math.abs(wide(b) - wide(even)) < Math.abs(wide(a) - wide(even)) ? b : a)));
    }
    const edges = [lo, ...[...cuts].sort((a, b) => a - b), hi], count = edges.length - 1;
    const bin = (x) => { let i = 0; while (i < count - 1 && x >= edges[i + 1]) i++; return i; };
    const shade = (i) => (count === 1 ? 2 : Math.round((i * 4) / (count - 1)));
    return { ratio, stepOf: (v) => (Number.isFinite(mid(v)) ? shade(bin(mid(v))) : null),
      steps: Array.from({ length: count }, (_, i) => {
        const own = items.filter((x) => bin(x.at) === i);  // for ranges the key names the figures themselves, as the parts do
        return { step: shade(i), lo: ranged ? Math.min(...own.map((x) => x.lo)) : edges[i], hi: ranged ? Math.max(...own.map((x) => x.hi)) : edges[i + 1], used: own.length > 0 };
      }) };
  }

  // "T30 mid" from a paper's table, in words.
  function decayWords(name) {
    const t = String(name).replace(/\b(?:RT|T)(\d0)?\b/, (_, n) => `Time to die away${n && n !== "60" ? ` (judged over ${n} dB)` : ""}`).replace(/\bEDT\b/, "Time to die away (judged over the first 10 dB)")
      .replace(/(\)|away) mid\b/, "$1, middle notes").replace(/(\)|away) (?=\w)/, "$1, ");
    return t.replace(/^./, (c) => c.toUpperCase());
  }

  const api = { decayWords, heatScale, readNumber, standingVerdict, withStanding, degText, earthErrText, parseRoute, pageTitle, errorText, linkHost, wikiFilePage, unreadLines };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.TDHelpers = api;
})(typeof window !== "undefined" ? window : globalThis);
