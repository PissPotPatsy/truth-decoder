/* Small helpers with no page in them, so Node can test them. */
(function (root) {
  const VIEWS = ["dashboard", "claims", "lexicon", "models", "decode", "coincidence", "anomalies", "sky", "sites", "constellation", "skills", "search", "subject", "library"];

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

  const api = { readNumber, standingVerdict, withStanding, degText, earthErrText, parseRoute, pageTitle, errorText, linkHost, wikiFilePage, unreadLines };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.TDHelpers = api;
})(typeof window !== "undefined" ? window : globalThis);
