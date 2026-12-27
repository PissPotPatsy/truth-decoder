/* Truth-Decoder front end: router, views and the animated instruments (sky, seal, astrolabe, orrery). */

const GRADE_NAMES = {
  documented: "Documented", established: "Established", plausible_contested: "Contested",
  speculative: "Speculative", unsupported: "Unsupported", contradicted: "Contradicted",
  fabricated_provenance: "Fabricated source", untestable: "Untestable", ungraded: "Not graded",
};
const SCALE = ["fabricated_provenance", "contradicted", "unsupported", "speculative", "plausible_contested", "established"];
const TALLY_ORDER = ["documented", "established", "plausible_contested", "speculative", "unsupported", "contradicted", "fabricated_provenance", "untestable", "ungraded"];
const TYPE_NAMES = {
  historical_event: "Historical event", textual_provenance: "Text and authorship",
  empirical_world: "Claim about the world", experiential: "Experience report", metaphysical: "Metaphysical",
};
const PROVIDER_NAMES = { ollama: "Local", anthropic: "Claude", openai: "GPT", gemini: "Gemini", fake: "Offline", gold: "Hand-graded", rule: "Rule" };
const ROLE_INFO = {
  extract: ["Splits claims", "Breaks a passage into separate claims. A small, fast model is enough."],
  advocate: ["Advocate", "Argues the claim is true, using only the retrieved evidence."],
  critic: ["Critic", "Argues the claim is false or unsupported, using only the retrieved evidence."],
  judge: ["Judge", "Grades the claim. Put your strongest model here."],
};
const STANCE_NAMES = { alternative: "Alternative account", orthodox: "Mainstream account", neutral: "Historical record" };
const LAYER_NAMES = { advocate: "Supporters", counter: "Critics", primary: "Primary texts", neutral: "Neutral reviews" };
const METALS = ["sun", "moon", "mercury", "venus", "mars", "jupiter", "saturn"];
const KIND_NAMES = { peer_review: "Peer-reviewed paper", review: "Review article", replication: "Preregistered replication",
  consensus_review: "Consensus or systematic review", preprint: "Preprint", conference: "Conference paper", comment: "Published comment or rebuttal",
  gov_report: "Government or institutional report", book_specialist: "Book by a specialist", primary_text: "Primary text",
  fact_check: "Professional fact-check", lab_report: "Lab report", press: "News article", self_published: "Self-published",
  book_advocate: "Popular or advocate book", book: "Book", patent: "Patent", testimony: "Testimony or anecdote" };
const AIM_NAMES = { support: "for", challenge: "against", independent: "from independent researchers" };
const EVIDENCE_TYPES = {
  replicated: ["Replicated data", "Independent teams measured the same thing"],
  measurement: ["Measurement", "A scan, dating, excavation, experiment or field observation"],
  analysis: ["Analysis", "A review, meta-analysis, statistical or archival study"],
  primary_text: ["Primary text", "Shows what was written or recorded, not whether it's true"],
  argument: ["Argument", "Interpretation without new data, from any side"],
  testimony: ["Testimony", "Anecdote, or a claim whose data hasn't been released"],
};
const typeOptions = (sel) => Object.entries(EVIDENCE_TYPES).map(([k, [n, d]], i) =>
  `<option value="${k}" ${k === sel ? "selected" : ""}>Tier ${i + 1}. ${esc(n)}: ${esc(d)}</option>`).join("");

const { readNumber, standingVerdict, withStanding, degText, earthErrText, parseRoute, pageTitle, errorText, linkHost, wikiFilePage, unreadLines } = TDHelpers;
const state = { claims: [], selected: null, view: null, health: null };
const isPreview = () => state.health?.mode === "preview";
const needsApp = (what, verb = "needs") => `<p class="small muted needs-app">${what} ${verb} the app.</p>`;  // the view-only copy says so where the control would be
const $ = (id) => document.getElementById(id);
const reduced = () => document.documentElement.dataset.motion === "off" || matchMedia("(prefers-reduced-motion: reduce)").matches;
// Light or dark: the computer's setting, unless the page around this one sets data-theme.
const onScheme = (fn) => { matchMedia("(prefers-color-scheme: dark)").addEventListener("change", fn); new MutationObserver(fn).observe(document.documentElement, { attributeFilter: ["data-theme"] }); };
const gradeVar = (g) => `var(--g-${g || "ungraded"})`;
const textTint = (v) => `color-mix(in srgb, ${v} 60%, var(--ink))`;  // the same hue, dark or light enough to read as text
const gradeText = (g) => (g && g !== "ungraded" ? textTint(gradeVar(g)) : "var(--ink-soft)");
const rad = (deg) => (deg * Math.PI) / 180;
const pt = (cx, cy, r, deg) => [cx + r * Math.cos(rad(deg)), cy + r * Math.sin(rad(deg))];
const f = (n) => Math.round(n * 100) / 100;

// Say what's wrong, tie the message to the field, and move there.
function fieldError(field, status, message) {
  const el = $(field), st = $(status);
  st.innerHTML = `<span class="error">${esc(message)}</span>`;
  el.setAttribute("aria-invalid", "true"); el.setAttribute("aria-describedby", status); el.focus();
  el.addEventListener("input", () => { el.removeAttribute("aria-invalid"); el.removeAttribute("aria-describedby"); st.textContent = ""; }, { once: true });
}

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
// Only web links become clickable; anything else (javascript:, data:, file:) is dropped.
function safeUrl(u) {
  const s = String(u || "").trim();
  return /^https?:\/\//i.test(s) ? s : null;
}
function fmtModel(id) {
  const s = String(id || "");
  const i = s.indexOf(":");
  if (i < 0) return s;
  const p = s.slice(0, i);
  return PROVIDER_NAMES[p] ? `${PROVIDER_NAMES[p]} (${s.slice(i + 1)})` : s;
}
/* ---------- Asking the server ----------
   Every address change gets a number. A reply that arrives after you've moved on belongs to a page that's gone, so it's
   dropped here: its promise never settles, and nothing that waited for it runs. Work that outlives a page (decoding a
   passage while you browse claims) passes `alive`, its own test of whether anyone is still there to read the answer. */
let navSeq = 0;
const never = () => new Promise(() => {});
const inFlight = new Map();
async function api(path, options = {}, alive = null) {
  const nav = navSeq;
  const settled = await send(path, options).then((value) => ({ value }), (error) => ({ error }));
  if (alive ? !alive() : nav !== navSeq) return never();
  if (settled.error) throw settled.error;
  return settled.value;
}
// A second click while the same change is still being saved joins the first request instead of filing it twice.
function send(path, options) {
  if (!options.method || options.method === "GET") return request(path, options);
  const key = `${options.method} ${path} ${options.body || ""}`;
  if (!inFlight.has(key)) inFlight.set(key, request(path, options).finally(() => { inFlight.delete(key); state.dash = null; }));
  return inFlight.get(key);
}
async function request(path, options) {
  let res;
  try { res = await (window.TDWebView?.ask || fetch)(path, { headers: { "Content-Type": "application/json" }, ...options }); }
  catch (_) { throw new Error("Truth-Decoder's backend isn't answering. Check that the app is still running, then try again."); }
  if (state.healthLost && path !== "/api/health") loadHealth();  // it's back
  if (!res.ok) {
    let detail;
    try { detail = (await res.json()).detail; } catch (_) { /* no message: the status will do */ }
    throw new Error(errorText(detail, `${res.status} ${res.statusText}`));
  }
  return res.status === 204 ? null : res.json();
}
// Counts calls by name; the function it returns says whether that call is still the newest one.
const newest = {};
function latest(name) {
  const mine = newest[name] = (newest[name] || 0) + 1;
  return () => mine === newest[name];
}

/* ---------- Drawing a page ----------
   render() starts a page: it numbers it, names it, and puts the old one out of use. paint() draws it. When the drawing
   function has finished its first pass, land() sets the title and moves the focus and the scroll position, once per page. */
const PAGE_NAMES = { dashboard: "The sky of claims", claims: "Claims", decode: "Decode a passage", lexicon: "Lexicon", coincidence: "Coincidence test",
  anomalies: "Anomalies", sky: "The sky engine", sites: "The atlas", constellation: "The constellation", skills: "Skills", models: "Models", search: "Search", subject: "Subject", library: "The library", measurements: "Measurements" };
const SLOW_MS = 250;
const heading = () => document.querySelector("#view h1");
function whenSlow(fn, ms = SLOW_MS) {
  const nav = navSeq, t = setTimeout(() => { if (nav === navSeq) fn(); }, ms);
  return () => clearTimeout(t);
}
function paint(html, focus = null) {
  const v = $("view"), nav = navSeq, arriving = state.painted !== nav, first = state.painted === undefined;
  $("tip").hidden = true;
  v.innerHTML = html;
  v.inert = false;
  v.removeAttribute("aria-busy");
  $("route-status").textContent = "";
  state.painted = nav;
  if (arriving && !first && !reduced()) v.animate([{ opacity: 0, transform: "translateY(8px)" }, { opacity: 1, transform: "none" }], { duration: 320, easing: "cubic-bezier(0.22, 1, 0.36, 1)" });
  if (arriving) scrollTo(0, state.scrollBack || 0);
  queueMicrotask(() => { if (nav === navSeq && (arriving || focus)) land(focus, first); });
}
function land(focus = null, first = false) {
  setTitle();
  const at = document.activeElement, target = focus && document.querySelector(focus);
  // Someone who has clicked into the search box or the filter while the page loaded keeps their place.
  if (at && at !== document.body && at !== state.cameFrom && at !== $("view")) return;
  if (target) {
    target.focus({ preventScroll: true });
    target.scrollIntoView({ block: target.matches("input, textarea") ? "nearest" : "start" });
  } else if (!first) (heading() || $("view")).focus({ preventScroll: true });
}
function setTitle() {
  const route = parseRoute(location.hash);
  document.title = pageTitle(route.view === "home" ? "" : route.view === "decode" ? PAGE_NAMES.decode
    : (route.view === "anomalies" && route.id && document.querySelector("#view details[open] h2") || heading())?.textContent || PAGE_NAMES[route.view]);
}

/* ======================= The sky ======================= */
function startSky() {
  const canvas = $("sky");
  const ctx = canvas.getContext("2d");
  let seed = 1847;
  const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
  const stars = Array.from({ length: 230 }, () => ({ x: rnd(), y: rnd(), r: rnd() ** 3 * 1.5 + 0.35, p: rnd() * 6.28, s: 0.3 + rnd() * 1.1 }));
  let w = 0, h = 0, rgb = "238,230,210", last = 0, raf = 0;
  const readColor = () => { rgb = getComputedStyle(document.documentElement).getPropertyValue("--star").trim() || rgb; };
  const resize = () => {
    const dpr = Math.min(devicePixelRatio || 1, 2);
    w = innerWidth; h = innerHeight;
    canvas.width = w * dpr; canvas.height = h * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  };
  const draw = (t) => {
    ctx.clearRect(0, 0, w, h);
    const dark = rgb.startsWith("238");
    ctx.lineWidth = 1;
    ctx.strokeStyle = `rgba(${dark ? "217,180,90" : "148,112,31"},0.07)`;
    const pole = [w * 0.82, -h * 0.35];
    for (let i = 1; i <= 5; i++) { ctx.beginPath(); ctx.arc(pole[0], pole[1], h * 0.42 * i, 0, Math.PI * 2); ctx.stroke(); }
    const drift = t * 0.0035;
    for (const s of stars) {
      const x = (s.x * w + drift * s.s) % w;
      const y = s.y * h;
      const a = (dark ? 0.75 : 0.32) * (0.45 + 0.55 * (0.5 + 0.5 * Math.sin(t * 0.0009 * s.s + s.p)));
      ctx.fillStyle = `rgba(${rgb},${a.toFixed(3)})`;
      ctx.beginPath(); ctx.arc(x, y, s.r, 0, Math.PI * 2); ctx.fill();
      if (s.r > 1.45 && dark) {
        ctx.strokeStyle = `rgba(${rgb},${(a * 0.45).toFixed(3)})`;
        ctx.beginPath(); ctx.moveTo(x - 4, y); ctx.lineTo(x + 4, y); ctx.moveTo(x, y - 4); ctx.lineTo(x, y + 4); ctx.stroke();
      }
    }
  };
  const loop = (t) => {
    if (document.hidden || reduced()) { raf = 0; return; }
    if (t - last > 40) { draw(t); last = t; }
    raf = requestAnimationFrame(loop);
  };
  const kick = () => { if (!raf && !document.hidden && !reduced()) raf = requestAnimationFrame(loop); else draw(performance.now()); };
  readColor(); resize(); draw(0); kick();
  addEventListener("resize", () => { resize(); draw(performance.now()); });
  document.addEventListener("visibilitychange", kick);
  onScheme(() => { readColor(); draw(performance.now()); });
  matchMedia("(prefers-reduced-motion: reduce)").addEventListener("change", kick);
}

/* ======================= The seal (landing) ======================= */
function seal() {
  const C = 300, R = 50;
  const ticks = Array.from({ length: 72 }, (_, i) => {
    const major = i % 6 === 0;
    const [x1, y1] = pt(C, C, major ? 262 : 270, i * 5);
    const [x2, y2] = pt(C, C, major ? 288 : 281, i * 5);
    return `<line x1="${f(x1)}" y1="${f(y1)}" x2="${f(x2)}" y2="${f(y2)}" class="faint" stroke-width="${major ? 1.6 : 1}"/>`;
  }).join("");
  const glyphs = METALS.map((m, i) => {
    const [x, y] = pt(C, C, 236, -90 + (i * 360) / 7);
    return `<circle cx="${f(x)}" cy="${f(y)}" r="21" class="glyph-disc"/><use href="#g-${m}" class="glyph" x="${f(x - 13)}" y="${f(y - 13)}" width="26" height="26"/>`;
  }).join("");
  const centres = [[C, C]];
  for (let k = 0; k < 6; k++) centres.push(pt(C, C, R, k * 60), pt(C, C, 2 * R, k * 60), pt(C, C, R * Math.sqrt(3), 30 + k * 60));
  const order = centres.map((c, i) => ({ c, d: Math.hypot(c[0] - C, c[1] - C), i })).sort((a, b) => a.d - b.d || a.i - b.i);
  const petals = order.map(({ c }, n) =>
    `<circle cx="${f(c[0])}" cy="${f(c[1])}" r="${R}" pathLength="1" class="petal" style="animation-delay:${(0.35 + n * 0.09).toFixed(2)}s"/>`).join("");
  const hex = Array.from({ length: 6 }, (_, k) => pt(C, C, 2 * R, k * 60).map(f).join(",")).join(" ");
  return `<svg class="seal" viewBox="0 0 600 600" role="img" aria-label="A seal that draws itself: the Flower of Life inside a ring of the seven planetary metals, with John Dee's Monas Hieroglyphica at its centre">
    <defs>
      <clipPath id="flower-clip"><circle cx="${C}" cy="${C}" r="${3 * R}"/></clipPath>
      <radialGradient id="seal-glow"><stop offset="0" stop-color="var(--gold)" stop-opacity="0.22"/><stop offset="0.65" stop-color="var(--gold)" stop-opacity="0.05"/><stop offset="1" stop-color="var(--gold)" stop-opacity="0"/></radialGradient>
    </defs>
    <circle cx="${C}" cy="${C}" r="296" fill="url(#seal-glow)" class="layer"/>
    <g class="spin cw"><circle cx="${C}" cy="${C}" r="293" class="faint"/><circle cx="${C}" cy="${C}" r="258" class="faint"/>${ticks}</g>
    <g class="spin ccw"><circle cx="${C}" cy="${C}" r="236" class="faint" stroke-dasharray="2 7"/>${glyphs}</g>
    <circle cx="${C}" cy="${C}" r="206" class="line layer"/><circle cx="${C}" cy="${C}" r="199" class="faint layer"/>
    <g clip-path="url(#flower-clip)">${petals}</g>
    <circle cx="${C}" cy="${C}" r="${3 * R}" pathLength="1" class="petal" style="animation-delay:2.1s"/>
    <polygon points="${hex}" pathLength="1" class="hexa"/>
    <circle cx="${C}" cy="${C}" r="44" class="layer" fill="var(--ground)" stroke="var(--gold)" stroke-opacity="0.5" style="animation-delay:2.5s"/>
    <use href="#g-monas" class="monas" x="${C - 30}" y="${C - 46}" width="60" height="90"/>
  </svg>`;
}

/* ======================= The astrolabe (verdict dial) ======================= */
let dialSeq = 0;
function dial(grade, confidence, { compact = false } = {}) {
  const C = 200, R = 170, LR = 204;
  const uid = ++dialSeq;
  const g = grade || "ungraded";
  const off = g === "untestable" || g === "ungraded";
  const pos = g === "documented" ? "established" : g;
  const idx = SCALE.indexOf(pos);
  const arc = (r, a1, a2) => { const [x1, y1] = pt(C, C, r, a1), [x2, y2] = pt(C, C, r, a2); return `M${f(x1)} ${f(y1)} A${r} ${r} 0 0 1 ${f(x2)} ${f(y2)}`; };
  const sectors = SCALE.map((s, i) => {
    const a1 = 180 + i * 30, a2 = a1 + 30;
    const d = arc(R, a1 + 1.6, a2 - 1.6);
    const color = off ? "var(--g-untestable)" : gradeVar(s);
    const label = s === "established" && g === "documented" ? "Documented" : GRADE_NAMES[s];
    const text = compact ? "" : `<path id="dl-${uid}-${i}" d="${arc(LR, a1, a2)}" fill="none"/>
      <text class="lbl ${i === idx ? "on" : ""}"><textPath href="#dl-${uid}-${i}" startOffset="50%" text-anchor="middle">${esc(label)}</textPath></text>`;
    return `<path d="${d}" class="arc-base" stroke="${color}"/>${i === idx && !off ? `<path d="${d}" class="arc-on" stroke="${color}"/>` : ""}${text}`;
  }).join("");
  const ticks = Array.from({ length: 61 }, (_, i) => {
    const a = 180 + i * 3, major = i % 10 === 0;
    const [x1, y1] = pt(C, C, major ? 177 : 178, a), [x2, y2] = pt(C, C, major ? 192 : 185, a);
    return `<line x1="${f(x1)}" y1="${f(y1)}" x2="${f(x2)}" y2="${f(y2)}" class="tick ${major ? "major" : ""}"/>`;
  }).join("");
  let conf = "";
  if (!off && confidence != null && !compact) {
    conf = `<path d="${arc(154, 180, 360)}" class="conf-track"/><path d="${arc(154, 180, 180 + 180 * confidence)}" class="conf" pathLength="1"/>`;
  }
  const angle = 180 + idx * 30 + 15 - 270;
  const needle = off || idx < 0 ? "" : `<g class="needle" style="transform:rotate(${angle}deg)">
      <line x1="${C}" y1="${C + 14}" x2="${C}" y2="${C - 112}"/><path d="M${C} ${C - 124} L${C + 5} ${C - 110} L${C - 5} ${C - 110} Z" fill="var(--ink)"/>
      <circle cx="${C}" cy="${C + 14}" r="3"/></g>`;
  const label = off ? "The instrument records this claim without grading it" : `Verdict on a six-step scale: ${GRADE_NAMES[g]}`;
  return `<svg class="dial ${off ? "untestable" : ""}" viewBox="${compact ? "-4 -4 408 222" : "-18 -22 436 240"}" role="img" aria-label="${esc(label)}">
    <defs><clipPath id="dc-${uid}"><rect x="0" y="0" width="400" height="${C}"/></clipPath></defs>
    <g clip-path="url(#dc-${uid})"><circle cx="${C}" cy="${C}" r="96" class="rete"/><circle cx="${C}" cy="${C}" r="62" class="rete" style="animation-direction:reverse"/></g>
    ${sectors}${ticks}${conf}${needle}<circle cx="${C}" cy="${C}" r="9" class="hub"/></svg>`;
}

/* ======================= The orrery (dashboard) ======================= */
const RING = { established: 112, documented: 112, plausible_contested: 154, speculative: 195, unsupported: 236,
  contradicted: 277, fabricated_provenance: 317, untestable: 354, ungraded: 354 };
const RANK = { documented: 6, established: 6, plausible_contested: 5, speculative: 4, unsupported: 3, contradicted: 2, fabricated_provenance: 1, untestable: 0, ungraded: 0 };

function orrery(data) {
  const C = 400, GAP = 20;
  const clusters = [...new Set(data.claims.map((c) => c.cluster))].sort((a, b) => (a === "Your claims") - (b === "Your claims") || a.localeCompare(b));
  const span = (360 - GAP) / Math.max(clusters.length, 1);
  const pos = {};
  let rim = "", spokes = "", stars = "", n = 0;
  clusters.forEach((name, ci) => {
    const a0 = -90 + GAP / 2 + ci * span, a1 = a0 + span;
    const members = data.claims.filter((c) => c.cluster === name).sort((x, y) => RANK[y.grade || "ungraded"] - RANK[x.grade || "ungraded"]);
    const pad = Math.min(6, span / 8);
    const byRing = {};
    members.forEach((c) => { (byRing[RING[c.grade || "ungraded"]] ||= []).push(c); });
    members.forEach((c, i) => {
      const ring = byRing[RING[c.grade || "ungraded"]];
      const j = ring.indexOf(c);
      const a = a0 + pad + ((j + 0.5) * (span - 2 * pad)) / ring.length;
      const r = RING[c.grade || "ungraded"] + (ring.length > 3 ? (j % 2 ? 6 : -6) : 0);
      const [x, y] = pt(C, C, r, a);
      pos[c.claim_id] = [x, y];
      const size = 4.5 + (c.confidence ?? 0.4) * 4;
      const delay = (0.15 + (6 - RANK[c.grade || "ungraded"]) * 0.08 + n * 0.012).toFixed(2);
      const tw = (2 + ((n * 37) % 40) / 10).toFixed(1);
      const orth = c.stance === "orthodox";
      stars += `<a href="#/claim/${encodeURIComponent(c.claim_id)}" class="star ${c.needs_review ? "review" : ""} ${orth ? "orthodox" : ""}" data-id="${esc(c.claim_id)}" aria-label="${esc(`${orth ? "Mainstream account. " : ""}${c.text} ${GRADE_NAMES[c.grade || "ungraded"]}.`)}">
        <circle class="halo" cx="${f(x)}" cy="${f(y)}" r="${f(size * 2.1)}" fill="${gradeVar(c.grade)}" style="animation-delay:${delay}s, ${tw}s"/>
        <circle class="core" cx="${f(x)}" cy="${f(y)}" r="${f(size)}" fill="${orth ? "var(--ground)" : gradeVar(c.grade)}" style="animation-delay:${delay}s${orth ? `;stroke:${gradeVar(c.grade)}` : ""}"/>@hit:${c.claim_id}@</a>`;
      n++;
    });
    const [sx1, sy1] = pt(C, C, 56, a0 - 0.0001), [sx2, sy2] = pt(C, C, 368, a0);
    spokes += `<line x1="${f(sx1)}" y1="${f(sy1)}" x2="${f(sx2)}" y2="${f(sy2)}" class="spoke"/>`;
    if (ci === clusters.length - 1) {
      const [ex1, ey1] = pt(C, C, 56, a1), [ex2, ey2] = pt(C, C, 368, a1);
      spokes += `<line x1="${f(ex1)}" y1="${f(ey1)}" x2="${f(ex2)}" y2="${f(ey2)}" class="spoke"/>`;
    }
    const mid = (a0 + a1) / 2;
    const lower = Math.sin(rad(mid)) > 0.2;
    const rr = lower ? 418 : 404;
    const [p1x, p1y] = pt(C, C, rr, lower ? a1 - 2 : a0 + 2), [p2x, p2y] = pt(C, C, rr, lower ? a0 + 2 : a1 - 2);
    rim += `<path id="rim-${ci}" d="M${f(p1x)} ${f(p1y)} A${rr} ${rr} 0 0 ${lower ? 0 : 1} ${f(p2x)} ${f(p2y)}" fill="none"/>
      <text class="rim"><textPath href="#rim-${ci}" startOffset="50%" text-anchor="middle">${esc(name)}</textPath></text>`;
  });
  // A finger-sized target around each star, as large as its nearest neighbour allows.
  const all = Object.values(pos);
  stars = stars.replace(/@hit:([^@]+)@/g, (_, id) => {
    const [x, y] = pos[id];
    const gap = Math.min(...all.map(([a, b]) => Math.hypot(a - x, b - y) || Infinity));
    return `<circle class="hit" cx="${f(x)}" cy="${f(y)}" r="${f(Math.min(32, gap / 2))}"/>`;
  });
  const rings = [["established", "Established"], ["plausible_contested", "Contested"], ["speculative", "Speculative"], ["unsupported", "Unsupported"],
    ["contradicted", "Contradicted"], ["fabricated_provenance", "Fabricated source"], ["untestable", "Untestable"]]
    .map(([g, label]) => `<circle cx="${C}" cy="${C}" r="${RING[g]}" class="ring ${g === "untestable" ? "untestable" : ""}"/>
      <text class="ring-lbl" x="${C}" y="${C - RING[g] + 4}" text-anchor="middle" paint-order="stroke" stroke="var(--ground)" stroke-width="5">${label}</text>`).join("");
  const ticks = Array.from({ length: 72 }, (_, i) => {
    const major = i % 6 === 0;
    const [x1, y1] = pt(C, C, major ? 370 : 375, i * 5), [x2, y2] = pt(C, C, 386, i * 5);
    return `<line x1="${f(x1)}" y1="${f(y1)}" x2="${f(x2)}" y2="${f(y2)}" class="tick"/>`;
  }).join("");
  const edges = data.edges.filter((e) => pos[e.src] && pos[e.dst]).map((e, i) =>
    `<line x1="${f(pos[e.src][0])}" y1="${f(pos[e.src][1])}" x2="${f(pos[e.dst][0])}" y2="${f(pos[e.dst][1])}" pathLength="1" class="edge" style="animation-delay:${(1.1 + i * 0.18).toFixed(2)}s"/>`).join("");
  const rivalsLines = (data.head_to_head || []).filter((r) => pos[r.alternative.claim_id] && pos[r.orthodox.claim_id]).map((r, i) => {
    const [a, b] = [pos[r.alternative.claim_id], pos[r.orthodox.claim_id]];
    return `<line x1="${f(a[0])}" y1="${f(a[1])}" x2="${f(b[0])}" y2="${f(b[1])}" class="rival-edge" style="animation-delay:${(1.4 + i * 0.12).toFixed(2)}s"/>`;
  }).join("");
  return `<svg class="orrery" viewBox="-36 -36 872 872" role="group" aria-label="Chart of claims: each star is a claim placed by topic around the circle and by verdict from the centre outward. Hollow stars are mainstream accounts.">
    <g class="spin"><circle cx="${C}" cy="${C}" r="390" class="ring"/><circle cx="${C}" cy="${C}" r="366" class="ring"/>${ticks}</g>
    ${spokes}${rings}${rim}${edges}${rivalsLines}
    <use href="#g-sun" class="sun" x="${C - 20}" y="${C - 20}" width="40" height="40"/>
    ${stars}</svg>`;
}

function bindTips(root) {
  const tip = $("tip");
  const byId = Object.fromEntries((state.dash?.claims || []).map((c) => [c.claim_id, c]));
  const show = (el, x, y) => {
    const c = byId[el.dataset.id];
    if (!c) return;
    tip.innerHTML = `${c.stance === "orthodox" ? `<span class="small muted">Mainstream account</span>` : ""}<strong>${esc(c.text)}</strong><span style="color:${gradeText(c.grade)}">${esc(GRADE_NAMES[c.grade || "ungraded"])}</span>${c.confidence != null ? `, confidence ${c.confidence.toFixed(2)}` : ""}${c.needs_review ? ". Needs review." : ""}`;
    tip.hidden = false;
    const r = tip.getBoundingClientRect();
    tip.style.left = `${Math.min(innerWidth - r.width - 12, Math.max(12, x + 14))}px`;
    tip.style.top = `${Math.min(innerHeight - r.height - 12, Math.max(12, y + 14))}px`;
  };
  root.querySelectorAll(".star").forEach((el) => {
    el.addEventListener("pointermove", (e) => show(el, e.clientX, e.clientY));
    el.addEventListener("pointerleave", () => { tip.hidden = true; });
    el.addEventListener("focus", () => { const b = el.getBoundingClientRect(); show(el, b.right, b.top); });
    el.addEventListener("blur", () => { tip.hidden = true; });
  });
}

/* ======================= Shared pieces ======================= */
function pigmentBand(counts, total) {
  const order = TALLY_ORDER.filter((g) => counts[g]);
  return `<div class="band" role="img" aria-label="${esc(order.map((g) => `${counts[g]} ${GRADE_NAMES[g].toLowerCase()}`).join(", "))}">
      ${order.map((g) => `<span style="width:${(counts[g] / total) * 100}%;background:${gradeVar(g)}"></span>`).join("")}</div>
    <ul class="band-key">${order.map((g) => `<li><span class="swatch" style="background:${gradeVar(g)}"></span>${esc(GRADE_NAMES[g])} ${counts[g]}</li>`).join("")}</ul>`;
}
function rivalSide(c, side) {
  return `<a class="side ${side}" href="#/claim/${encodeURIComponent(c.claim_id)}">
    <span class="side-lbl">${side === "orthodox" ? "Mainstream account" : "Alternative account"}</span>
    ${dial(c.grade, c.confidence, { compact: true })}
    <span class="side-grade" style="color:${gradeText(c.grade)}">${esc(GRADE_NAMES[c.grade || "ungraded"])}${c.confidence != null ? `<span class="muted">, confidence ${c.confidence.toFixed(2)}</span>` : ""}</span>
    <span class="side-text">${esc(c.text)}</span></a>`;
}
function duel(row) {
  const a = RANK[row.alternative.grade || "ungraded"], o = RANK[row.orthodox.grade || "ungraded"];
  const lead = !row.alternative.grade || !row.orthodox.grade ? "These two can't be compared until both are graded."
    : a > o ? "On the evidence so far, the alternative account grades higher."
    : o > a ? "On the evidence so far, the mainstream account grades higher." : "On the evidence so far, the two accounts grade the same.";
  return `<li class="duel frame"><h3>${esc(row.topic)}</h3>
    <div class="sides">${rivalSide(row.alternative, "alternative")}<span class="vs" aria-hidden="true">against</span>${rivalSide(row.orthodox, "orthodox")}</div>
    <p class="small muted lead">${lead}</p></li>`;
}
const duels = (rows) => rows.length ? `<ul class="duels">${rows.map(duel).join("")}</ul>` : `<p class="empty">No rival accounts on file yet.</p>`;

async function getDashboard(force = false) {
  if (state.dash && !force) return state.dash;
  const d = await api("/api/dashboard");
  d.claims = (d.claims || []).map(withStanding);
  for (const r of d.head_to_head || []) { r.alternative = withStanding(r.alternative); r.orthodox = withStanding(r.orthodox); }
  return (state.dash = d);
}

/* ======================= Views ======================= */
async function viewHome() {
  const d = await getDashboard();
  const h2h = d.head_to_head || [];
  const want = ["Age of the Sphinx", "Cause of the Younger Dryas", "Predynastic stone vessels", "Ganzfeld results"];
  const homeDuels = want.map((t) => h2h.find((r) => r.topic === t)).filter(Boolean);
  const shown = homeDuels.length === want.length ? homeDuels : h2h.slice(0, 4);
  paint(`<div class="page">
    <section class="hero">
      <div>
        <h1 class="display" tabindex="-1">Put the hidden history and the official story on the same scale.</h1>
        <p class="lede">Truth-Decoder starts from the claims mainstream scholarship tends to wave away: lost civilisations, ancient astronomy, psi, esoteric texts. It grades them, and the mainstream's own answers, against the evidence by the same rules. Authority counts for nothing; only what the evidence shows counts.</p>
        <div class="actions">${isPreview() ? `<a class="btn solid" href="#/claims">Read the claims</a>` : `<a class="btn solid" href="#/decode">Decode a passage</a>`}<a class="btn ghost" href="#/dashboard">Open the dashboard</a></div>
      </div>
      <div class="seal-wrap">${seal()}</div>
    </section>

    <section class="landing-section" aria-labelledby="trial">
      <h2 class="section-title" id="trial">Both accounts on trial</h2>
      <p class="muted" style="max-width:68ch">Where an alternative researcher and the mainstream give rival answers to the same question, both are graded on the same scale from the same evidence. Neither side gets credit for being orthodox or for being unorthodox.</p>
      ${duels(shown)}
      ${h2h.length > shown.length ? `<p class="small" style="margin:14px 0 0"><a href="#/dashboard/rivals">See all ${h2h.length} contests</a></p>` : ""}
    </section>

    <section class="landing-section" aria-labelledby="ledger">
      <h2 class="section-title" id="ledger">The anomaly ledger</h2>
      <p class="muted" style="max-width:68ch">Observations the standard account struggles with, kept on file whatever happens to them. ${d.anomalies?.by_status?.open || 0} are open, ${d.anomalies?.by_status?.disputed_observation || 0} are disputed, and ${d.anomalies?.by_status?.overturned_consensus || 0} overturned the consensus of their day.</p>
      <ul class="ledger-strip">${(d.anomaly_highlights || []).map((a) => `<li><a class="frame" href="#/anomalies/${encodeURIComponent(a.anomaly_id)}">${statusChip(a.status)}<span class="lh-title">${esc(a.title)}</span><span class="small muted">${esc(a.observation)}</span></a></li>`).join("")}</ul>
      <p class="small" style="margin:14px 0 0"><a href="#/anomalies">Open the ledger</a></p>
    </section>

    <section class="landing-section" aria-labelledby="how">
      <h2 class="section-title" id="how">How a claim is weighed</h2>
      <ol class="steps">
        <li><span class="step-mark">1</span><h3>Split it into claims</h3><p>A passage is broken into single statements, and "this happened" is kept apart from "this means".</p></li>
        <li><span class="step-mark">2</span><h3>Trace the source</h3><p>Each claim is followed back to its origin. Anything resting on a fabricated text stops here.</p></li>
        <li><span class="step-mark">3</span><h3>Gather both sides</h3><p>Evidence comes evenly from independent researchers and their critics, and is ranked by what it is, from replicated data to testimony, never by who produced it or where it was published.</p></li>
        <li><span class="step-mark">4</span><h3>Argue, then judge</h3><p>One model argues for, another against, citing only the sources. A third grades the claim.</p></li>
      </ol>
    </section>

    <section class="landing-section" aria-labelledby="archive">
      <h2 class="section-title" id="archive">What the archive holds</h2>
      <p class="muted">${d.totals.claims} claims weighed against ${d.totals.sources} sources and ${d.totals.evidence} pieces of evidence. ${d.totals.needs_review} ${d.totals.needs_review === 1 ? "is" : "are"} flagged for review.</p>
      ${pigmentBand(d.grade_counts, d.totals.claims)}
    </section>
  </div>
  <footer class="foot">Verdicts are only as good as the evidence on file, and any of them can change when new evidence arrives. Sources marked "Detail to verify" still need checking against their originals.</footer>`);
}

async function viewDashboard() {
  const d = await getDashboard(true);
  const max = Math.max(...Object.values(d.grade_counts), 1);
  const tally = TALLY_ORDER.filter((g) => d.grade_counts[g]).map((g, i) => `
    <span>${esc(GRADE_NAMES[g])}</span>
    <span class="bar-track"><span class="bar-fill" style="display:block;width:${(d.grade_counts[g] / max) * 100}%;background:${gradeVar(g)};animation-delay:${(0.3 + i * 0.07).toFixed(2)}s"></span></span>
    <span class="n">${d.grade_counts[g]}</span>`).join("");
  const tmax = Math.max(...Object.values(d.tiers), 1);
  const tiers = [1, 2, 3, 4, 5, 6].map((t) => `<div><span>${d.tiers[t] || 0}</span><span class="col" style="height:${((d.tiers[t] || 0) / tmax) * 64 + 2}px;opacity:${1 - (t - 1) * 0.12}"></span><span>Tier ${t}</span></div>`).join("");
  const lmax = Math.max(...Object.values(d.layers), 1);
  const layers = ["advocate", "counter", "primary", "neutral"].filter((l) => d.layers[l]).map((l) => `
    <span>${LAYER_NAMES[l]}</span><span class="bar-track"><span class="bar-fill" style="display:block;width:${(d.layers[l] / lmax) * 100}%;background:var(--gold)"></span></span><span class="n">${d.layers[l]}</span>`).join("");
  const review = d.claims.filter((c) => c.needs_review);
  const legend = ["documented", "plausible_contested", "speculative", "unsupported", "contradicted", "fabricated_provenance", "untestable"]
    .map((g) => `<li><span class="swatch" style="background:${gradeVar(g)}"></span>${g === "documented" ? "Documented or established" : GRADE_NAMES[g]}</li>`).join("");
  paint(`<div class="page">
    <h1 class="title" tabindex="-1" style="margin-top:26px">The sky of claims</h1>
    <p class="lede">Each star is a claim, grouped by topic around the circle. The nearer a star sits to the centre, the stronger its evidence. Hollow stars are mainstream accounts; dashed lines join them to the alternative claims they compete with. Gold lines join claims that depend on each other. Select a star to open it.</p>
    <div class="dash">
      <div><div class="orrery-wrap">${orrery(d)}</div><p class="small" style="margin:4px 0 0"><a href="#/constellation">Open the archive in 3D</a></p><ul class="legend">${legend}<li><span class="swatch" style="background:transparent;box-shadow:0 0 0 2px var(--g-speculative)"></span>Needs review</li>
        <li><span class="swatch hollow"></span>Mainstream account</li><li><span class="dash-key" aria-hidden="true"></span>Rival accounts</li></ul></div>
      <div class="stat-col">
        <section class="stat frame"><h2>Verdicts</h2><div class="tally">${tally}</div>
          <p class="small muted" style="margin:12px 0 0">${d.totals.claims} claims, ${d.totals.sources} sources, ${d.totals.evidence} pieces of evidence.</p>
          ${state.health?.mode === "preview" ? "" : `<p class="small" style="margin:8px 0 0"><a href="/api/export/dossiers.md" download>Export the whole archive as Markdown</a></p>`}</section>
        <section class="stat frame"><h2>Anomaly ledger</h2><div class="tally">${Object.keys(ANOMALY_STATUS).filter((k) => d.anomalies?.by_status?.[k]).map((k) => `
            <span>${esc(ANOMALY_STATUS[k][0])}</span><span class="bar-track"><span class="bar-fill" style="display:block;width:${(d.anomalies.by_status[k] / Math.max(...Object.values(d.anomalies.by_status), 1)) * 100}%;background:${ANOMALY_STATUS[k][1]}"></span></span><span class="n">${d.anomalies.by_status[k]}</span>`).join("")}</div>
          <p class="small" style="margin:10px 0 0"><a href="#/anomalies">Open the ledger</a></p></section>
        <section class="stat frame"><h2>Flagged for review</h2>${review.length ? `<ul class="review-list">${review.map((c) =>
          `<li><a href="#/claim/${encodeURIComponent(c.claim_id)}">${esc(c.text)}</a></li>`).join("")}</ul>` : `<p class="empty">Nothing is waiting for review.</p>`}</section>
        <section class="stat frame"><h2>Source checks</h2>
          <p class="small" style="margin:0">${d.totals.unverified ?? 0} source${d.totals.unverified === 1 ? "" : "s"} still ${d.totals.unverified === 1 ? "has" : "have"} a detail to verify${d.totals.retracted ? `, and ${d.totals.retracted} ${d.totals.retracted === 1 ? "is" : "are"} retracted` : ""}.</p>
          ${isPreview() ? needsApp("Checking them against OpenAlex") : `<div class="decoder-actions"><button class="btn ghost small" id="verify-btn">Check sources against OpenAlex</button></div>
          <div id="verify-out" class="small" role="status"></div>`}</section>
        <section class="stat frame"><h2>Strength of the evidence</h2><div class="tiers">${tiers}</div>
          <p class="small muted" style="margin:8px 0 0">Tiers rank the kind of evidence, not who produced it: tier 1 is replicated data, tier 6 is testimony.</p></section>
        <section class="stat frame"><h2>Where the sources stand</h2><div class="tally">${layers}</div></section>
        ${isPreview() ? "" : `<section class="stat frame"><h2>Grading line-up</h2><p class="small" style="margin:0">${d.jury?.length ? `Jury: ${d.jury.map((x) => esc(fmtModel(x))).join(", ")}` : `Judge: ${esc(fmtModel(d.models.judge))}`}<br>Advocate: ${esc(fmtModel(d.models.advocate))}<br>Critic: ${esc(fmtModel(d.models.critic))}</p>
          <p class="small" style="margin:10px 0 0"><a href="#/models">Change models</a></p></section>`}
      </div>
    </div>
    <section class="landing-section" id="rivals" aria-labelledby="rivals-h">
      <h2 class="section-title" id="rivals-h" tabindex="-1">Head to head</h2>
      <p class="muted" style="max-width:68ch">Every contest between an alternative account and the mainstream one, graded by the same rules from the same evidence.</p>
      ${duels(d.head_to_head || [])}
    </section></div>`, parseRoute(location.hash).id === "rivals" ? "#rivals-h" : null);
  bindTips($("view"));
  $("verify-btn")?.addEventListener("click", runVerify);
}

async function runVerify() {
  const out = $("verify-out");
  $("verify-btn").disabled = true;
  out.textContent = "Checking each DOI, title, year and retraction status. This can take a minute.";
  try {
    const r = await api("/api/sources/verify", { method: "POST" });
    const flagged = r.items.filter((i) => ["mismatched", "retracted", "suggested", "error"].includes(i.result));
    out.innerHTML = `<p style="margin:10px 0 6px">Checked ${r.checked}: ${r.confirmed} confirmed, ${r.mismatched} pointing to the wrong work, ${r.retracted} retracted, ${r.suggested} with a suggested DOI, ${r.not_found} not found, ${r.skipped} not indexed.${r.stopped_early ? ` Stopped early: ${esc(r.stopped_early)}` : ""}</p>
      ${flagged.length ? `<ul class="review-list">${flagged.map((i) => `<li><strong>${esc(i.title || i.source_id)}</strong>: ${esc(i.note)}</li>`).join("")}</ul>` : ""}`;
  } catch (err) {
    out.innerHTML = `<span class="error">${esc(err.message)}</span>`;
  } finally {
    $("verify-btn").disabled = false;
  }
}

/* ---------- Claims workspace ---------- */
function renderRail() {
  const list = $("claim-list");
  if (!list) return;
  const q = ($("filter")?.value || "").trim().toLowerCase();
  const groups = {};
  for (const c of state.claims) {
    if (q && !`${c.text} ${c.originator || ""} ${c.cluster}`.toLowerCase().includes(q)) continue;
    (groups[c.cluster] ||= []).push(c);
  }
  // Alternative and neutral claims lead each group; mainstream accounts follow.
  for (const g of Object.values(groups)) g.sort((a, b) => (a.stance === "orthodox") - (b.stance === "orthodox"));
  const clusters = Object.keys(groups).sort((a, b) => (a === "Your claims" ? -1 : b === "Your claims" ? 1 : a.localeCompare(b)));
  list.innerHTML = clusters.length ? clusters.map((name) => `<p class="cluster">${esc(name)}</p>
    ${groups[name].map((c) => {
      const v = { ...standingVerdict(c.latest, c.last_graded).verdict, needs_review: c.latest?.needs_review };
      return `<button class="claim-link" data-id="${esc(c.claim_id)}" aria-current="${c.claim_id === state.selected}">
        <span class="pip ${c.stance === "orthodox" ? "hollow" : ""}" style="background:${c.stance === "orthodox" ? "transparent" : gradeVar(v.grade)};color:${gradeVar(v.grade)}" aria-hidden="true"></span>
        <span>${c.stance === "orthodox" ? `<span class="stance-tag">Mainstream account</span>` : ""}<span class="text">${esc(c.text)}</span><span class="rail-grade">${esc(GRADE_NAMES[v.grade] || "Not graded")}</span>${v.needs_review ? `<span class="flagged">Needs review</span>` : ""}</span></button>`;
    }).join("")}`).join("") : `<p class="empty" style="padding:0 16px">No claims match.</p>`;
}

function sourceLabel(e) {
  const first = e.authors && e.authors[0] ? e.authors[0].split(" (")[0].split(" ").slice(-1)[0] : (e.source_title || "").split(" ")[0];
  return e.year && e.year > 0 ? `${first} ${e.year}` : first;
}
function evidenceItem(e) {
  const link = e.doi ? `https://doi.org/${encodeURI(e.doi)}` : safeUrl(e.url);
  const title = link ? `<a href="${esc(link)}" target="_blank" rel="noopener noreferrer">${esc(e.source_title)}</a>` : esc(e.source_title);
  const year = e.year && e.year > 0 ? ` (${e.year})` : "";
  const tname = EVIDENCE_TYPES[e.evidence_type]?.[0];
  const tier = e.tier ? `<span class="tier">Tier ${e.tier}${tname ? `, ${esc(tname.toLowerCase())}` : ""}</span>. ` : "";
  const verify = e.needs_verification ? ` <span class="verify">Detail to verify.</span>` : "";
  const origin = e.origin_claim_id && e.origin_claim_id !== state.selected
    ? ` Filed under <a href="#/claim/${encodeURIComponent(e.origin_claim_id)}">another claim</a>.` : "";
  const citing = e.doi && e.source_id && !isPreview() ? ` <button class="cite" data-citing="${esc(e.source_id)}">Who cites this?</button>` : "";
  return `<li id="ev-${esc(e.evidence_id)}" class="t${e.tier || 6}"><p class="summary">${esc(e.summary)}</p><p class="src">${tier}${title}${year}.${verify}${origin}${citing}</p></li>`;
}
const evidenceList = (items, emptyText) => items.length ? `<ul class="evidence">${items.map(evidenceItem).join("")}</ul>` : `<p class="empty">${emptyText}</p>`;
const sentences = (items, labels) => (items || []).map((r) =>
  `<p>${esc(r.sentence)}${(r.cites || []).map((c) => `<button class="cite" data-cite="${esc(c)}">${esc(labels[c] || c)}</button>`).join("")}</p>`).join("");

function renderDetail(d) {
  const { verdict: v, passed } = standingVerdict(d.latest, d.last_graded);
  const c = d.claim;
  const labels = {};
  for (const e of [...d.evidence, ...(d.related || [])]) labels[e.evidence_id] = sourceLabel(e);
  const byStance = (s) => d.evidence.filter((e) => e.stance === s);
  const other = d.evidence.filter((e) => e.stance === "qualifies" || e.stance === "context");
  const isGold = (v.judged_by || "").startsWith("gold");
  const goldNote = d.gold && !isGold && d.gold.grade
    ? ` Hand-graded verdict: ${esc(GRADE_NAMES[d.gold.grade])}${d.gold.grade !== v.grade ? ", which differs from the latest run" : ""}.` : "";
  const heuristic = (v.judged_by || "").startsWith("fake:") ? " Offline heuristic, not a model judgement." : "";
  const judgedBy = isGold ? "Graded by hand from the evidence on file." : (v.judged_by || "").startsWith("jury:")
    ? `Judged by a jury of ${(v.jury || []).filter((r) => r.valid !== false).length}, version ${v.version}.`
    : `Judged by ${esc(fmtModel(v.judged_by) || "nobody yet")}, version ${v.version ?? "none"}.${heuristic}`;
  const provenance = (d.provenance || []).map((p) => ` Derived from ${esc(p.title)}${p.provenance_status === "fabricated" ? ", a source whose claimed origin is false" : ""}.`).join("");
  const disamb = (d.disambiguation || []).map((n) => ` ${esc(n.note)}`).join("");
  const preview = state.health?.mode === "preview";
  const failed = "The last answer failed its checks, so it was not used.";
  const status = passed ? `<span class="flag">${passed.status === "needs_review" ? failed : "The last run had no evidence to weigh."} This is the verdict before it.</span>`
    : v.status === "needs_review" && !v.grade ? `<span class="flag">${failed}</span>`
    : v.status === "needs_evidence" ? `<span class="flag">Nothing on file supports or opposes it yet. That is not a verdict against it. Add sources, then grade it.</span>` : v.needs_review ? `<span class="flag">Needs review</span>` : "";

  $("detail").innerHTML = `
    <div class="claim-meta">${STANCE_NAMES[c.stance] ? `<span class="stance-tag ${esc(c.stance)}">${esc(STANCE_NAMES[c.stance])}</span>` : ""}<span>${esc(TYPE_NAMES[c.claim_type] || c.claim_type)}</span>${c.originator ? `<span>Raised by ${esc(c.originator)}</span>` : ""}${c.origin_ref ? `<span>${esc(c.origin_ref)}</span>` : ""}</div>
    <h1 class="statement" id="claim-heading" tabindex="-1">${esc(c.text)}</h1>
    <div class="verdict" style="--grade-color:${gradeText(v.grade)}">
      <div>${dial(v.grade, v.confidence)}</div>
      <div class="dial-readout"><span class="grade-name">${esc(v.grade ? GRADE_NAMES[v.grade] : "Not graded")}</span>
        ${v.confidence != null ? `<span class="confidence">Confidence ${v.confidence.toFixed(2)}, shown by the inner gold arc</span>` : ""}${status}</div>
    </div>
    <p class="provenance-line">${judgedBy}${goldNote}${provenance}${disamb}</p>
    ${c.claim_type === "metaphysical" ? "" : preview ? needsApp("Finding and adding evidence, and running a verdict again,", "need") : `<div class="actions-row"><button class="btn ghost" id="rerun">Re-run verdict</button>
      <a class="btn ghost" href="/api/claims/${encodeURIComponent(c.claim_id)}/dossier.md" download>Export dossier</a><span id="rerun-status" role="status"></span></div>`}
    ${d.rivals?.length ? `<section class="block rival-block"><h2>${c.stance === "orthodox" ? "The alternative account" : "The rival account"}</h2>
      <p class="small muted" style="margin:0 0 10px">${c.stance === "orthodox" ? "The alternative answer to the same question, graded by the same rules." : "The mainstream answer to the same question, graded by the same rules. Being orthodox earns it no credit."}</p>
      <ul class="rival-list">${d.rivals.map(withStanding).map((r) => `<li><a href="#/claim/${encodeURIComponent(r.claim_id)}">${dial(r.grade, r.confidence, { compact: true })}
        <span><span class="side-grade" style="color:${gradeText(r.grade)}">${esc(GRADE_NAMES[r.grade || "ungraded"])}${r.confidence != null ? `<span class="muted">, confidence ${r.confidence.toFixed(2)}</span>` : ""}</span>
        <span class="side-text">${esc(r.text)}</span></span></a></li>`).join("")}</ul></section>` : ""}
    ${v.rationale?.length ? `<section class="block rationale"><h2>Why this verdict</h2>${sentences(v.rationale, labels)}</section>` : ""}
    ${passed?.status === "needs_review" && passed.notes?.length ? `<section class="block notes"><h2>Why the last answer was not used</h2><ul>${passed.notes.map((n) => `<li>${esc(n)}</li>`).join("")}</ul></section>` : ""}
    ${v.notes?.length ? `<section class="block notes"><ul>${v.notes.map((n) => `<li>${esc(n)}</li>`).join("")}</ul></section>` : ""}
    ${v.jury?.length ? `<section class="block"><h2>How the jury voted</h2><ul class="jury">${v.jury.map((r) =>
      `<li><span class="swatch" style="background:${gradeVar(r.grade)}"></span><span>${esc(fmtModel(r.juror))}</span><strong style="color:${gradeText(r.grade)}">${esc(r.valid ? GRADE_NAMES[r.grade] || r.grade : "No vote")}</strong>${!r.valid && r.error ? `<span class="small muted jury-why">${esc(r.error)}</span>` : ""}</li>`).join("")}</ul></section>` : ""}
    ${c.claim_type === "metaphysical" || preview ? "" : gatherPanel()}
    ${c.claim_type === "metaphysical" ? "" : `<div class="ledger">
      <section class="for"><h3>For</h3>${evidenceList(byStance("supports"), "No supporting evidence on file.")}</section>
      <section class="against"><h3>Against</h3>${evidenceList(byStance("refutes"), "No refuting evidence on file.")}</section></div>`}
    ${other.length ? `<section class="extra block"><h3>Qualifies or gives context</h3>${evidenceList(other, "")}</section>` : ""}
    ${d.related?.length ? `<section class="extra block"><h3>Related evidence</h3>${evidenceList(d.related, "")}</section>` : ""}
    ${v.advocate?.length || v.critic?.length ? `<details class="arguments"><summary>Read the advocate and critic</summary><div class="arg-cols">
        <div><h3>Advocate</h3>${sentences(v.advocate, labels) || `<p class="empty">No case made.</p>`}</div>
        <div><h3>Critic</h3>${sentences(v.critic, labels) || `<p class="empty">No case made.</p>`}</div></div></details>` : ""}
    ${v.would_change_if ? `<section class="block"><h2>What would change this verdict</h2><p>${esc(v.would_change_if)}</p></section>` : ""}
    ${d.anomalies?.length ? `<section class="block"><h2>On the anomaly ledger</h2><ul class="a-claims">${d.anomalies.map((a) => `<li>${statusChip(a.status)} <a href="#/anomalies/${encodeURIComponent(a.anomaly_id)}">${esc(a.title)}</a></li>`).join("")}</ul></section>` : ""}
    ${d.analyses?.length ? `<section class="block" style="max-width:none"><h2>Analyses filed by skills</h2><p class="small muted" style="margin:0 0 8px">Context from agent skills. They don't change the verdict; only evidence does.</p>${d.analyses.map(analysisBlock).join("")}</section>` : ""}
    <section class="block wide-block" id="in-library" hidden></section>
    ${v.open_questions?.length ? `<section class="block"><h2>Open questions</h2><ul>${v.open_questions.map((q) => `<li>${esc(q)}</li>`).join("")}</ul></section>` : ""}
    ${d.dependencies?.length ? `<section class="block"><h2>Depends on</h2><ul>${d.dependencies.map((x) =>
      `<li><a href="#/claim/${encodeURIComponent(x.claim_id)}">${esc(x.text)}</a> <span class="small" style="color:${gradeText(x.grade)}">${esc(GRADE_NAMES[x.grade] || "Not graded")}</span></li>`).join("")}</ul></section>` : ""}
    ${d.dependents?.length ? `<section class="block"><h2>Claims that rely on this one</h2><ul>${d.dependents.map((x) =>
      `<li><a href="#/claim/${encodeURIComponent(x.claim_id)}">${esc(x.text)}</a></li>`).join("")}</ul></section>` : ""}
    ${d.history?.length > 1 ? `<section class="history"><h2 class="section-title" style="font-size:1.2rem">Verdict history</h2><table><tbody>${d.history.map((h) =>
      `<tr><td>v${h.version}</td><td>${esc(GRADE_NAMES[h.grade] || "Not graded")}</td><td>${h.confidence == null ? "" : h.confidence.toFixed(2)}</td><td>${esc(fmtModel(h.judged_by))}</td></tr>`).join("")}</tbody></table></section>` : ""}`;
  $("rerun")?.addEventListener("click", rerun);
  bindGather();
  moreInLibrary([c.claim_id, ...(d.rivals || []).map((r) => r.claim_id)]);
}

/* ---------- Gather evidence ---------- */
function gatherPanel() {
  const kinds = Object.entries(KIND_NAMES).map(([k, n]) => `<option value="${k}" ${k === "peer_review" ? "selected" : ""}>${esc(n)}</option>`).join("");
  return `<details class="gather frame" id="gather"><summary>Gather evidence</summary>
    <div class="gather-actions" id="gather-actions"></div>
    <div id="candidates"></div>
    <details class="manual" id="manual"><summary>Add a source by hand</summary>
      <div class="form-grid">
        <label class="wide">Title<input id="ev-title" required></label>
        <label>Authors<input id="ev-authors" placeholder="Comma-separated"></label>
        <label>Year<input id="ev-year" inputmode="numeric"></label>
        <label>DOI<input id="ev-doi" placeholder="10.xxxx/..." spellcheck="false"></label>
        <label>Link<input id="ev-url" placeholder="https://" spellcheck="false"></label>
        <label>Kind of source<select id="ev-kind">${kinds}</select></label>
        <label>Who it comes from<select id="ev-layer"><option value="counter">Critics</option><option value="advocate">Supporters</option><option value="primary">Primary text</option><option value="neutral" selected>Neutral</option></select></label>
        <label>What it does to the claim<select id="ev-stance"><option value="supports">Supports it</option><option value="refutes">Refutes it</option><option value="qualifies">Qualifies it</option><option value="context">Gives context</option></select></label>
        <label class="wide">What kind of evidence it offers<select id="ev-type">${typeOptions("measurement")}</select></label>
        <label class="wide">Summary in your own words<textarea id="ev-summary" rows="3" placeholder="What does this source show about the claim?"></textarea></label>
        <label class="wide">Page or section<input id="ev-locator" placeholder="Optional"></label>
      </div>
      <div class="decoder-actions"><button class="btn solid" id="ev-add">Add evidence</button><span id="ev-status" role="status"></span></div>
    </details></details>`;
}

async function addEvidence(payload, statusEl) {
  try {
    const r = await api(`/api/claims/${encodeURIComponent(state.selected)}/evidence`, { method: "POST", body: JSON.stringify(payload) });
    await selectClaim(state.selected);
    const st = $("gather-status") || statusEl;
    $("gather")?.setAttribute("open", "");
    if (st) st.textContent = `Added. ${r.notes.join(" ")}`;
    return r;
  } catch (err) {
    if (statusEl) statusEl.innerHTML = `<span class="error">${esc(err.message)}</span>`;
    return null;
  }
}

function bindGather() {
  const actions = $("gather-actions");
  if (!actions) return;
  actions.innerHTML = gatherButtons();
  $("ev-add").addEventListener("click", () => {
    const v = (id) => $(id).value.trim();
    if (v("ev-title").length < 3) { fieldError("ev-title", "ev-status", "Give the source a title."); return; }
    if (v("ev-year") && !/^-?\d{1,4}$/.test(v("ev-year"))) { fieldError("ev-year", "ev-status", "Write the year as a number, like 1991."); return; }
    if (v("ev-summary").length < 10) { fieldError("ev-summary", "ev-status", "Write a sentence on what the source shows."); return; }
    addEvidence({
      source: { title: v("ev-title"), authors: v("ev-authors") ? v("ev-authors").split(",").map((a) => a.trim()) : [],
        year: v("ev-year") ? Number(v("ev-year")) : null, doi: v("ev-doi") || null, url: v("ev-url") || null,
        kind: v("ev-kind"), layer: v("ev-layer") },
      stance: v("ev-stance"), evidence_type: v("ev-type"), summary: v("ev-summary"), locator: v("ev-locator") || null,
    }, $("ev-status"));
  });
  bindGatherButtons();
}
function gatherButtons() {
  return `<button class="btn ghost small" id="scout-btn">Search papers and books</button>
    <button class="btn ghost small" id="fc-btn">Check published fact-checks</button>
    <span id="gather-status" class="small muted" role="status"></span>`;
}
function bindGatherButtons() {
  const id = encodeURIComponent(state.selected);
  $("scout-btn").addEventListener("click", () => runFinder(`/api/claims/${id}/scout`, "POST",
    "Searching papers and books: evidence for, against, and independent researchers' own work. This takes a few seconds."));
  $("fc-btn").addEventListener("click", () => runFinder(`/api/claims/${id}/factchecks`, "POST", "Searching published fact-checks."));
}

async function runFinder(path, method, message, heading = "") {
  const st = $("gather-status");
  $("gather")?.setAttribute("open", "");
  st.textContent = message;
  document.querySelectorAll(".gather-actions button").forEach((b) => { b.disabled = true; });
  try {
    const r = await api(path, { method });
    state.cands = r.candidates || [];
    const searched = r.queries ? `Searched for ${r.queries.map((q) => `"${esc(q.query)}" (${AIM_NAMES[q.aim] || "for"})`).join(", ")}. ` : "";
    st.textContent = `${state.cands.length} result${state.cands.length === 1 ? "" : "s"} below.`;
    const via = (r.service ? ` Found through ${esc(r.service)}.` : "") + (r.notes?.length ? ` ${r.notes.map(esc).join(" ")}` : "");
    const how = " Assess a result before adding it; nothing is filed until you choose.";
    $("candidates").innerHTML = `<p class="small muted" style="margin:12px 0 0">${heading ? `<strong>${esc(heading)}</strong> ` : ""}${searched}${state.cands.length} result${state.cands.length === 1 ? "" : "s"}.${via}${how}</p>
      ${state.cands.length ? `<ul class="cands">${state.cands.map(candItem).join("")}</ul>` : `<p class="empty">Nothing found. Try adding a source by hand.</p>`}`;
  } catch (err) {
    st.innerHTML = `<span class="error">${esc(err.message)}</span>`;
  } finally {
    document.querySelectorAll(".gather-actions button").forEach((b) => { b.disabled = false; });
  }
}

function candItem(c, i) {
  const meta = [c.venue, c.year, KIND_NAMES[c.kind] || c.kind, c.cited_by_count != null ? `cited ${c.cited_by_count} times` : null,
    c.influential ? "an influential citation" : null].filter(Boolean).map(esc).join(", ");
  const text = c.context ? `<p class="ctx">${esc(c.context)}</p>` : c.abstract ? `<p class="small" style="margin:6px 0 0">${esc(c.abstract.slice(0, 320))}${c.abstract.length > 320 ? "..." : ""}</p>` : `<p class="small muted" style="margin:6px 0 0">No abstract available.</p>`;
  const href = safeUrl(c.url);
  return `<li class="cand"><h4>${href ? `<a href="${esc(href)}" target="_blank" rel="noopener noreferrer">${esc(c.title)}</a>` : esc(c.title)}${c.is_retracted ? `<span class="badge retracted">Retracted</span>` : ""}</h4>
    <p class="meta">${meta}${c.on_file ? ". Already on file for this claim" : ""}${c.aim ? (c.aim === "independent" ? ". Found while looking for independent researchers' own work" : `. Found while looking for evidence ${c.aim === "challenge" ? "against" : "for"} the claim`) : ""}.</p>${text}
    ${c.on_file ? "" : `<div class="decoder-actions"><button class="btn ghost small" data-assess="${i}">Assess</button></div><div class="assess" id="as-${i}"></div>`}</li>`;
}

async function assessCandidate(i) {
  const c = state.cands[i];
  const box = $(`as-${i}`);
  box.innerHTML = `<span class="small muted">Reading the abstract and context.</span>`;
  try {
    const a = await api(`/api/claims/${encodeURIComponent(state.selected)}/assess`, { method: "POST", body: JSON.stringify(c) });
    const stances = ["supports", "refutes", "qualifies", "context"].map((s) => `<option value="${s}" ${s === a.stance ? "selected" : ""}>${{ supports: "Supports it", refutes: "Refutes it", qualifies: "Qualifies it", context: "Gives context" }[s]}</option>`).join("");
    const layers = [["counter", "Critics"], ["advocate", "Supporters"], ["neutral", "Neutral"], ["primary", "Primary text"]].map(([k, n]) => `<option value="${k}" ${k === a.layer ? "selected" : ""}>${n}</option>`).join("");
    box.innerHTML = `<p class="small" style="margin:0">${a.relevant ? "" : "<strong>Possibly not relevant.</strong> "}${esc(a.reason)}${a.notes.length ? " " + a.notes.map(esc).join(" ") : ""}</p>
      <div class="form-grid">
        <label>What it does to the claim<select id="as-st-${i}">${stances}</select></label>
        <label class="wide">What kind of evidence it offers<select id="as-ty-${i}">${typeOptions(a.evidence_type)}</select></label>
        <label>Who it comes from<select id="as-la-${i}">${layers}</select></label>
        <label class="wide">Summary (edit if needed)<textarea id="as-su-${i}" rows="2">${esc(a.summary)}</textarea></label>
      </div>
      <div class="decoder-actions"><button class="btn solid small" data-add="${i}">Add to evidence</button><span id="as-status-${i}" role="status"></span></div>`;
    c._kind = a.kind;
  } catch (err) {
    box.innerHTML = `<span class="error">${esc(err.message)}</span>`;
  }
}

function addCandidate(i) {
  const c = state.cands[i];
  addEvidence({
    source: { title: c.title, authors: c.authors || [], year: c.year, doi: c.doi, url: c.url, kind: c._kind || c.kind,
      layer: $(`as-la-${i}`).value, is_retracted: !!c.is_retracted, cited_by_count: c.cited_by_count, external_ids: c.external_ids || {} },
    stance: $(`as-st-${i}`).value, evidence_type: $(`as-ty-${i}`).value, summary: $(`as-su-${i}`).value.trim(), origin: c.origin,
    locator: c.origin === "citation" ? "Citation context" : null,
  }, $(`as-status-${i}`));
}

async function selectClaim(id) {
  const box = $("detail"), again = box.dataset.claim === id;
  state.selected = id;
  renderRail();
  box.inert = !again;  // the claim on screen isn't the one chosen any more: nothing in it can be pressed
  const arrived = again ? () => {} : whenSlow(() => { delete box.dataset.claim; box.innerHTML = `<p class="muted">Loading.</p>`; $("route-status").textContent = "Loading."; });
  try {
    const d = await api(`/api/claims/${encodeURIComponent(id)}`);
    const row = state.claims.find((c) => c.claim_id === id);
    if (row && d.latest && row.latest?.version !== d.latest.version) { row.latest = d.latest; row.last_graded = d.last_graded; renderRail(); }
    renderDetail(d);
    box.dataset.claim = id;
  } catch (err) {
    state.selected = null;
    delete box.dataset.claim;
    box.innerHTML = `<h1 class="statement" id="claim-heading" tabindex="-1">Can't open this claim</h1><p class="error">${esc(err.message)}</p>`;
  }
  arrived();
  box.inert = false;
  $("route-status").textContent = "";
}

async function viewClaims(id, { openDecoder = false } = {}) {
  state.claims = await api("/api/claims");
  const target = id || state.selected || state.claims[0]?.claim_id, first = state.painted === undefined;
  paint(`<div class="layout">
    <nav class="rail" aria-label="Claims">
      <label class="visually-hidden" for="filter">Filter claims</label>
      <input id="filter" type="search" placeholder="Filter claims" autocomplete="off">
      <div id="claim-list"></div>
    </nav>
    <div class="work">
      ${isPreview() ? (openDecoder ? needsApp("Decoding a passage of your own") : "") : `<details class="decoder frame" id="decoder" ${openDecoder ? "open" : ""}>
        <summary>Decode a passage</summary>
        <label class="visually-hidden" for="decode-text">Passage to decode</label>
        <textarea id="decode-text" rows="3" placeholder="Paste a quote, transcript excerpt or passage. Each checkable claim is split out and graded against the evidence."></textarea>
        <div class="decoder-actions"><button class="btn solid" id="decode-btn">Decode claims</button><span id="decode-status" role="status"></span></div>
        <ol id="decode-results" class="decode-results"></ol>
      </details>`}
      <article id="detail"></article>
    </div></div>`, openDecoder ? "#decode-text" : null);
  if ($("decode-btn") && openDecoder && state.decodeText) { $("decode-text").value = state.decodeText; state.decodeText = null; }
  $("filter").addEventListener("input", renderRail);
  $("decode-btn")?.addEventListener("click", decode);
  $("decode-text")?.addEventListener("keydown", (e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) decode(); });
  if (!target) return;
  await selectClaim(target);
  if (openDecoder) { setTitle(); return; }
  land(null, first);
  // On a phone the list and the decoder come first; someone who asked for one claim starts at that claim.
  if (id && !state.scrollBack && matchMedia("(max-width: 820px)").matches) $("detail").scrollIntoView({ block: "start" });
}

async function rerun() {
  const btn = $("rerun");
  btn.disabled = true;
  $("rerun-status").textContent = state.health?.mode === "fake" ? "Running the offline heuristic." : "Grading. Large models can take a few minutes.";
  try {
    await api(`/api/adjudicate/${encodeURIComponent(state.selected)}`, { method: "POST" });
    state.claims = await api("/api/claims");
    await selectClaim(state.selected);
  } catch (err) {
    $("rerun-status").innerHTML = `<span class="error">${esc(err.message)}</span>`;
    btn.disabled = false;
  }
}

async function decode() {
  const text = $("decode-text").value.trim();
  const btn = $("decode-btn");
  const here = () => btn.isConnected;  // the decoder stays put while you move between claims
  if (text.length < 8) { fieldError("decode-text", "decode-status", "Paste at least a sentence to decode."); return; }
  btn.disabled = true;
  $("decode-results").innerHTML = "";
  $("decode-status").textContent = state.health?.mode === "fake" ? "Splitting claims with the offline heuristic." : "Splitting claims and grading new ones. This can take a few minutes.";
  try {
    const { claims } = await api("/api/decode", { method: "POST", body: JSON.stringify({ text }) }, here);
    $("decode-status").textContent = claims.length ? `Found ${claims.length} claim${claims.length === 1 ? "" : "s"}.` : "No checkable claims found in that text.";
    $("decode-results").innerHTML = claims.map((c) => `<li><a href="#/claim/${encodeURIComponent(c.claim_id)}">${esc(c.text)}</a>
      <span class="small muted">${c.error ? `Not graded: ${esc(String(c.error).replace(/\.$/, ""))}.${c.verdict?.grade ? ` The verdict on file stays: ${esc(GRADE_NAMES[c.verdict.grade])}.` : ""}` : `${esc(GRADE_NAMES[c.verdict?.grade] || "Not graded")}${c.matched ? ", matched a claim already on file" : ", new claim"}`}</span>${c.similar_to ? `
      <p class="small muted">Close to a claim on file: <a href="#/claim/${encodeURIComponent(c.similar_to.claim_id)}">${esc(c.similar_to.text.replace(/\.$/, ""))}</a>. It may say something different, so it has its own verdict.</p>` : ""}</li>`).join("");
    state.claims = await api("/api/claims", {}, here);
    renderRail();
  } catch (err) {
    $("decode-status").innerHTML = `<span class="error">${esc(err.message)}</span>`;
  } finally {
    btn.disabled = false;
  }
}

/* ---------- Lexicon ---------- */
function fitArc(fit) {
  const r = 26, c = 2 * Math.PI * r;
  return `<svg class="fit" viewBox="0 0 64 64" role="img" aria-label="Fit ${fit.toFixed(2)} out of 1">
    <circle cx="32" cy="32" r="${r}" class="track"/>
    <circle cx="32" cy="32" r="${r}" class="val" stroke-dasharray="${f(c * fit)} ${f(c)}" transform="rotate(-90 32 32)"/>
    <text x="32" y="37" text-anchor="middle">${fit.toFixed(2)}</text></svg>`;
}
async function viewLexicon() {
  const rows = await api("/api/lexicon");
  paint(`<div class="page">
    <h1 class="title" tabindex="-1" style="margin-top:26px">Esoteric terms and their modern counterparts</h1>
    <p class="lede">Each pairing is scored for fit, from 0 (no real correspondence) to 1 (the same idea). None is treated as identical, and the risk of overstating the link is shown beside it.</p>
    <ul class="lexicon">${rows.map((r) => `<li>${fitArc(r.fit)}
      <span class="eso">${esc(r.esoteric)}</span>
      <span class="mod">compared with ${esc(r.modern)}</span>
      <span class="facts"><span>Real science: ${esc(r.is_real_science)}</span><span>${r.edge_type === "OPERATIONALIZED_AS" ? "Testable proxy" : "Analogy only"}</span>
        <span class="risk-${esc(r.overstatement_risk)}">Overstatement risk: ${esc(r.overstatement_risk)}</span></span>
      <p class="note">${esc(r.note)}</p></li>`).join("")}</ul></div>`);
}

/* ---------- Models ---------- */
function presetMatches(p, cfg) {
  return p.roles && Object.entries(p.roles).every(([r, [prov, model]]) => cfg.roles[r]?.provider === prov && cfg.roles[r]?.model === model);
}
function renderModels(s, message = "") {
  if (s.preview) {
    paint(`<div class="page" style="max-width:980px">
      <h1 class="title" tabindex="-1" style="margin-top:26px">Models that can grade claims</h1>
      <p class="lede">The verdicts here were graded by hand from the evidence on file. In the app, models can grade new claims: one argues for, one against, and a third judges.</p>
      ${needsApp("Choosing models")}
      <section class="block" style="max-width:none;margin-top:26px"><h2>Line-ups the app offers</h2><ul class="presets" style="list-style:none;padding:0">${Object.values(s.presets).map((p) =>
        `<li class="preset frame" style="display:block;cursor:auto"><span class="p-label" style="display:block">${esc(p.label)}</span><span class="p-desc">${esc(p.description)}</span></li>`).join("")}</ul></section></div>`);
    return;
  }
  const roleRow = (key, label, purpose, entry, embedOnly) => {
    const disabled = s.editable ? "" : "disabled";
    const options = s.editable ? Object.entries(s.providers).filter(([, p]) => !embedOnly || p.embeds)
      .map(([k, p]) => `<option value="${esc(k)}" ${entry.provider === k ? "selected" : ""}>${esc(p.label)}</option>`).join("")
      : `<option>${esc(PROVIDER_NAMES[entry.provider] || entry.provider)}</option>`;
    return `<tr><th scope="row"><span class="role-name">${esc(label)}</span><span class="role-purpose">${esc(purpose)}</span></th>
      <td><label class="visually-hidden" for="prov-${key}">${esc(label)} provider</label><select id="prov-${key}" ${disabled}>${options}</select></td>
      <td><label class="visually-hidden" for="model-${key}">${esc(label)} model</label><input id="model-${key}" value="${esc(entry.model)}" spellcheck="false" ${disabled}></td></tr>`;
  };
  const presets = Object.entries(s.presets).map(([k, p]) => {
    const keys = p.providers.filter((x) => s.providers[x]?.key_env).map((x) =>
      `<span class="${s.keys[x] ? "key-ok" : "key-missing"}">${esc(s.providers[x].label)}${s.keys[x] ? " key found" : " key missing"}</span>`).join("");
    const current = s.editable && presetMatches(p, s);
    return `<label class="preset frame"><input type="radio" name="preset" value="${esc(k)}" ${current ? "checked" : ""} ${s.editable ? "" : "disabled"}>
      <span class="p-label">${esc(p.label)}${current ? " (in use)" : ""}</span><span class="p-desc">${esc(p.description)}</span>${keys ? `<span class="p-keys">${keys}</span>` : ""}</label>`;
  }).join("");
  const keyList = Object.entries(s.providers).filter(([, p]) => p.key_env).map(([k, p]) =>
    `<li><strong>${esc(p.label)}:</strong> ${s.keys[k] ? "key found." : `no key. Add <code>${esc(p.key_env)}</code> to backend/.env, then reopen this screen.`}</li>`).join("");
  paint(`<div class="page" style="max-width:980px">
    <h1 class="title" tabindex="-1" style="margin-top:26px">Choose which models grade claims</h1>
    <p class="lede">Claim text and evidence summaries are sent to the providers you choose. Cloud providers bill per token: each new claim takes three model calls, and re-checking the built-in set of hand-graded claims takes about 141.</p>
    ${s.note ? `<p class="flag" style="margin-top:16px">${esc(s.note)}</p>` : ""}
    ${!s.editable && !s.note ? `<p class="flag" style="margin-top:16px">Offline test mode is on. Set TD_LLM_MODE=live in backend/.env and restart to choose models.</p>` : ""}
    ${s.warnings?.length ? `<ul class="warnings">${s.warnings.map((w) => `<li>${esc(w)}</li>`).join("")}</ul>` : ""}
    <section class="block" style="max-width:none;margin-top:26px"><h2>Line-ups</h2><div class="presets">${presets}</div>
      ${s.editable ? `<div class="decoder-actions"><button class="btn solid" id="use-preset">Use this line-up</button><span id="preset-status" role="status"></span></div>` : ""}</section>
    <section class="block" style="max-width:none"><h2>Each role</h2><table class="roles"><tbody>
      ${Object.entries(ROLE_INFO).map(([r, [label, purpose]]) => roleRow(r, label, purpose, s.roles[r])).join("")}
      ${roleRow("embed", "Embeddings", "Finds related evidence and matches claims already on file. Changing it re-indexes everything on the next run.", s.embed, true)}
      </tbody></table>
      ${s.editable ? `<div class="decoder-actions"><button class="btn ghost" id="save-models">Save models</button><span id="models-status" role="status">${esc(message)}</span></div>` : ""}</section>
    ${juryBlock(s)}
    <section class="block"><h2>API keys</h2><ul>${keyList}</ul></section></div>`);
  $("save-jury")?.addEventListener("click", async () => {
    const jurors = [0, 1, 2].map((i) => ({ provider: $(`jp-${i}`).value, model: $(`jm-${i}`).value.trim() })).filter((x) => x.model);
    await saveModels({ jury: { enabled: $("jury-on").checked, jurors } }, $("jury-on").checked ? "Jury switched on." : "Jury switched off.", "jury-status", "save-jury");
  });
  $("use-preset")?.addEventListener("click", async () => {
    const choice = document.querySelector('input[name="preset"]:checked');
    if (!choice) { $("preset-status").textContent = "Pick a line-up first."; return; }
    await saveModels({ preset: choice.value }, `Switched to ${s.presets[choice.value].label}.`, "preset-status", "use-preset");
  });
  $("save-models")?.addEventListener("click", async () => {
    const roles = {};
    for (const r of Object.keys(ROLE_INFO)) roles[r] = { provider: $(`prov-${r}`).value, model: $(`model-${r}`).value };
    await saveModels({ roles, embed: { provider: $("prov-embed").value, model: $("model-embed").value } }, "Models saved.");
  });
}
function juryBlock(s) {
  const jury = s.jury || { enabled: false, jurors: [] };
  const rows = [0, 1, 2].map((i) => {
    const j = jury.jurors[i] || { provider: "anthropic", model: "" };
    const opts = Object.entries(s.providers).map(([k, p]) => `<option value="${k}" ${j.provider === k ? "selected" : ""}>${esc(p.label)}</option>`).join("");
    const dis = s.editable ? "" : "disabled";
    return `<tr><th scope="row"><span class="role-name">Juror ${i + 1}</span></th>
      <td><label class="visually-hidden" for="jp-${i}">Juror ${i + 1} provider</label><select id="jp-${i}" ${dis}>${opts}</select></td>
      <td><label class="visually-hidden" for="jm-${i}">Juror ${i + 1} model</label><input id="jm-${i}" value="${esc(j.model)}" placeholder="Leave empty to skip" spellcheck="false" ${dis}></td></tr>`;
  }).join("");
  return `<section class="block" style="max-width:none"><h2>Jury of judges</h2>
    <p class="muted" style="max-width:68ch">Instead of one judge, each juror grades the claim independently. The final grade is the lower median of their votes, and a split jury sends the claim to review. Judges from different model families share fewer blind spots. Each juror adds one model call per claim.</p>
    <label class="check"><input type="checkbox" id="jury-on" ${jury.enabled ? "checked" : ""} ${s.editable ? "" : "disabled"}> Use a jury</label>
    <table class="roles"><tbody>${rows}</tbody></table>
    ${s.editable ? `<div class="decoder-actions"><button class="btn ghost" id="save-jury">Save jury</button><span id="jury-status" role="status"></span></div>` : ""}</section>`;
}

async function saveModels(body, okText, statusId = "models-status", buttonId = "save-models") {
  try {
    const s = await api("/api/models", { method: "PUT", body: JSON.stringify(body) });
    state.health = await api("/api/health");
    setModeLine();
    renderModels(s);
    $(buttonId)?.focus({ preventScroll: true });
    setTimeout(() => { if ($(statusId)) $(statusId).textContent = okText; }, 50);
  } catch (err) {
    const st = $(statusId);
    if (st) st.innerHTML = `<span class="error">${esc(err.message)}</span>`;
  }
}
async function viewModels() { renderModels(await api("/api/models")); }

/* ---------- Coincidence test ---------- */
const COIN_EXAMPLES = {
  pyramid: { label: "Great Pyramid", text: "Base side = 230.33\nHeight = 146.6\nSlant height = 186.42\nKing's Chamber length = 10.47\nKing's Chamber width = 5.234\nKing's Chamber height = 5.974",
    note: "Commonly cited figures in metres. Check them against a survey such as Petrie's before relying on the result." },
  seked: { label: "A seked of 5½ palms", text: "Rise = 14\nRun = 11\nSlant = 17.804",
    note: "An Egyptian slope rule: 5½ palms of run for every cubit (7 palms) of rise, so 11 run to 14 rise. Compare its matches with the pyramid's." },
  table: { label: "A kitchen table", text: "Length = 1.83\nWidth = 0.91\nHeight = 0.76\nLeg thickness = 0.058\nOverhang = 0.12",
    note: "Ordinary furniture measurements, for a sense of how often everyday numbers match." },
};

function histogramSvg(r) {
  const W = 360, H = 150, n = r.histogram.length, max = Math.max(...r.histogram, 1), bw = W / n;
  const bars = r.histogram.map((c, k) => {
    const h = (c / max) * (H - 30);
    return `<rect class="hbar ${k >= r.observed.hits ? "tail" : ""}" x="${f(k * bw + 4)}" y="${f(H - 20 - h)}" width="${f(bw - 8)}" height="${f(h)}" style="animation-delay:${(k * 0.05).toFixed(2)}s"/>
      <text x="${f(k * bw + bw / 2)}" y="${H - 6}" text-anchor="middle">${k}</text>`;
  }).join("");
  const ox = r.observed.hits * bw + bw / 2;
  return `<svg class="hist" viewBox="0 0 ${W} ${H + 18}" role="img" aria-label="How many constants each random set matched. Your numbers matched ${r.observed.hits}.">
    ${bars}<line x1="${f(ox)}" y1="4" x2="${f(ox)}" y2="${H - 20}" class="obs"/>
    <text x="${f(ox)}" y="${H + 14}" text-anchor="middle" class="obs-lbl">Your numbers</text></svg>`;
}

function coinVerdict(p) {
  if (p < 0.01) return ["Unlikely to be chance under this model", "var(--g-established)"];
  if (p < 0.05) return ["Possibly more than chance", "var(--g-speculative)"];
  return ["Easily explained by chance", "var(--g-contradicted)"];
}

async function viewCoincidence() {
  const ALL_TARGETS = [...TDCoincidence.DEFAULT_TARGETS, ...TDCoincidence.PRECESSION_TARGETS];
  state.coinTargets = ALL_TARGETS;
  const nDefault = TDCoincidence.DEFAULT_TARGETS.length;
  const consts = ALL_TARGETS.map((c, i) => `${i === nDefault ? `<p class="small muted" style="margin:8px 0 2px">Precessional numbers (allow moving the decimal point to catch 4,320 or 432,000)</p>` : ""}<label class="check small"><input type="checkbox" class="ct" data-i="${i}" ${i < nDefault ? "checked" : ""}> ${esc(c.name)}</label>`).join("");
  paint(`<div class="page">
    <h1 class="title" tabindex="-1" style="margin-top:26px">Coincidence test</h1>
    <p class="lede">Claims that a monument or text "encodes" pi, the golden ratio or other constants rest on numerical matches. With enough numbers and enough ways to combine them, matches turn up by chance. This test counts the matches in your numbers, then repeats the search on thousands of random sets of numbers of similar size to see how often chance does as well.</p>
    <div class="coin">
      <section class="frame coin-form" aria-labelledby="coin-in">
        <h2 class="section-title" id="coin-in">Your numbers</h2>
        <div class="gather-actions" style="margin:0 0 10px">${Object.entries(COIN_EXAMPLES).map(([k, e]) => `<button class="btn ghost small" data-example="${k}">${esc(e.label)}</button>`).join("")}</div>
        <p class="small muted" id="coin-note" style="margin:0 0 8px">Enter one measurement per line, as name = value.</p>
        <label class="visually-hidden" for="coin-text">Measurements</label>
        <textarea id="coin-text" rows="7" spellcheck="false">${esc(COIN_EXAMPLES.pyramid.text)}</textarea>
        <fieldset class="coin-set"><legend>Constants to look for</legend>${consts}
          <label class="small muted" style="display:grid;gap:4px;margin-top:6px">Other constants (name = value, one per line)<textarea id="coin-extra" rows="2" spellcheck="false" placeholder="Precession degree = 72"></textarea></label></fieldset>
        <div class="form-grid">
          <label>How close counts as a match<select id="coin-tol"><option value="0.0005">Within 0.05%</option><option value="0.001">Within 0.1%</option><option value="0.005" selected>Within 0.5%</option><option value="0.01">Within 1%</option><option value="0.02">Within 2%</option></select></label>
          <label>Random numbers within<select id="coin-spread"><option value="1.5">a factor of 1.5</option><option value="2" selected>a factor of 2</option><option value="3">a factor of 3</option></select></label>
          <label>Random sets to try<select id="coin-sims"><option>1000</option><option selected>3000</option><option>10000</option></select></label>
        </div>
        <label class="check small"><input type="checkbox" id="coin-mult" checked> Allow multiplying or dividing by 2, 3 or 4</label>
        <label class="check small"><input type="checkbox" id="coin-shift"> Allow moving the decimal point</label>
        <div class="decoder-actions"><button class="btn solid" id="coin-run">Run the test</button><span id="coin-status" role="status"></span></div>
      </section>
      <section class="frame coin-out" id="coin-out"><p class="empty">Results appear here.</p></section>
    </div>
    <section class="block" style="margin-top:34px"><h2>Reading the result</h2><ul>
      <li>Choose the constants, the tolerance and the rules before you look at the numbers. Picking them afterwards finds matches that aren't there.</li>
      <li>A result that's unlikely to be chance doesn't show hidden knowledge. A simple design rule can produce several matches at once; try the seked example to see one that explains the pyramid's pi.</li>
      <li>The model assumes the alternative was "any numbers of similar size". If the real alternative is narrower, chance matches are more likely than shown.</li></ul></section></div>`);
  document.querySelectorAll("[data-example]").forEach((b) => b.addEventListener("click", () => {
    const e = COIN_EXAMPLES[b.dataset.example];
    $("coin-text").value = e.text;
    $("coin-note").textContent = e.note;
  }));
  $("coin-run").addEventListener("click", runCoincidence);
}

// The sums run in a worker so the page stays usable; leaving the page or starting again stops them.
let coinWorker = null;
function stopCoincidence() { coinWorker?.terminate(); coinWorker = null; }
function analyzeCoincidence(opts) {
  stopCoincidence();
  return new Promise((resolve, reject) => {
    let w;
    try { w = coinWorker = new Worker("coincidence-worker.js"); } catch (_) { /* no workers here: do it on the page */ }
    const here = () => { try { resolve(TDCoincidence.analyze(opts)); } catch (err) { reject(err); } };
    if (!w) { setTimeout(here, 30); return; }
    w.onmessage = (e) => { if (w === coinWorker) stopCoincidence(); if (e.data.error) reject(new Error(e.data.error)); else resolve(e.data.result); };
    w.onerror = (e) => { e.preventDefault(); if (w === coinWorker) stopCoincidence(); here(); };
    w.postMessage(opts);
  });
}
async function runCoincidence() {
  const out = $("coin-out"), st = $("coin-status"), current = latest("coincidence");
  const targets = [...document.querySelectorAll(".ct:checked")].map((c) => state.coinTargets[Number(c.dataset.i)])
    .concat(TDCoincidence.parseLines($("coin-extra").value));
  const unread = [...unreadLines($("coin-text").value, TDCoincidence.parseLines), ...unreadLines($("coin-extra").value, TDCoincidence.parseLines)];
  const skipped = unread.length ? `<p class="flag">Left out, because the app couldn't read ${unread.length === 1 ? "it" : "them"} as a number: ${unread.map(esc).join("; ")}.</p>` : "";
  st.textContent = "Running.";
  try {
    const r = await analyzeCoincidence({ measurements: TDCoincidence.parseLines($("coin-text").value), targets,
      tolerance: Number($("coin-tol").value), spread: Number($("coin-spread").value), simulations: Number($("coin-sims").value),
      multipliers: $("coin-mult").checked, decimalShift: $("coin-shift").checked });
    if (!current() || !out.isConnected) return;
    const [verdict, color] = coinVerdict(r.pValue);
    const pct = (x) => (x * 100 < 0.1 ? "under 0.1" : (x * 100).toFixed(x * 100 < 10 ? 1 : 0));
    const tight = r.observed.matches.length && r.observed.matches.every((m) => m.errorPct < (r.settings.tolerance * 100) / 4);
    out.innerHTML = `<h2 class="section-title" style="color:${textTint(color)}">${verdict}</h2>${skipped}
      <p>Your numbers match <strong>${r.observed.hits} of ${r.targets}</strong> constants. Random numbers of similar size match ${r.expected.toFixed(2)} on average, and do at least as well ${pct(r.pValue)}% of the time (p = ${r.pValue.toFixed(3)}, ${r.simulations} random sets, ${r.candidates} numbers built from each set).</p>
      ${histogramSvg(r)}
      ${r.observed.matches.length ? `<table class="matches"><thead><tr><th>Constant</th><th>Built from</th><th>Off by</th></tr></thead><tbody>${r.observed.matches.map((m) =>
        `<tr><td>${esc(m.target)}</td><td>${esc(m.expression)}</td><td>${m.errorPct.toFixed(3)}%</td></tr>`).join("")}</tbody></table>` : `<p class="empty">No matches within the tolerance.</p>`}
      ${tight ? `<p class="small muted">Every match is much closer than your tolerance. A tighter tolerance would make chance less likely, but only if you'd have chosen it before seeing these results.</p>` : ""}`;
    st.textContent = `Done: ${verdict.replace(/^./, (c) => c.toLowerCase())}.`;
  } catch (err) {
    if (!current() || !out.isConnected) return;
    st.textContent = "";
    out.innerHTML = `${skipped}<p class="error" role="alert">${esc(err.message)}</p>`;
  }
}

/* ---------- Anomaly ledger ---------- */
const ANOMALY_STATUS = {
  open: ["Open", "var(--gold)"],
  disputed_observation: ["Disputed observation", "var(--g-unsupported)"],
  partially_explained: ["Partly explained", "var(--g-plausible_contested)"],
  explained: ["Explained", "var(--g-untestable)"],
  overturned_consensus: ["Overturned the consensus", "var(--g-established)"],
};
const statusChip = (st) => {
  const [n, c] = ANOMALY_STATUS[st] || [st, "var(--ink-soft)"];
  return `<span class="a-status" style="--st:${c}">${esc(n)}</span>`;
};
const lines = (v) => v.split("\n").map((x) => x.trim()).filter(Boolean);
const bulletList = (items, empty) => items?.length ? `<ul>${items.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : `<p class="empty">${empty}</p>`;

async function viewAnomalies(id) {
  const data = await api("/api/anomalies");
  state.anomalies = data.anomalies;
  const filter = id ? "all" : state.anomalyFilter || "all";
  state.anomalyFilter = filter;
  const chips = [["all", "All", data.summary.total], ...Object.keys(ANOMALY_STATUS).map((k) => [k, ANOMALY_STATUS[k][0], data.summary.by_status[k] || 0])]
    .filter(([k, , c]) => k === "all" || c)
    .map(([k, n, c]) => `<button class="chip" data-afilter="${k}" aria-pressed="${k === filter}">${esc(n)} <span>${c}</span></button>`).join("");
  paint(`<div class="page">
    <h1 class="title" tabindex="-1" style="margin-top:26px">The anomaly ledger</h1>
    <p class="lede">Observations that don't fit the standard account. Each stays on file whatever happens to it, with every explanation on offer, so the ledger also records the times the anomaly won and the consensus changed.</p>
    <div class="chips" role="group" aria-label="Show anomalies by status">${chips}</div>
    <ul class="anomalies" id="anomaly-list"></ul>
    ${isPreview() ? needsApp("Logging an anomaly, or changing the status of one,") : logForm()}</div>`, id ? `details[data-aid="${CSS.escape(id)}"] summary` : null);
  renderAnomalyList(id);
  document.querySelectorAll("[data-afilter]").forEach((b) => b.addEventListener("click", () => {
    state.anomalyFilter = b.dataset.afilter;
    document.querySelectorAll("[data-afilter]").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
    renderAnomalyList();
  }));
  $("log-add")?.addEventListener("click", logAnomaly);
}

function renderAnomalyList(openId) {
  const f = state.anomalyFilter || "all";
  const rows = state.anomalies.filter((a) => f === "all" || a.status === f);
  $("anomaly-list").innerHTML = rows.map((a) => `<li class="anomaly frame" id="a-${esc(a.anomaly_id)}"><details data-aid="${esc(a.anomaly_id)}">
      <summary><span class="a-head">${statusChip(a.status)}${a.field ? `<span class="a-field">${esc(a.field)}</span>` : ""}${a.has_checks ? `<span class="a-field">Computed check</span>` : ""}</span>
        <h2>${esc(a.title)}</h2><p class="a-obs">${esc(a.observation)}</p></summary>
      <div class="a-body" id="ab-${esc(a.anomaly_id)}"></div></details></li>`).join("") || `<li class="empty">No anomalies with this status.</li>`;
  document.querySelectorAll("details[data-aid]").forEach((d) => d.addEventListener("toggle", () => { if (d.open) openAnomaly(d.dataset.aid); }));
  if (openId) {
    const d = document.querySelector(`details[data-aid="${CSS.escape(openId)}"]`);
    if (d) d.open = true;
  }
}

async function openAnomaly(id) {
  const box = $(`ab-${id}`);
  if (!box || box.dataset.loaded) return;
  box.innerHTML = `<p class="small muted">Loading.</p>`;
  try {
    const a = await api(`/api/anomalies/${encodeURIComponent(id)}`);
    box.dataset.loaded = "1";
    const claims = a.claims.map((c) => `<li><span class="swatch ${c.stance === "orthodox" ? "hollow" : ""}" style="background:${c.stance === "orthodox" ? "transparent" : gradeVar(c.grade)};color:${gradeVar(c.grade)}"></span>
      <a href="#/claim/${encodeURIComponent(c.claim_id)}">${esc(c.text)}</a> <span class="small" style="color:${gradeText(c.grade)}">${esc(GRADE_NAMES[c.grade || "ungraded"])}</span>${c.stance === "orthodox" ? ` <span class="stance-tag">Mainstream account</span>` : ""}</li>`).join("");
    const sources = a.sources.map((x) => {
      const link = x.doi ? `https://doi.org/${encodeURI(x.doi)}` : safeUrl(x.url);
      const t = link ? `<a href="${esc(link)}" target="_blank" rel="noopener noreferrer">${esc(x.title)}</a>` : esc(x.title);
      const who = x.authors?.length ? `${esc(x.authors.join(", "))}, ` : "";
      return `<li>${who}${t}${x.year ? ` (${x.year})` : ""}.${x.is_retracted ? ` <span class="badge retracted">Retracted</span>` : ""}${x.needs_verification ? ` <span class="verify">Detail to verify.</span>` : ""}</li>`;
    }).join("");
    const computed = (a.computed || []).map((c) => c.error ? `<p class="error">${esc(c.error)}</p>` : alignmentTable(c.result)).join("");
    const statusForm = isPreview() ? "" : `<div class="a-update"><h3>Record a change of status</h3><div class="form-grid">
        <label>New status<select id="as-${esc(id)}">${Object.entries(ANOMALY_STATUS).map(([k, [n]]) => `<option value="${k}" ${k === a.status ? "selected" : ""}>${esc(n)}</option>`).join("")}</select></label>
        <label class="wide">What changed<input id="an-${esc(id)}" placeholder="New evidence, a survey, a replication..."></label></div>
        <div class="decoder-actions"><button class="btn ghost small" data-astatus="${esc(id)}">Save</button><span id="ast-${esc(id)}" role="status" class="small"></span></div></div>`;
    box.innerHTML = `<p>${esc(a.why_it_matters)}</p>
      ${a.status_note ? `<p class="a-note"><strong>${esc(ANOMALY_STATUS[a.status]?.[0] || a.status)}.</strong> ${esc(a.status_note)}</p>` : ""}
      <div class="a-cols"><section><h3>Standard explanations</h3>${bulletList(a.standard_explanations, "None on file.")}</section>
        <section><h3>Alternative explanations</h3>${bulletList(a.alternative_explanations, "None on file.")}</section></div>
      ${a.would_settle ? `<h3>What would settle it</h3><p>${esc(a.would_settle)}</p>` : ""}
      ${computed}
      ${claims ? `<h3>Claims it bears on</h3><ul class="a-claims">${claims}</ul>` : ""}
      ${sources ? `<h3>Sources</h3><ul class="a-sources">${sources}</ul>` : ""}
      ${a.history?.length ? `<h3>History</h3><ul class="small a-history">${a.history.map((h) => `<li>${esc(String(h.at).slice(0, 10))}: ${esc(ANOMALY_STATUS[h.status]?.[0] || h.status)}. ${esc(h.note || "")}</li>`).join("")}</ul>` : ""}
      ${statusForm}`;
    box.querySelector("[data-astatus]")?.addEventListener("click", () => saveAnomalyStatus(id));
  } catch (err) {
    box.innerHTML = `<p class="error">${esc(err.message)}</p>`;
  }
}

function alignmentTable(r) {
  const years = r.rows[0]?.at_years.map((y) => y.year_label) || [];
  const fmt = (v, off) => v == null ? "Below the horizon" : `${v.toFixed(1)}° <span class="muted">(${off >= 0 ? "+" : ""}${off.toFixed(1)}°)</span>`;
  const j = r.joint_baseline, full = r.joint_baseline_full, others = r.rows[0]?.at_years[0]?.stars_considered;
  return `<section class="a-check"><h3>Computed by the sky engine</h3>
    <p class="small muted" style="margin:0 0 8px">Altitude at which each star crossed the meridian at ${esc(r.site.name || "the site")}, compared with the claimed angle. Tolerance ${r.tolerance}°.</p>
    <div class="table-scroll" tabindex="0" role="group" aria-label="Table; scrolls sideways if it doesn't fit"><table class="matches"><thead><tr><th>Direction</th><th>Star</th><th>Fits in</th>${years.map((y) => `<th>${esc(y)}</th>`).join("")}<th>Other stars that fit at ${esc(years[0] || "")}${others ? `, of ${fmtCount(others)}` : ""}</th></tr></thead>
    <tbody>${r.rows.map((row) => `<tr><td>${esc(row.label)} (${row.value}°)</td><td>${esc(row.star)}</td>
      <td>${row.fits_in.length ? row.fits_in.map((c) => esc(c.year_label)).join(", ") : "Never in this period"}</td>
      ${row.at_years.map((y) => `<td>${fmt(y.value, y.off_by)}${y.star_uncertainty_deg != null ? `<br><span class="small muted">${esc(deepErrText(y.star_uncertainty_deg, y.earth_model))}</span>` : ""}</td>`).join("")}
      <td>${esc(row.at_years[0]?.other_stars_within_tolerance.join(", ") || "None")}</td></tr>`).join("")}</tbody></table></div>
    <p class="small" style="margin:10px 0 0">Some bright star${j.stars_checked ? ` out of ${fmtCount(j.stars_checked)}` : ""} sits in every one of these directions at once in <strong>${(j.share_of_centuries * 100).toFixed(1)}%</strong> of the ${j.centuries_sampled} centuries checked${j.matching_centuries.length ? `: ${esc(j.matching_centuries.join(", "))}` : ""}.${full ? ` With every star to magnitude ${full.brighter_than} (${fmtCount(full.stars_checked)} stars), it is <strong>${(full.share_of_centuries * 100).toFixed(1)}%</strong>.` : ""} ${esc(r.notes?.[1] || "")}</p>
    <div class="decoder-actions"><button class="btn ghost small" data-sky-open data-lat="${r.site.lat}" data-star="${esc(r.rows[0]?.star || "")}"
      data-q="${esc(r.rows[0]?.quantity || "meridian_altitude")}" data-side="${esc(r.rows[0]?.side || "auto")}" data-value="${r.rows[0]?.value ?? ""}">Open in the sky engine</button></div></section>`;
}


/* The app's own figures beside what an archaeology skill reported, one renderer per kind of check. */
const fmtN = (x, d = 3) => (x == null || !Number.isFinite(Number(x)) ? "?" : Number(x).toLocaleString("en-US", { maximumSignificantDigits: d }));
const fmtR = (r, unit = "", d = 3) => (Array.isArray(r) ? (r[0] === r[1] ? fmtN(r[0], d) : `${fmtN(r[0], d)} to ${fmtN(r[1], d)}`) : fmtN(r, d)) + unit;
function claimedList(claimed, unit = {}) {
  const rows = Object.entries(claimed || {}).filter(([, c]) => c && typeof c === "object" && "claimed" in c);
  if (!rows.length) return "";
  return `<ul class="small a-claimed">${rows.map(([k, c]) => `<li>${c.flagged ? `<span class="error">Off by ${Math.round((c.off_by_fraction || 0) * 100)}%:</span> ` : c.note ? `Fits ${esc(c.note)}: ` : "Within range: "}the skill's ${esc(k.replace(/^claimed_/, "").replace(/_/g, " "))} was ${fmtN(c.claimed, 4)}${esc(unit[k] || "")}; the app gets ${fmtR(c.computed, esc(unit[k] || ""), 4)}.</li>`).join("")}</ul>`;
}
const assumedNote = (list) => (list?.length ? `<p class="small muted">Assumed: ${list.map(esc).join("; ")}.</p>` : "");
// Beams and columns against their stone's strength, dry and soaked.
const HOLDS = { holds: "holds", fails: "over the limit", unclear: "too close to call", "no figure": "no strength on file" };
function membersHtml(r) {
  if (!r.members?.length) return "";
  return `${r.members.map((m) => { const k = m.computed, i = m.inputs;
    const beam = i.type === "beam", what = (s) => ({ pull: "Pulling strength (splitting test)", "bend and pull": "Bending and pulling strength" }[k[s].test] || (beam ? "Bending strength" : "Crushing strength"));
    const state = (s) => `<div><dt>${what(s)}, ${s === "dry" ? "dry" : "soaked"}</dt><dd>${k[s].strength_mpa ? `${fmtR(k[s].strength_mpa, " MPa")}: <strong>${HOLDS[k[s].verdict]}</strong> <span class="muted small">${esc(k[s].label)}${k[s].checked ? "" : ", not re-checked yet"}</span>` : HOLDS["no figure"]}</dd></div>`;
    return `<div class="a-block"><h4>${esc(m.label)}</h4><dl class="a-dl"><div><dt>${i.type === "beam" ? "Greatest bending stress" : "Pressure at the foot"}</dt><dd>${fmtR(k.stress_mpa, " MPa")}</dd></div>
      ${state("dry")}${state("wet")}</dl>${m.flags.map((f) => `<p class="small flag">${esc(f)}</p>`).join("")}${assumedNote(m.assumed)}</div>`; }).join("")}
    <p class="small muted">${(r.member_assumptions || []).map(esc).join(" ")}</p>`;
}
function checkHtml(c) {
  const r = c?.result;
  if (!r) return "";
  if (c.kind === "alignment") return alignmentTable(r);
  if (c.kind === "dossier") {
    return `<section class="a-check"><h3>The seven phases in this dossier</h3>
      <ol class="phase-list">${(r.phases || []).map((p) => `<li class="${p.present ? "on" : "off"}"><span>${p.present ? "Covered" : "Missing"}</span> ${esc(p.title)}${p.skill ? ` <span class="muted small">${esc(p.skill)}</span>` : ""}</li>`).join("")}</ol>
      ${r.key_anomalies ? `<p class="small">${r.key_anomalies} key anomal${r.key_anomalies === 1 ? "y" : "ies"} listed for further testing.</p>` : ""}</section>`;
  }
  if (c.kind === "scorecard") {
    const side = (k, label) => { const m = r[k] || {}; const sc = m.feasibility_score;
      return `<div class="frame sc-side"><h4>${label}</h4>${m.present ? `<p>${esc(m.hypothesis || "No hypothesis stated")}</p>
        <p class="sc-score">${sc == null ? "No feasibility score" : `Feasibility ${sc.toFixed(2)}`}</p>${sc == null ? "" : `<span class="sc-bar"><span style="width:${Math.round(sc * 100)}%"></span></span>`}
        ${m.fields_missing?.length ? `<p class="small muted">Not given: ${esc(m.fields_missing.join(", ").replace(/_/g, " "))}.</p>` : ""}` : `<p class="empty">Not in the dossier.</p>`}</div>`; };
    return `<section class="a-check"><h3>Dual-paradigm scorecard, as the skill scored it</h3><div class="sc-grid">${side("orthodox", "Orthodox academic model")}${side("alternative", "Alternative or deep-antiquity model")}</div>
      <p class="small muted">Scores are the skill's own; the app checks they are between 0 and 1 and lists what each model left out.</p></section>`;
  }
  if (c.kind === "engineering") {
    return `<section class="a-check"><h3>Recomputed: ${r.blocks?.length || !r.members?.length ? "moving the blocks" : "beams and columns"}</h3>${(r.blocks || []).map((b) => { const k = b.computed || {}, i = b.inputs || {};
      return `<div class="a-block"><h4>${esc(b.label || i.label || "Block")}</h4><dl class="a-dl">
        <div><dt>Mass</dt><dd>${fmtR(k.mass_range_t || k.mass_t, " t")}</dd></div><div><dt>Friction <span style="text-transform:none">μ</span></dt><dd>${fmtR(i.mu)}${i.mu_source ? ` <span class="muted small">${esc(i.mu_source)}</span>` : ""}</dd></div>
        <div><dt>Incline</dt><dd>${fmtN(i.incline_deg)}°</dd></div><div><dt>Pulling force</dt><dd>${fmtR(k.force_n ? k.force_n.map((x) => x / 1000) : null, " kN")}</dd></div>
        <div><dt>Crew at ${fmtR(i.pull_per_person_n, " N")} each</dt><dd>${fmtR(k.crew, "", 4)}</dd></div>${k.crew_short_pull ? `<div><dt>Crew for a short pull</dt><dd>${fmtR(k.crew_short_pull, "", 4)} <span class="muted small">at about 300 N each, with rests</span></dd></div>` : ""}
        ${k.contact_pressure_kpa != null ? `<div><dt>Ground pressure</dt><dd>${fmtR(k.contact_pressure_kpa, " kPa")}${k.exceeds_wet_soil_threshold ? ` <span class="error">above the ${fmtN(k.wet_soil_threshold_kpa)} kPa mark for wet soil</span>` : ""}</dd></div>` : ""}
        ${k.copper ? `<div><dt>Copper worn away</dt><dd>${fmtR(k.copper.copper_loss_kg, " kg")}</dd></div><div><dt>Charcoal to recast it</dt><dd>${fmtR(k.copper.charcoal_kg, " kg")}</dd></div>` : ""}</dl>
        ${claimedList(b.claimed, { claimed_crew: " haulers", haulers: " haulers", force_n: " N", claimed_force_kn: " kN" })}${(b.flags || []).map((f) => `<p class="small flag">${esc(f)}</p>`).join("")}${assumedNote(b.assumed)}</div>`; }).join("")}${membersHtml(r)}</section>`;
  }
  if (c.kind === "weathering") {
    const d = r.dissolution, f = r.diffusion;
    return `<section class="a-check"><h3>Recomputed: weathering and erosion</h3>
      ${d ? `<h4>Dissolution mass balance</h4><dl class="a-dl"><div><dt>Rock removed</dt><dd>${fmtN(d.void_volume_m3)} m³</dd></div><div><dt>Dissolved mass</dt><dd>${fmtN(d.dissolved_mass_kg / 1000)} t</dd></div>
        <div><dt>Runoff needed</dt><dd>${fmtR(d.q_total_m3, " m³")}</dd></div>${d.inputs?.catchment_area_m2 ? `<div><dt>Catchment</dt><dd>${fmtN(d.inputs.catchment_area_m2)} m²</dd></div>` : ""}</dl>${claimedList(d.claimed)}${assumedNote(d.assumed)}` : ""}
      ${f ? `<h4>Weathering depth over time</h4><p class="small">Depth ratio squared ${fmtN(f.depth_ratio_squared)}, so the second surface has weathered ${fmtN(f.t2_over_t1)} times as long${f.t2_years != null ? `: about ${fmtN(f.t2_years)} years against ${fmtN(f.inputs?.t1_years)}` : ""}.</p>${claimedList(f.claimed)}${assumedNote(f.assumed)}` : ""}
      ${r.vp_profiles?.length ? `<h4>Seismic P-wave profiles</h4><ul class="small">${r.vp_profiles.map((v) => `<li>${esc(v.label || "Profile")}: ${fmtN(v.vp_m_s)} m/s${v.ratio_to_fastest != null ? `, ${fmtN(v.ratio_to_fastest, 2)} of the fastest` : ""}</li>`).join("")}</ul>` : ""}</section>`;
  }
  if (c.kind === "archaeometry") {
    const m = r.metrology, h = r.hypotheses, w = r.tool_wear;
    return `<section class="a-check"><h3>Checked: measurements, materials and hypotheses</h3>
      ${m ? `<h4>Metrology</h4><p class="small">${m.runout_mm != null ? `Runout ${fmtN(m.runout_mm)} mm against the ${fmtN(m.freehand_threshold_mm)} mm freehand threshold: ${m.beyond_freehand_threshold ? "<strong>beyond what freehand grinding is said to reach</strong>" : "within freehand reach"}. ` : ""}
        ${m.instrument ? `Measured with ${esc(m.instrument)}${m.calibrated ? ", calibrated" : m.calibrated === false ? ", no calibration stated" : ""}${m.consumer_instrument ? " (a consumer scanner, not certified metrology)" : ""}.` : "No instrument named."}</p>${(m.flags || []).map((f) => `<p class="small flag">${esc(f)}</p>`).join("")}` : ""}
      ${r.processes?.length ? `<h4>Materials and processes</h4><div class="table-scroll" tabindex="0" role="group" aria-label="Table; scrolls sideways if it doesn't fit"><table class="matches"><thead><tr><th>Material or process</th><th>Documented range</th><th>Stated</th><th>Needs</th></tr></thead><tbody>
        ${r.processes.map((p) => `<tr><td>${esc(p.name)}</td><td>${p.table_c ? fmtR(p.table_c, " °C", 4) : "—"}</td><td>${p.stated_c != null ? `${fmtN(p.stated_c, 4)} °C` : "—"}</td><td>${esc({ modern: "Modern processing", "blast furnace": "A blast furnace", documented: "Documented ancient furnace" }[p.capability] || "Not in the table")}${p.note ? `<br><span class="small muted">${esc(p.note)}</span>` : ""}</td></tr>`).join("")}</tbody></table></div>` : ""}
      ${w ? `<h4>Tool wear</h4><p class="small">Removing ${fmtN(w.removed_cm3)} cm³ of stone wears away ${fmtR(w.copper_loss_kg, " kg")} of copper, and recasting it takes ${fmtR(w.charcoal_kg, " kg")} of charcoal.</p>${assumedNote(w.assumed)}${claimedList(w.claimed)}` : ""}
      ${h ? `<h4>Hypotheses</h4><ul class="hyp-list">${["A", "B", "C"].map((k) => `<li><strong>${k}</strong> ${esc(h[k]?.label || "")}: ${h[k]?.present ? (h[k].score != null ? `<span class="sc-bar"><span style="width:${Math.round(h[k].score * 100)}%"></span></span> ${h[k].score.toFixed(2)}` : "no score") : '<span class="muted">not given</span>'}</li>`).join("")}</ul>` : ""}</section>`;
  }
  if (c.kind === "symbols") {
    const occ = r.occurrences || [];
    return `<section class="a-check"><h3>Traced: ${esc(r.symbol_id || "symbol")}</h3>
      <p class="small">${r.earliest ? `Earliest dated: <strong>${esc(r.earliest.year_label)}</strong> at ${esc(r.earliest.site || "?")}. ` : ""}${r.latest && r.latest !== r.earliest ? `Latest: ${esc(r.latest.year_label)} at ${esc(r.latest.site || "?")}. ` : ""}${r.span_years ? `A span of ${fmtN(r.span_years, 4)} years across ` : "In "}${r.countries} countr${r.countries === 1 ? "y" : "ies"}. ${r.undated ? `${r.undated} occurrence${r.undated === 1 ? " has" : "s have"} no date the app could read.` : ""}</p>
      ${occ.length ? `<div class="table-scroll" tabindex="0" role="group" aria-label="Table; scrolls sideways if it doesn't fit"><table class="matches"><thead><tr><th>Where</th><th>Date</th><th>Substrate and context</th></tr></thead><tbody>${occ.slice(0, 40).map((o) => `<tr><td>${o.site_link ? `<a href="#/sites/${encodeURIComponent(o.site_link.site_id)}">${esc(o.site || o.site_link.name)}</a>` : esc(o.site || "?")}${o.country ? `<br><span class="small muted">${esc(o.country)}</span>` : ""}</td><td>${esc(o.year_label || o.date || "Undated")}</td><td class="small">${esc([o.substrate, o.context].filter(Boolean).join("; "))}</td></tr>`).join("")}</tbody></table></div>` : ""}
      ${r.sites_unmatched?.length ? `<p class="small muted">Not in the atlas yet: ${esc(r.sites_unmatched.join(", "))}.</p>` : ""}
      ${r.dual_paradigm ? `<p class="small">${r.dual_paradigm.orthodox ? "Has an orthodox reading" : '<span class="error">No orthodox reading</span>'}; ${r.dual_paradigm.alternative ? "has an alternative reading" : '<span class="error">no alternative reading</span>'}.</p>` : ""}</section>`;
  }
  return "";
}

function logForm() {
  const opts = Object.entries(ANOMALY_STATUS).map(([k, [n]]) => `<option value="${k}">${esc(n)}</option>`).join("");
  return `<details class="gather frame" id="log" style="margin-top:30px"><summary>Log an anomaly</summary>
    <p class="small muted" style="margin:8px 0 0">Record the observation first, in plain terms, then the explanations on each side. Link claims by their ids (shown in each claim's address).</p>
    <div class="form-grid">
      <label class="wide">Title<input id="lg-title" placeholder="Short name for the anomaly"></label>
      <label>Field<input id="lg-field" placeholder="Archaeology, geology, physics..."></label>
      <label>Status<select id="lg-status">${opts}</select></label>
      <label class="wide">What was observed<textarea id="lg-obs" rows="3"></textarea></label>
      <label class="wide">Why it challenges the standard account<textarea id="lg-why" rows="2"></textarea></label>
      <label class="wide">Standard explanations, one per line<textarea id="lg-std" rows="3"></textarea></label>
      <label class="wide">Alternative explanations, one per line<textarea id="lg-alt" rows="3"></textarea></label>
      <label class="wide">What would settle it<input id="lg-settle"></label>
      <label class="wide">Linked claim ids<input id="lg-claims" placeholder="CLM-SPHINX-001, CLM-ORTH-SPHINX" spellcheck="false"></label>
    </div>
    <div class="decoder-actions"><button class="btn solid" id="log-add">Log it</button><span id="log-status" role="status"></span></div></details>`;
}

async function logAnomaly() {
  const v = (id) => $(id).value.trim();
  const st = $("log-status");
  if (v("lg-title").length < 3) { fieldError("lg-title", "log-status", "Give the anomaly a title."); return; }
  if (v("lg-obs").length < 10) { fieldError("lg-obs", "log-status", "Describe what was observed."); return; }
  try {
    const a = await api("/api/anomalies", { method: "POST", body: JSON.stringify({
      title: v("lg-title"), field: v("lg-field") || null, status: v("lg-status"), observation: v("lg-obs"), why_it_matters: v("lg-why"),
      standard_explanations: lines(v("lg-std")), alternative_explanations: lines(v("lg-alt")), would_settle: v("lg-settle"),
      claim_ids: v("lg-claims") ? v("lg-claims").split(",").map((x) => x.trim()).filter(Boolean) : [] }) });
    await viewAnomalies(a.anomaly_id);
  } catch (err) {
    st.innerHTML = `<span class="error">${esc(err.message)}</span>`;
  }
}

async function saveAnomalyStatus(id) {
  const out = $(`ast-${id}`);
  try {
    await api(`/api/anomalies/${encodeURIComponent(id)}`, { method: "PATCH",
      body: JSON.stringify({ status: $(`as-${id}`).value, note: $(`an-${id}`).value.trim() || null }) });
    await viewAnomalies(id);
  } catch (err) {
    out.innerHTML = `<span class="error">${esc(err.message)}</span>`;
  }
}

/* ---------- Sky engine ---------- */
function parseYear(text) {
  const t = String(text || "").trim().replace(/,/g, "");
  let m = t.match(/^(\d+)\s*(BC|BCE)$/i);
  if (m) return 1 - Number(m[1]);
  m = t.match(/^(?:AD|CE)?\s*(\d+)\s*(?:AD|CE)?$/i);
  if (m) return Number(m[1]);
  m = t.match(/^-(\d+)$/);
  if (m) return 1 - Number(m[1]);  // "-2560" read as 2560 BC
  return null;
}
// Thousands separators in deep time (from 20,000 BC), as the engine writes them; `group` starts them at 10,000 so
// labels side by side on a deep-time wheel match ("14,000 BC", "21,000 BC").
const yearLabel = (y, group = false) => {
  const n = y <= 0 ? 1 - Math.round(y) : Math.round(y);
  const num = n >= (group ? 10000 : 20000) ? n.toLocaleString("en-US") : String(n);
  return y <= 0 ? `${num} BC` : `AD ${num}`;
};
// Deep-time error bars in prose: the star's own ± and the spread between Earth models, to a sensible precision.
const azText = (x) => String(Math.round(x * 100) / 100);
const deepErrText = (starUnc, em, sep = "; ") => `star ±${degText(starUnc)}°${sep}Earth models ${earthErrText(em)}`;
const FLAG_NAMES = { no_radial_velocity: "No radial velocity", distance_uncertain: "Distance uncertain", short_lived_phase: "Short-lived phase" };
const CATALOGUE_NAMES = { "": "Automatic", classic: "The 35 bright stars alignment claims name", full: "Every star brighter than magnitude 5 at that date" };
const QUANTITY_NAMES = { meridian_altitude: "Altitude on the meridian", rising_azimuth: "Rising azimuth", declination: "Declination" };

function projectWheel(ra, dec, R, maxDeg) {
  const [a0, d0] = [rad(270), rad(66.5607)];
  const a = rad(ra), d = rad(dec);
  const cosc = Math.sin(d0) * Math.sin(d) + Math.cos(d0) * Math.cos(d) * Math.cos(a - a0);
  const c = Math.acos(Math.max(-1, Math.min(1, cosc)));
  if (c * 180 / Math.PI > maxDeg) return null;
  const k = c < 1e-9 ? 1 : c / Math.sin(c);
  const x = k * Math.cos(d) * Math.sin(a - a0);
  const y = k * (Math.cos(d0) * Math.sin(d) - Math.sin(d0) * Math.cos(d) * Math.cos(a - a0));
  const s = R / rad(maxDeg);
  return [-x * s, -y * s];
}

function poleAt(path, year) {
  for (let i = 0; i < path.length - 1; i++) {
    const [y0, r0, d0] = path[i], [y1, r1, d1] = path[i + 1];
    if (year >= y0 && year <= y1) {
      const t = (year - y0) / (y1 - y0);
      let dr = r1 - r0;
      if (dr > 180) dr -= 360; else if (dr < -180) dr += 360;
      return [r0 + dr * t, d0 + (d1 - d0) * t];
    }
  }
  const last = path[year < path[0][0] ? 0 : path.length - 1];
  return [last[1], last[2]];
}

function wheelSvg(pre, year) {
  const C = 300, R = 270, MAX = 48;
  const P = (ra, dec) => { const p = projectWheel(ra, dec, R, MAX); return p ? [C + p[0], C + p[1]] : null; };
  const rings = [10, 20, 30, 40].map((d) => `<circle cx="${C}" cy="${C}" r="${f(R * d / MAX)}" class="w-ring"/>`).join("");
  const spokes = Array.from({ length: 12 }, (_, i) => { const [x, y] = pt(C, C, R, i * 30); return `<line x1="${C}" y1="${C}" x2="${f(x)}" y2="${f(y)}" class="w-ring"/>`; }).join("");
  const pts = pre.pole_path.map(([, r, d]) => P(r, d)).filter(Boolean);
  const path = `<polyline points="${pts.map((p) => p.map(f).join(",")).join(" ")}" class="w-path" pathLength="1"/>`;
  const y0 = pre.pole_path[0][0], y1 = pre.pole_path[pre.pole_path.length - 1][0];
  const tickYears = y1 - y0 <= 16100 && y1 >= 2000 ? [-11999, -9999, -7999, -5999, -3999, -1999, 2000]
    : Array.from({ length: 6 }, (_, i) => Math.round((y0 + ((y1 - y0) * (i + 0.5)) / 6) / 1000) * 1000 + 1);
  const deepWin = y0 < -19999;
  const ticks = tickYears.map((y) => {
    const p = P(...poleAt(pre.pole_path, y)); if (!p) return "";
    const v = [p[0] - C, p[1] - C], L = Math.hypot(...v) || 1, o = [p[0] + (v[0] / L) * 16, p[1] + (v[1] / L) * 16];
    return `<circle cx="${f(p[0])}" cy="${f(p[1])}" r="2.2" class="w-tick"/><text x="${f(o[0])}" y="${f(o[1] + 4)}" text-anchor="middle" class="w-year">${esc(yearLabel(y, deepWin))}</text>`;
  }).join("");
  const named = new Set(["Thuban", "Kochab", "Polaris", "Vega", "Deneb", "Dubhe", "Alkaid", "Capella", "Mizar", "Arcturus"]);
  const deep = pre.stars_at != null && pre.stars_at < -19999;
  const stars = pre.stars.map((s) => {
    const p = P(s.ra, s.dec); if (!p) return "";
    const r = Math.max(1.3, 4.6 - 0.9 * (s.vmag ?? 3));
    const ring = s.uncertainty_deg > 0.4 ? `<circle cx="${f(p[0])}" cy="${f(p[1])}" r="${f(Math.min(60, (R * s.uncertainty_deg) / MAX))}" class="w-unc"/>` : "";
    const label = (deep ? (s.vmag ?? 9) < 1.6 : named.has(s.name)) && Math.hypot(p[0] - C, p[1] - C - 8) > 46; // keep clear of the centre caption
    return `${ring}<circle cx="${f(p[0])}" cy="${f(p[1])}" r="${f(r)}" class="w-star"/>${label ? `<text x="${f(p[0] + r + 4)}" y="${f(p[1] + 4)}" class="w-name">${esc(s.name)}</text>` : ""}`;
  }).join("");
  const [pr, pd] = poleAt(pre.pole_path, year);
  const pp = P(pr, pd) || [C, C];
  return `<svg class="wheel" viewBox="0 0 600 600" role="img" aria-label="The north celestial pole's slow circle among the stars over 26,000 years, with the pole marked at ${esc(yearLabel(year))}">
    <defs><radialGradient id="pole-glow"><stop offset="0" stop-color="var(--gold-bright)" stop-opacity="0.9"/><stop offset="1" stop-color="var(--gold-bright)" stop-opacity="0"/></radialGradient></defs>
    <circle cx="${C}" cy="${C}" r="${R}" class="w-rim"/><g class="w-spin">${spokes}${rings}</g>${path}${ticks}${stars}
    <circle cx="${C}" cy="${C}" r="3" class="w-tick"/><text x="${C}" y="${C + 16}" text-anchor="middle" class="w-year">Pole of the ecliptic</text>
    <g class="w-pole" style="transform:translate(${f(pp[0])}px,${f(pp[1])}px)"><circle r="18" fill="url(#pole-glow)"/><circle r="5" class="w-pole-dot"/></g></svg>`;
}

function agesStrip(pre, year) {
  const lo = pre.ages[0].from, hi = pre.ages[pre.ages.length - 1].to, span = hi - lo;
  const x = (y) => ((y - lo) / span) * 100;
  // Only label slices wide enough to hold the name; the rest keep their tooltip.
  const px = ($("sk-ages")?.clientWidth || Math.min(560, window.innerWidth - 32)) / 100;
  return `<div class="ages" role="img" aria-label="Constellation behind the March equinox Sun over time">
    ${pre.ages.map((a, i) => { const w = x(a.to) - x(a.from); return `<span class="age ${i % 2 ? "alt" : ""}" style="left:${f(x(a.from))}%;width:${f(w)}%" title="${esc(`${a.constellation}: ${a.from_label} to ${a.to_label}`)}">${w * px >= a.constellation.length * 7 + 6 ? esc(a.constellation) : ""}</span>`; }).join("")}
    <span class="age-mark" style="left:${f(Math.min(100, Math.max(0, x(year))))}%"></span></div>
    <div class="ages-scale small muted"><span>${esc(yearLabel(lo, lo < -19999))}</span><span>${esc(yearLabel(hi, lo < -19999))}</span></div>`;
}

async function viewSky() {
  state.skyInfo ||= await api("/api/sky");
  Object.assign(state.skyInfo.sites, state.skySites || {});
  const info = state.skyInfo;
  const fm = state.skyForm ||= { site: "giza", lat: info.sites.giza.lat, year: "2560 BC", horizon: 0, refraction: true, catalogue: "" };
  await ensurePrecession(parseYear(fm.year) ?? -2559);
  const wh = state.skyWhen ||= { star: "Alnitak", quantity: "meridian_altitude", side: "south", target: 45, from: "13000 BC", to: "AD 2000" };
  const siteOpts = Object.entries(info.sites).map(([k, v]) => `<option value="${k}" ${k === fm.site ? "selected" : ""}>${esc(v.name)}</option>`).join("") +
    `<option value="custom" ${fm.site === "custom" ? "selected" : ""}>Another place (enter latitude)</option>`;
  const starOpts = (sel) => info.stars.map((s) => `<option ${s.name === sel ? "selected" : ""}>${esc(s.name)}</option>`).join("");
  const qOpts = (sel, withDec) => Object.entries(QUANTITY_NAMES).filter(([k]) => withDec || k !== "declination").map(([k, n]) => `<option value="${k}" ${k === sel ? "selected" : ""}>${n}</option>`).join("");
  const sideOpts = (sel) => [["south", "Looking south"], ["north", "Looking north"], ["auto", "Either side"]].map(([k, n]) => `<option value="${k}" ${k === sel ? "selected" : ""}>${n}</option>`).join("");
  const y0 = parseYear(fm.year) ?? -2559;
  paint(`<div class="page">
    <h1 class="title" tabindex="-1" style="margin-top:26px">The sky engine</h1>
    <p class="lede">Where the stars and the Sun stood at any site ${isPreview() ? "on a set of dates" : "on any date"} between ${esc(yearLabel(info.min_year))} and ${esc(yearLabel(info.max_year))}. Use it to test alignment claims at the date the mainstream gives and at the date the alternative proposes. Before 20,000 BC every star carries an error bar, and every result says how far models of Earth's wobble disagree.</p>
    <section class="frame sky-form"><div class="form-grid sky-grid">
      <label class="wide-2">Find any site<input id="sk-find" list="sk-find-list" placeholder="Search the gazetteer: Newgrange, Carnac, Mnajdra ..." autocomplete="off"><datalist id="sk-find-list"></datalist></label>
      <label>Site<select id="sk-site">${siteOpts}</select></label>
      <label>Latitude<input id="sk-lat" inputmode="decimal" value="${esc(fm.lat)}"></label>
      <label>Year<input id="sk-year" value="${esc(fm.year)}" placeholder="2560 BC or AD 1200"></label>
      <label>Horizon altitude, degrees<input id="sk-hz" inputmode="decimal" value="${esc(fm.horizon)}"></label>
      <label class="wide-2" ${isPreview() ? "hidden" : ""}>Stars<select id="sk-cat">${Object.entries(CATALOGUE_NAMES).map(([k, n]) => `<option value="${k}" ${k === (fm.catalogue || "") ? "selected" : ""}>${esc(n)}${k === "" ? ", chosen by date" : ""}</option>`).join("")}</select>
        <span class="small muted" style="font-weight:400">Automatic uses the 35 bright stars until 20,000 BC and every star brighter than magnitude 5 before that. A search that starts before 20,000 BC uses the larger list throughout.</span></label>
      <label class="check small"><input type="checkbox" id="sk-ref" ${fm.refraction ? "checked" : ""}> Include atmospheric refraction</label>
      <div class="decoder-actions" style="margin:0"><button class="btn solid" id="sk-go">Compute the sky</button><span id="sk-status" role="status" class="small"></span></div>
    </div>
    <label class="small muted scrub">Slide through Earth's 26,000-year wobble (the Great Year)<input type="range" id="sk-scrub" min="${state.skyPre.ages[0].from}" max="${state.skyPre.ages[state.skyPre.ages.length - 1].to}" step="10" value="${y0}"></label></section>
    <div id="sk-deep"></div>
    <div class="sky-top">
      <section class="wheel-wrap"><div id="sk-wheel">${wheelSvg(state.skyPre, y0)}</div>
        <h2 class="section-title" style="font-size:1.2rem;margin-top:8px">The constellation behind the equinox Sun</h2><div id="sk-ages">${agesStrip(state.skyPre, y0)}</div>
        <p class="small muted">${esc(state.skyPre.note)}</p></section>
      <section id="sk-out"><p class="empty">Computing.</p></section>
    </div>
    <section class="block" style="max-width:none" id="sk-stars"></section>
    ${isPreview() ? needsApp("Finding the years a star stood at a claimed angle, and checking whether another star fits,") : `<div class="sky-tools">
      <section class="frame stat"><h2>When does it line up?</h2>
        <p class="small muted" style="margin:0 0 8px">Find the years when a star stood at a claimed angle. Precession moves every star, so an alignment dates itself.</p>
        <div class="form-grid">
          <label>Star<select id="wh-star">${starOpts(wh.star)}</select></label>
          <label>Measure<select id="wh-q">${qOpts(wh.quantity, true)}</select></label>
          <label>Side of the sky<select id="wh-side">${sideOpts(wh.side)}</select></label>
          <label>Claimed value, degrees<input id="wh-target" inputmode="decimal" value="${esc(wh.target)}"></label>
          <label>From<input id="wh-from" value="${esc(wh.from)}"></label><label>To<input id="wh-to" value="${esc(wh.to)}"></label>
        </div>
        <div class="decoder-actions"><button class="btn ghost small" id="wh-go">Find the years</button></div>
        <div id="wh-out" aria-live="polite"></div></section>
      <section class="frame stat"><h2>Could another star do it?</h2>
        <p class="small muted" style="margin:0 0 8px">Lists every catalogue star in the claimed direction at the year above, then shows how often some star fits that direction in any century. A frequent fit means a match proves little.</p>
        <div class="form-grid">
          <label>Measure<select id="mt-q">${qOpts("meridian_altitude", false)}</select></label>
          <label>Side of the sky<select id="mt-side">${sideOpts("south")}</select></label>
          <label>Claimed value, degrees<input id="mt-v" inputmode="decimal" value="45"></label>
          <label>Tolerance<select id="mt-tol"><option value="0.5">Within 0.5°</option><option value="1" selected>Within 1°</option><option value="2">Within 2°</option></select></label>
        </div>
        <div class="decoder-actions"><button class="btn ghost small" id="mt-go">Check</button></div>
        <div id="mt-out" aria-live="polite"></div></section>
    </div>`}
    <section class="block" style="margin-top:30px"><h2>How it works</h2><ul>
      <li>Star positions start from ${esc(info.source.split(";")[0])} for the 35 bright stars, and from ${esc(info.catalogues.full.source.split(":")[0])} for the ${info.catalogues.full.stars.toLocaleString("en-US")} stars brighter than magnitude 5 at some point in the last million years. Each star moves in a straight line through space; over a million years the Galaxy bends those paths less than the measurement errors do.</li>
      <li>Earth's wobble comes from the long-term model of Vondrák, Capitaine and Wallace (2011) for dates after 15,000 BC, and from Laskar's La2004 solution before 25,000 BC, blended in between. Nutation and aberration are ignored; they are far smaller than any alignment claim's precision.</li>
      <li>Deep-time error bars: each star is re-run hundreds of times with its parallax, proper motion and radial velocity drawn from their measured errors; the ± is the radius that holds 90% of those runs. Earth's side is reported separately as the spread between published models.</li>
      <li>Constellations use the official IAU boundaries. Azimuths are degrees east of true north. Altitudes include refraction unless you switch it off.</li>
      <li>Stars are seldom visible right at the horizon; a dim star appears only a few degrees up. Set the horizon altitude for hills or for this effect.</li>
      ${isPreview() ? "" : "<li>The engine is also a command-line tool: <code>python -m scripts.sky --help</code>.</li>"}</ul></section></div>`);
  const syncSite = () => { const k = $("sk-site").value; if (info.sites[k]) $("sk-lat").value = info.sites[k].lat; };
  $("sk-site").addEventListener("change", syncSite);
  let findT = 0, found = [];
  $("sk-find").addEventListener("input", () => {
    clearTimeout(findT);
    const q = $("sk-find").value.trim();
    const pick = found.find((x) => siteOptionLabel(x) === q);
    if (pick) { chooseSkySite(pick); return; }
    if (q.length < 2) return;
    findT = setTimeout(async () => {
      try {
        found = (await api(`/api/sites?q=${encodeURIComponent(q)}&limit=12`)).sites.filter((x) => x.lat != null);
        $("sk-find-list").innerHTML = found.map((x) => `<option value="${esc(siteOptionLabel(x))}"></option>`).join("");
      } catch (_) { /* the gazetteer is optional here */ }
    }, 250);
  });
  $("sk-go").addEventListener("click", runSky);
  $("sk-year").addEventListener("keydown", (e) => { if (e.key === "Enter") runSky(); });
  $("sk-scrub").addEventListener("input", (e) => {
    const y = Number(e.target.value);
    $("sk-year").value = yearLabel(y);
    $("sk-wheel").innerHTML = wheelSvg(state.skyPre, y);
    $("sk-ages").innerHTML = agesStrip(state.skyPre, y);
  });
  $("sk-scrub").addEventListener("change", runSky);
  $("wh-go")?.addEventListener("click", runWhen);
  $("mt-go")?.addEventListener("click", runMatches);
  runSky().then(() => { if (state.skyWhenAuto !== false && $("wh-go")) runWhen(); });
}

const siteOptionLabel = (x) => `${x.name}${x.country ? `, ${x.country}` : ""} (${x.kind_label})`;
function chooseSkySite(x) {
  const key = `site:${x.site_id}`;
  const entry = { name: x.name, lat: x.lat, lon: x.lon };
  state.skySites = { ...(state.skySites || {}), [key]: entry };
  state.skyInfo.sites[key] = entry;
  const sel = $("sk-site");
  if (![...sel.options].some((o) => o.value === key)) sel.insertAdjacentHTML("afterbegin", `<option value="${esc(key)}">${esc(x.name)}</option>`);
  sel.value = key;
  $("sk-lat").value = Math.round(x.lat * 10000) / 10000;
  $("sk-find").value = "";
  runSky();
}

function skyWindow(year) {
  if (year >= -12999) return [-12999, 3000];
  const lo = Math.max(state.skyInfo.min_year, Math.round(year - 13000));
  return [lo, Math.min(3000, lo + 26000)];
}
async function ensurePrecession(year) {
  const [lo, hi] = skyWindow(year);
  const deep = year < -19999;
  const at = deep ? Math.round(year) : null;
  const key = `${lo}|${hi}|${at}`, current = latest("precession");
  if (state.skyPreKey === key && state.skyPre) return false;
  const pre = await api(`/api/sky/precession?from_year=${lo}&to_year=${hi}${at != null ? `&at=${at}` : ""}`);
  if (!current()) return false;
  state.skyPre = pre;
  state.skyPreKey = key;
  return true;
}

function skyInputs() {
  const lat = Number($("sk-lat").value), year = parseYear($("sk-year").value), horizon = Number($("sk-hz").value || 0);
  if (!Number.isFinite(lat) || lat < -89 || lat > 89) throw new Error("Latitude must be a number between -89 and 89.");
  if (year == null) throw new Error("Write the year like 2560 BC or AD 1200.");
  return { lat, year, horizon, refraction: $("sk-ref").checked };
}

async function runSky() {
  const st = $("sk-status"), current = latest("sky");
  try {
    const q = skyInputs();
    state.skyForm = { site: $("sk-site").value, lat: q.lat, year: yearLabel(q.year), horizon: q.horizon, refraction: q.refraction, catalogue: $("sk-cat").value };
    const moved = await ensurePrecession(q.year);
    if (!current()) return;
    if (moved) {
      $("sk-scrub").min = state.skyPre.ages[0].from;
      $("sk-scrub").max = state.skyPre.ages[state.skyPre.ages.length - 1].to;
    }
    $("sk-scrub").value = q.year;
    $("sk-wheel").innerHTML = wheelSvg(state.skyPre, q.year);
    $("sk-ages").innerHTML = agesStrip(state.skyPre, q.year);
    st.textContent = q.year < -19999 ? "Computing the deep sky and its error bars." : "";
    const r = await api("/api/sky/compute", { method: "POST", body: JSON.stringify({ lat: q.lat, year: q.year, horizon_alt: q.horizon, refraction: q.refraction,
      catalogue: $("sk-cat").value || null, limit: 250 }) });
    if (!current()) return;
    st.textContent = `Computed for ${r.year_label}.`;
    $("sk-deep").innerHTML = deepPanel(r);
    state.skyLast = r;
    const ev = { march_equinox: "March equinox", june_solstice: "June solstice", september_equinox: "September equinox", december_solstice: "December solstice" };
    const az = (v) => v == null ? "Doesn't rise" : `${v.toFixed(1)}°`;
    $("sk-out").innerHTML = `${r.preview_note ? `<p class="flag" style="margin:0 0 10px">${esc(r.preview_note)}</p>` : ""}<h2 class="section-title">${esc(r.year_label)}, latitude ${r.lat}°</h2>
      <p>The March equinox Sun stood in <strong>${esc(r.equinox_constellation)}</strong>. The Earth's axis was tilted ${r.obliquity.toFixed(2)}°, against 23.44° today.</p>
      <div class="table-scroll" tabindex="0" role="group" aria-label="Table; scrolls sideways if it doesn't fit"><table class="matches"><thead><tr><th>The Sun at</th><th>Rises at</th><th>Sets at</th><th>Noon altitude</th><th>In front of</th></tr></thead><tbody>
      ${Object.entries(r.sun).map(([k, v]) => `<tr><td>${ev[k]}</td><td>${az(v.rising_azimuth)}</td><td>${az(v.setting_azimuth)}</td><td>${v.noon_altitude == null ? "Below the horizon" : `${v.noon_altitude.toFixed(1)}°`}</td><td>${esc(v.constellation)}</td></tr>`).join("")}</tbody></table></div>
      <p class="small muted">Rising azimuths are for the first gleam of the Sun's upper edge. The equinox Sun rises close to due east in every era, so an east-facing monument can't by itself date its builders.</p>`;
    const mag = (s) => s.vmag_then ?? s.vmag ?? 9;
    const stars = [...r.stars].sort((a, b) => mag(a) - mag(b));
    const shown = stars.slice(0, state.skyShowAll ? stars.length : 60);
    const then = r.stars.some((s) => s.vmag_then != null), unc = r.stars.some((s) => s.uncertainty_deg != null);
    $("sk-stars").innerHTML = `<h2>The stars in ${esc(r.year_label)}</h2>
      <p class="small muted" style="margin:0 0 8px">${esc(CATALOGUE_NAMES[r.catalogue])}${r.catalogue === "full" ? `, brightest first (${r.stars.length} shown)` : ""}.${unc ? " ± is the 90% error radius of the star's position at that date." : ""}</p>
      <div class="table-scroll" tabindex="0" role="group" aria-label="Table; scrolls sideways if it doesn't fit"><table class="matches sky-table"><thead><tr><th>Star</th><th>Magnitude${then ? " now" : ""}</th>${then ? "<th>Then</th>" : ""}${unc ? "<th>±</th>" : ""}<th>Declination</th><th>Rises at</th><th>Crosses the meridian</th><th>Below the pole</th><th>In</th>${unc ? "<th>Notes</th>" : ""}</tr></thead><tbody>
      ${shown.map((s) => `<tr><td>${esc(s.name)}</td><td>${s.vmag == null ? "" : s.vmag.toFixed(2)}</td>${then ? `<td>${s.vmag_then == null ? "" : s.vmag_then.toFixed(2)}</td>` : ""}
        ${unc ? `<td class="${s.uncertainty_deg > 2 ? "unc-hi" : ""}">${s.uncertainty_deg == null ? "" : `${s.uncertainty_deg.toFixed(s.uncertainty_deg < 10 ? 2 : 0)}°`}</td>` : ""}<td>${s.dec.toFixed(2)}°</td>
        <td>${s.rising_azimuth != null ? `${s.rising_azimuth.toFixed(1)}°` : s.never_sets ? "Never sets" : "Never rises"}</td>
        <td>${s.upper_culmination ? `${s.upper_culmination.alt.toFixed(1)}° ${s.upper_culmination.side}` : "Below the horizon"}</td>
        <td>${s.lower_culmination != null && s.lower_culmination > 0 ? `${s.lower_culmination.toFixed(1)}°` : ""}</td><td>${esc(s.constellation)}</td>
        ${unc ? `<td class="small">${(s.flags || []).map((k) => `<span class="star-flag" title="${esc(r.flag_text?.[k] || "")}">${esc(FLAG_NAMES[k] || k)}</span>`).join(" ")}</td>` : ""}</tr>`).join("")}</tbody></table></div>
      ${stars.length > shown.length ? `<button class="btn ghost small" id="sk-more" style="margin-top:10px">Show all ${stars.length} stars</button>` : ""}`;
    $("sk-more")?.addEventListener("click", () => { state.skyShowAll = true; runSky(); });
  } catch (err) {
    if (!current()) return;
    st.innerHTML = `<span class="error">${esc(err.message)}</span>`;
  }
}

function earthModelText(em) {
  if (!em) return "";
  return `<p class="small" style="margin:6px 0 0"><strong>Earth's wobble.</strong> ${esc(em.note)} <span class="muted">Source: ${esc(em.source)}.</span></p>`;
}
function deepPanel(r) {
  if (!r.deep_time) return "";
  const bad = r.stars.filter((s) => (s.uncertainty_deg ?? 0) > 2).length;
  return `<section class="frame deep-panel"><h2 class="section-title" style="font-size:1.25rem">Deep time: ${esc(r.year_label)}</h2>
    <p class="small" style="margin:0">The sky had different bright stars and different shapes. Positions follow each star's measured motion, and each carries an error bar${bad ? `; ${bad} of the ${r.stars.length} stars shown are uncertain by more than 2°` : ""}. Constellation names below only say which region of today's sky map a position falls in.</p>
    ${earthModelText(r.earth_model)}</section>`;
}

function seriesChart(r) {
  const W = 560, H = 210, L = 44, B = 26, T = 10;
  const pts = r.series.filter(([, v]) => v != null);
  if (!pts.length) return `<p class="empty">The star never reaches that part of the sky in this period.</p>`;
  const vs = pts.map(([, v]) => v).concat([r.target]);
  const [x0, x1] = [r.from_year, r.to_year], [v0, v1] = [Math.min(...vs), Math.max(...vs)];
  const pad = (v1 - v0) * 0.08 || 1;
  const X = (y) => L + ((y - x0) / (x1 - x0 || 1)) * (W - L - 8), Y = (v) => T + (1 - (v - (v0 - pad)) / (v1 - v0 + 2 * pad)) * (H - T - B);
  let d = "", pen = false;
  for (const [y, v] of r.series) { if (v == null) { pen = false; continue; } d += `${pen ? "L" : "M"}${f(X(y))} ${f(Y(v))} `; pen = true; }
  const yt = [v0 - pad, (v0 + v1) / 2, v1 + pad].map((v) => `<text x="${L - 6}" y="${f(Y(v) + 4)}" text-anchor="end">${v.toFixed(0)}°</text>`).join("");
  const xt = [x0, (x0 + x1) / 2, x1].map((y) => `<text x="${f(X(y))}" y="${H - 6}" text-anchor="middle">${esc(yearLabel(y))}</text>`).join("");
  const cross = r.crossings.map((c) => `<line x1="${f(X(c.year))}" x2="${f(X(c.year))}" y1="${T}" y2="${H - B}" class="c-cross"/><circle cx="${f(X(c.year))}" cy="${f(Y(r.target))}" r="4" class="c-dot"/>`).join("");
  return `<svg class="series" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(`${QUANTITY_NAMES[r.quantity]} of ${r.star} over time, against the claimed ${r.target} degrees`)}">
    <line x1="${L}" x2="${W - 8}" y1="${f(Y(r.target))}" y2="${f(Y(r.target))}" class="c-target"/>${cross}
    <path d="${d}" class="c-line" pathLength="1"/>${yt}${xt}</svg>`;
}

async function runWhen() {
  const out = $("wh-out"), current = latest("when");
  const from = parseYear($("wh-from").value), to = parseYear($("wh-to").value), target = Number($("wh-target").value);
  if (from == null || to == null) { out.innerHTML = `<p class="error">Write years like 13000 BC or AD 2000.</p>`; return; }
  if (!Number.isFinite(target)) { out.innerHTML = `<p class="error">Enter the claimed value in degrees.</p>`; return; }
  state.skyWhen = { star: $("wh-star").value, quantity: $("wh-q").value, side: $("wh-side").value, target, from: $("wh-from").value, to: $("wh-to").value };
  out.innerHTML = `<p class="small muted">Searching.</p>`;
  try {
    const r = await api("/api/sky/when", { method: "POST", body: JSON.stringify({ star: state.skyWhen.star, lat: Number($("sk-lat").value), quantity: state.skyWhen.quantity,
      target, side: state.skyWhen.side, from_year: from, to_year: to, horizon_alt: Number($("sk-hz").value || 0), catalogue: $("sk-cat").value || null }) });
    if (!current()) return;
    const yrs = r.crossings.map((c) => c.star_uncertainty_deg != null ? `${c.year_label} (${deepErrText(c.star_uncertainty_deg, c.earth_model, ", ")})` : c.year_label);
    out.innerHTML = `<p>${yrs.length ? `${esc(r.star)} stood at ${target}° in <strong>${esc(yrs.join(", "))}</strong>.` : `${esc(r.star)} never reached ${target}° in this period${r.closest ? `; it came closest in ${esc(r.closest.year_label)}, ${Math.abs(r.closest.off_by).toFixed(2)}° away` : ""}.`}</p>
      ${seriesChart(r)}<p class="small muted">The gold line is the star's ${esc(QUANTITY_NAMES[r.quantity].toLowerCase())} over time; the dashed line is the claimed value.${r.note ? ` ${esc(r.note)}` : ""}</p>`;
  } catch (err) {
    out.innerHTML = `<p class="error">${esc(err.message)}</p>`;
  }
}

async function runMatches() {
  const out = $("mt-out"), current = latest("matches");
  try {
    const q = skyInputs();
    const value = Number($("mt-v").value);
    if (!Number.isFinite(value)) throw new Error("Enter the claimed value in degrees.");
    out.innerHTML = `<p class="small muted">Checking every star across the centuries.</p>`;
    const r = await api("/api/sky/matches", { method: "POST", body: JSON.stringify({ lat: q.lat, year: q.year, quantity: $("mt-q").value, value,
      tolerance: Number($("mt-tol").value), side: $("mt-side").value, horizon_alt: q.horizon, catalogue: $("sk-cat").value || null }) });
    if (!current()) return;
    const b = r.baseline;
    out.innerHTML = `<p>${r.matches.length ? `In ${esc(yearLabel(q.year))}: ${r.matches.map((m) => `<strong>${esc(m.name)}</strong> (${m.off_by >= 0 ? "+" : ""}${m.off_by.toFixed(2)}°)`).join(", ")}.` : `No catalogue star fits in ${esc(yearLabel(q.year))}.`}</p>
      <p>Across ${b.years_sampled} dates from ${esc(yearLabel(b.from_year))} to ${esc(yearLabel(b.to_year))}, at least one of ${b.stars_checked} ${b.brighter_than != null ? `stars brighter than magnitude ${b.brighter_than} at the time` : "bright stars"} fits within ${b.tolerance}° <strong>${Math.round(b.share_with_a_match * 100)}%</strong> of the time.</p>
      <p class="small muted">${b.share_with_a_match > 0.3 ? "A single match like this is common, so on its own it says little about intent." : "Matches in this direction are uncommon, so a fit carries more weight, provided the direction and the star were chosen before looking."}</p>`;
  } catch (err) {
    out.innerHTML = `<p class="error">${esc(err.message)}</p>`;
  }
}

/* ---------- Constellation (3D) ---------- */
async function viewConstellation(focus) {
  const graph = await api("/api/graph.json");
  state.graph = graph;
  const counts = graph.nodes.reduce((a, n) => ((a[n.kind] = (a[n.kind] || 0) + 1), a), {});
  const threat = graph.nodes.filter((n) => (n.threat_level ?? 0) > 7).length;
  const assessed = graph.nodes.filter((n) => n.threat_level != null).length;
  const show = state.constShow ||= { claim: true, anomaly: true, symbol: true };
  paint(`<div class="page">
    <h1 class="title" tabindex="-1" style="margin-top:26px">The constellation</h1>
    <p class="lede">The whole archive in three dimensions: ${counts.claim || 0} claims, ${counts.anomaly || 0} anomalies${counts.symbol ? ` and ${counts.symbol} symbols decoded by the esoteric-truth-decoder skill` : ""}. Drag to turn it, scroll or pinch to zoom, and select a star to open it.</p>
    <div class="const-bar">
      <div class="chips" role="group" aria-label="Show">${[["claim", "Claims"], ["anomaly", "Anomalies"], ["symbol", "Decoded symbols"]].map(([k, n]) =>
        `<button class="chip" data-cshow="${k}" aria-pressed="${show[k] !== false}">${n} <span>${counts[k] || 0}</span></button>`).join("")}</div>
      <div class="chips"><button class="chip" data-turn="-0.4" aria-label="Turn left">←</button><button class="chip" data-turn="0.4" aria-label="Turn right">→</button><button class="chip" data-czoom="0.8" aria-label="Zoom in">+</button><button class="chip" data-czoom="1.25" aria-label="Zoom out">−</button><button class="chip" id="c-motion" aria-pressed="${!reduced()}">Motion</button>
        <button class="chip" id="c-sound" aria-pressed="false" title="A quiet 432 Hz drone that drives the glow${threat ? ", with a low binaural beat while any node has a threat level above 7" : ""}">Sound</button></div>
    </div>
    <div class="const-stage frame" id="c-stage"><p class="empty" id="c-msg" style="padding:20px">Drawing the constellation.</p></div>
    <ul class="legend const-legend">
      <li><span class="swatch" style="background:var(--g-established)"></span>Claim, coloured by verdict</li>
      <li><span class="swatch hollow" style="color:var(--g-plausible_contested)"></span>Mainstream account</li>
      <li><span class="lg-diamond"></span>Anomaly</li>
      <li><span class="lg-star">&#10022;</span>Decoded symbol</li>
      <li><span class="dash-key" style="border-top-style:solid;border-color:var(--gold)"></span>Depends on (particles flow toward the premise)</li>
      <li><span class="dash-key"></span>Rival accounts</li>
      ${threat ? `<li><span class="swatch" style="background:#FF3B30;box-shadow:0 0 8px #FF3B30"></span>Threat level above 7</li>` : ""}
    </ul>
    <details class="const-list"><summary>List everything in this chart (${graph.nodes.filter((n) => n.url).length})</summary>${[["claim", "Claims"], ["anomaly", "Anomalies"], ["symbol", "Decoded symbols"]].map(([k, name]) => { const rows = graph.nodes.filter((n) => n.kind === k && n.url); return rows.length ? `<h2 class="sj-h3">${name}</h2><ul>${rows.map((n) => `<li><a href="${esc(n.url)}">${esc(n.label)}</a> <span class="small muted">${esc(k === "claim" ? GRADE_NAMES[n.grade || "ungraded"] : k === "anomaly" ? ANOMALY_STATUS[n.status]?.[0] || "" : n.group || "")}</span></li>`).join("")}</ul>` : ""; }).join("")}</details>
    <p class="small muted" style="max-width:76ch">Size is weight: for a claim, the evidence on file; for a decoded symbol, the weight the skill gave it. Threat levels come only from esoteric-truth-decoder analyses; ${assessed ? `${assessed} node${assessed === 1 ? " has" : "s have"} one${threat ? `, and ${threat} ${threat === 1 ? "is" : "are"} above 7` : ""}` : "none has been filed yet, so no node carries one"}.${isPreview() ? "" : " The same graph is available to other apps at <code>/api/graph.json</code>."}</p></div>`);
  const mount = async () => {
    const stage = $("c-stage");
    try {
      const live = await TDConstellation.mount(stage, structuredClone(state.graph), {
        show: state.constShow, focus, reduced: reduced(),
        onHover: (n, x, y) => {
          const tip = $("tip");
          if (!n) { tip.hidden = true; return; }
          const kind = n.kind === "claim" ? `${n.stance === "orthodox" ? "Mainstream account. " : ""}${GRADE_NAMES[n.grade || "ungraded"]}` : n.kind === "anomaly" ? `Anomaly. ${ANOMALY_STATUS[n.status]?.[0] || ""}` : `Decoded symbol${n.group ? `, ${n.group}` : ""}`;
          tip.innerHTML = `<strong>${esc(n.label)}</strong>${esc(kind)}${n.threat_level != null ? `. Threat level ${n.threat_level}` : ""}${n.description ? `<br><span class="muted">${esc(n.description)}</span>` : ""}`;
          tip.hidden = false;
          const r = tip.getBoundingClientRect();
          tip.style.left = `${Math.min(innerWidth - r.width - 12, x + 14)}px`; tip.style.top = `${Math.min(innerHeight - r.height - 12, y + 14)}px`;
        },
        onSelect: (n) => { $("tip").hidden = true; if (n.url) location.hash = n.url; },
      });
      if (!live) return;
      $("c-msg")?.remove();
      document.querySelectorAll("[data-turn]").forEach((b) => { b.onclick = () => live.turn(Number(b.dataset.turn)); });
      document.querySelectorAll("[data-czoom]").forEach((b) => { b.onclick = () => live.zoom(Number(b.dataset.czoom)); });
      $("c-motion").onclick = (e) => { const on = e.currentTarget.getAttribute("aria-pressed") !== "true"; e.currentTarget.setAttribute("aria-pressed", String(on)); live.setPaused(!on); };
      $("c-motion").setAttribute("aria-pressed", String(!reduced()));
      $("c-sound").onclick = (e) => { const on = live.setSound(e.currentTarget.getAttribute("aria-pressed") !== "true"); e.currentTarget.setAttribute("aria-pressed", String(on)); };
    } catch (err) {
      stage.innerHTML = `<p class="error" style="padding:20px">${esc(err.message)} The <a href="#/dashboard">dashboard</a> shows the same archive in two dimensions.</p>`;
    }
  };
  document.querySelectorAll("[data-cshow]").forEach((b) => b.addEventListener("click", () => {
    const k = b.dataset.cshow;
    state.constShow[k] = state.constShow[k] === false;
    b.setAttribute("aria-pressed", String(state.constShow[k]));
    $("c-sound").setAttribute("aria-pressed", "false");
    mount();
  }));
  await mount();
}

/* ---------- Skills ---------- */
const SKILL_PROMPTS = {
  "esoteric-truth-decoder": "Use esoteric-truth-decoder on CLM-KYB-001. Read the brief at http://127.0.0.1:8765/api/claims/CLM-KYB-001/brief.json, then file your report with its JSON graph to /api/analyses.",
  "archaeoastronomy-verifier": "Use archaeoastronomy-verifier on the Great Pyramid's shafts. Compute with the Truth-Decoder sky engine at http://127.0.0.1:8765/api/sky, then file your report with an alignments block to /api/analyses for ANOM-PYRAMID-SHAFTS.",
  "memetic-epidemiologist": "Use memetic-epidemiologist on the Kybalion's 'Principle of Vibration'. Start from /api/claims/CLM-KYB-001/brief.json and file the four sections to /api/analyses.",
  "archaeological-intelligence-orchestrator": "Use archaeological-intelligence-orchestrator on the Great Pyramid of Giza (SITE-Q37200 in my Truth-Decoder atlas). Read http://127.0.0.1:8765/api/sites/SITE-Q37200/brief.json, run all seven phases and file the JSON dossier to /api/analyses with site_id SITE-Q37200.",
  "geological-weathering-evaluator": "Use geological-weathering-evaluator on the Sphinx enclosure (SITE-Q130958). Read http://127.0.0.1:8765/api/sites/SITE-Q130958/brief.json and file your mass balance and diffusion figures to /api/analyses with site_id SITE-Q130958.",
  "megalithic-engineering-calculator": "Use megalithic-engineering-calculator on the Baalbek trilithon blocks. Find the record with /api/sites?q=baalbek, read its brief.json, and file your blocks to /api/analyses with its site_id.",
  "anomalous-archaeometry-analyzer": "Use anomalous-archaeometry-analyzer on the Predynastic Egyptian stone vessels (an object in my Truth-Decoder atlas; find it with /api/sites?category=object&q=stone vessels). File your metrology and hypothesis matrix with its site_id.",
  "universal-symbol-tracer": "Use universal-symbol-tracer on the 'handbag' motif. Search the archive with http://127.0.0.1:8765/api/search?q=handbag, give each occurrence's Wikidata id where you know it, and file the catalogue to /api/analyses.",
  "fair-test-planner": "Use fair-test-planner on the staring claim. Read http://127.0.0.1:8765/api/claims/CLM-STARE-001/brief.json, write a test that both sides would accept, with its pass mark, and file the plan to /api/analyses.",
  "suppression-claim-investigator": "Use suppression-claim-investigator on 'the 1909 Grand Canyon cave was covered up'. Say which steps are on paper and which aren't, for the accuser and the institution alike, and give me the report.",
  "webgl-state-machine-architect": "Use webgl-state-machine-architect to render http://127.0.0.1:8765/api/graph.json in my Tauri app, following docs/contracts/graph.schema.json.",
};

async function viewSkills() {
  const [info, claims] = await Promise.all([api("/api/skills"), state.claims?.length ? state.claims : api("/api/claims")]);
  state.claims = claims;
  const cards = Object.entries(info.skills).map(([k, v]) => `<li class="frame skill">
      <h2>${esc(v.title)}</h2><p class="small muted mono">${esc(k)}</p>
      <p>${esc(v.does)}</p>
      <p class="small"><strong>Reads:</strong> ${v.reads.map((r) => `<code>${esc(r)}</code>`).join(" ")}</p>
      <p class="small"><strong>Files back:</strong> ${esc(v.files)}</p>
      ${k === "webgl-state-machine-architect" ? `<p class="small"><a href="#/constellation">See the graph in 3D here</a></p>` : `<p class="small">${v.analyses} analys${v.analyses === 1 ? "is" : "es"} filed.</p>`}
      <details><summary class="small">Example request to Claude or Gemini</summary><p class="small prompt">${esc(SKILL_PROMPTS[k])}</p></details></li>`).join("");
  const claimOpts = `<option value="">No claim</option>` + claims.map((c) => `<option value="${esc(c.claim_id)}">${esc(c.text.slice(0, 90))}</option>`).join("");
  const recent = info.recent.map(analysisRow).join("");
  paint(`<div class="page">
    <h1 class="title" tabindex="-1" style="margin-top:26px">Skills that work alongside the archive</h1>
    <p class="lede">Eleven agent skills, used from Claude or Gemini, read from the archive through its API and file what they find back beside a claim, an anomaly, or a site or object in the atlas. Six of them form the archaeological research pipeline; every site and object page shows its seven phases with a request ready to copy. An analysis is kept as context. It never changes a verdict; only evidence does.</p>
    <ul class="skills">${cards}</ul>
    ${isPreview() ? needsApp("Skills read from the app and file to it, so running one") : `<section class="frame gather" style="margin-top:30px"><h2 class="section-title">File a skill's output</h2>
      <p class="small muted" style="margin:0">Ran a skill in a chat? Paste its whole output here, including any JSON block. The app pulls out the graph, the alignments or the four sections, checks them, and recomputes any alignment with its own sky engine.</p>
      <div class="form-grid">
        <label>Skill<select id="sk-skill">${Object.keys(info.skills).filter((k) => k !== "webgl-state-machine-architect").map((k) => `<option value="${k}">${esc(info.skills[k].title)}</option>`).join("")}</select></label>
        <label>Claim<select id="sk-claim">${claimOpts}</select></label>
        <label>Or an anomaly id<input id="sk-anom" placeholder="ANOM-PYRAMID-SHAFTS" spellcheck="false"></label>
        <label>Or a site or object id<input id="sk-site" placeholder="SITE-Q37200, OBJ-Q182324" spellcheck="false"></label>
        <label>Produced by<input id="sk-by" placeholder="Claude Opus 5.5, Gemini..."></label>
        <label class="wide">The skill's output<textarea id="sk-text" rows="8" spellcheck="false"></textarea></label>
      </div>
      <div class="decoder-actions"><button class="btn solid" id="sk-file">File it</button><span id="sk-status" role="status"></span></div></section>`}
    <section class="block" style="max-width:none;margin-top:30px"><h2>Recently filed</h2>${recent ? `<ul class="analyses">${recent}</ul>` : `<p class="empty">Nothing filed yet.</p>`}</section>
    <section class="block" style="margin-top:30px"><h2>For agents</h2><ul>
      <li><code>GET /api/claims/{id}/brief.json</code>: the claim, its verdict, evidence by tier and type, the rival account, anomalies, and how to file back.</li>
      <li><code>GET /api/sites/{id}/brief.json</code>: a site or object with both datings and readings, the seven-phase pipeline, related claims and anomalies, and how to file back with <code>site_id</code>.</li>
      <li><code>GET /api/search?q=</code> searches everything; <code>GET /api/subject/outside?q=</code> gathers Wikipedia, Wikidata, papers, books, old texts and independent research.</li>
      <li><code>POST /api/analyses</code> with <code>{"skill", "claim_id" or "anomaly_id", "text", "produced_by"}</code>. The contract is in <code>docs/contracts/analysis.schema.json</code>.</li>
      <li><code>GET /api/graph.json</code>: claims, anomalies and decoded symbols as weighted nodes and edges (<code>docs/contracts/graph.schema.json</code>).</li>
      <li>The sky engine: <code>POST /api/sky/compute</code>, <code>/when</code>, <code>/matches</code> and <code>/alignment</code>, or <code>python -m scripts.sky</code>.</li>
      <li>The coincidence test: <code>node tools/coincidence-cli.js --numbers "..." --targets both --json</code>.</li></ul></section></div>`);
  $("sk-file")?.addEventListener("click", async () => {
    const st = $("sk-status");
    const text = $("sk-text").value.trim();
    if (text.length < 10) { st.textContent = "Paste the skill's output first."; return; }
    try {
      const a = await api("/api/analyses", { method: "POST", body: JSON.stringify({ skill: $("sk-skill").value, claim_id: $("sk-claim").value || null,
        anomaly_id: $("sk-anom").value.trim() || null, site_id: $("sk-site").value.trim() || null, text, produced_by: $("sk-by").value.trim() || null }) });
      st.innerHTML = `Filed${a.claim_id ? `. <a href="#/claim/${encodeURIComponent(a.claim_id)}">Open the claim</a>` : a.anomaly_id ? `. <a href="#/anomalies/${encodeURIComponent(a.anomaly_id)}">Open the anomaly</a>` : a.site_id ? `. <a href="#/sites/${encodeURIComponent(a.site_id)}">Open the record</a>` : ""}.${a.issues.length ? ` ${a.issues.map(esc).join(" ")}` : ""}`;
      $("sk-text").value = "";
    } catch (err) {
      st.innerHTML = `<span class="error">${esc(err.message)}</span>`;
    }
  });
}

function analysisRow(a) {
  const where = a.claim_id ? `<a href="#/claim/${encodeURIComponent(a.claim_id)}">${esc(a.claim_id)}</a>` : a.anomaly_id ? `<a href="#/anomalies/${encodeURIComponent(a.anomaly_id)}">${esc(a.anomaly_id)}</a>` : a.site_id ? `<a href="#/sites/${encodeURIComponent(a.site_id)}">${esc(a.site_id)}</a>` : "";
  return `<li><strong>${esc(a.title)}</strong> <span class="small muted">${esc(a.skill_title)}${a.produced_by ? `, by ${esc(a.produced_by)}` : ""}, ${esc(String(a.created_at).slice(0, 10))}</span> ${where}</li>`;
}

function reportHtml(text) {
  return String(text || "").split(/\n{2,}/).map((para) => {
    const t = para.trim();
    if (!t) return "";
    const h = t.match(/^#{1,4}\s+(.*)$/);
    if (h && !t.includes("\n")) return `<h4>${esc(h[1])}</h4>`;
    if (/^(\s*[-*]\s|\s*\d+\.\s)/.test(t)) return `<ul>${t.split("\n").map((l) => `<li>${esc(l.replace(/^\s*([-*]|\d+\.)\s*/, "").replace(/\*\*/g, ""))}</li>`).join("")}</ul>`;
    return `<p>${esc(t.replace(/\*\*/g, ""))}</p>`;
  }).join("");
}

function analysisBlock(a) {
  const p = a.payload || {};
  const memetic = ["original_isolate", "transmission_vectors", "modern_presentation", "inoculation_strategy"].filter((k) => p[k])
    .map((k) => `<h4>${esc(k.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase()))}</h4>${reportHtml(typeof p[k] === "string" ? p[k] : JSON.stringify(p[k], null, 1))}`).join("");
  const graph = p.graph ? `<p class="small">Graph: ${p.graph.nodes.length} symbols and ${p.graph.edges.length} links${p.threat_level != null ? `, threat level ${p.threat_level}` : ""}. <a href="#/constellation/${encodeURIComponent(a.claim_id || "")}">See it in the constellation</a></p>` : "";
  const checks = (a.engine_checks || []).map(checkHtml).join("");
  const where = a.site_id && !String(location.hash).includes(a.site_id) ? ` <a class="small" href="#/sites/${encodeURIComponent(a.site_id)}">${esc(a.site_id)}</a>` : "";
  return `<details class="analysis"><summary><span class="a-status" style="--st:var(--gold)">${esc(a.skill_title)}</span> <strong>${esc(a.title)}</strong>${where}
      <span class="small muted">${a.produced_by ? `by ${esc(a.produced_by)}, ` : ""}${esc(String(a.created_at).slice(0, 10))}</span></summary>
    <div class="analysis-body">${graph}${checks}${memetic || reportHtml(a.report)}
      ${a.issues?.length ? `<p class="small muted">Filing notes: ${a.issues.map(esc).join(" ")}</p>` : ""}
      ${isPreview() ? "" : `<button class="btn ghost small" data-del-analysis="${a.id}">Remove this analysis</button>`}</div></details>`;
}

/* ======================= Sites ======================= */
const SITE_STATUS = {
  established: ["Researched", "var(--g-established)"], contested_date: ["Date contested", "var(--g-speculative)"],
  contested_origin: ["Origin contested", "var(--g-unsupported)"], recorded: ["Recorded", "var(--g-untestable)"],
  reported: ["Newly reported", "var(--focus)"], contested_interpretation: ["Reading contested", "var(--g-speculative)"],
  contested_authenticity: ["Authenticity contested", "var(--g-unsupported)"], forgery: ["Judged a forgery", "var(--g-unsupported)"],
  natural_object: ["Judged natural", "var(--g-untestable)"],
};
const SITE_GROUPS = [
  ["Tombs and dolmens", "var(--g-unsupported)", ["dolmen", "passage_tomb", "chamber_tomb", "gallery_grave", "court_tomb", "wedge_tomb", "portal_tomb", "cairn", "cist", "naveta"]],
  ["Stones, rows and circles", "var(--gold)", ["menhir", "stone_circle", "stone_row", "henge", "trilithon", "ship_setting", "statue", "stele", "stone_jar", "taula", "megalith"]],
  ["Temples, towers and masonry", "var(--g-established)", ["megalithic_temple", "pyramid", "megalithic_masonry", "enclosure", "platform", "observatory", "nuraghe", "talaiot"]],
  ["Other", "var(--g-untestable)", []],
  ["Objects, where found", "var(--focus)", []],
];
const CONTESTED = ["contested_date", "contested_origin", "contested_interpretation", "contested_authenticity", "forgery"];
const siteStatusChip = (st) => { const [n, c] = SITE_STATUS[st] || [st, "var(--ink-soft)"]; return `<span class="site-status" style="--c:${c}">${esc(n)}</span>`; };
const fmtCount = (n) => Number(n || 0).toLocaleString("en-US");

function siteQuery(extra = {}) {
  const f = { ...(state.siteFilters || {}), ...extra };
  if (f.category !== "site") delete f.megalithic;  // the megalithic filter is about sites
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(f)) if (v !== "" && v != null && v !== false) p.set(k, v);
  return p.toString();
}

async function viewSites(id) {
  if (id) return viewSite(id);
  const fac = await api("/api/sites/facets");
  state.siteFacets = fac;
  const fl = state.siteFilters ||= { category: "site", q: "", kind: "", country: "", status: "", curated: false, oriented: false, megalithic: true, new_days: "" };
  const kindOpts = Object.entries(fac.kinds).map(([k, n]) => `<option value="${esc(k)}" ${k === fl.kind ? "selected" : ""}>${esc(fac.kind_labels[k] || k)} (${fmtCount(n)})</option>`).join("");
  const countryOpts = fac.countries.map((c) => `<option ${c.name === fl.country ? "selected" : ""}>${esc(c.name)}</option>`).join("");
  const statusOpts = Object.entries(fac.statuses).map(([k, n]) => `<option value="${esc(k)}" ${k === fl.status ? "selected" : ""}>${esc(SITE_STATUS[k]?.[0] || k)} (${fmtCount(n)})</option>`).join("");
  const contested = CONTESTED.reduce((n, k) => n + (fac.statuses[k] || 0), 0);
  const cats = fac.categories || {};
  const catBtn = (v, label) => `<button class="seg-btn" data-cat="${v}" aria-pressed="${(fl.category || "") === v}">${label}</button>`;
  const lastNew = fac.imports.find((r) => r.added && !String(r.source).startsWith("seed:"));
  paint(`<div class="page">
    <h1 class="title" tabindex="-1" style="margin-top:26px">The atlas: sites and objects</h1>
    <p class="lede">Every megalithic site the app knows, and the ancient objects, tools, devices and texts that go with them, from its own researched list, Wikidata and OpenStreetMap${isPreview() ? "." : ", and anything you or your skills add. It keeps itself current: new records in those databases, new files and new reports are merged in as they arrive, and nothing already on file is lost."}</p>
    <div class="site-stats">
      <div class="frame"><strong>${fmtCount(cats.site ?? fac.total)}</strong><span>sites and monuments</span></div>
      <div class="frame"><strong>${fmtCount(cats.object || 0)}</strong><span>objects, tools, devices and texts</span></div>
      <div class="frame"><strong>${fmtCount(fac.curated)}</strong><span>researched, with dates, both readings and sources</span></div>
      <div class="frame"><strong>${fmtCount(fac.oriented)}</strong><span>with a published orientation</span></div>
      <div class="frame"><strong>${fmtCount(contested)}</strong><span>contested: date, origin, reading or authenticity</span></div>
    </div>
    ${fac.refresh?.seeding ? `<p class="flag">Loading the public databases in the background. Reload in a minute to see all of them.</p>` : ""}
    <section class="frame site-filters">
      <div class="seg" role="group" aria-label="Show">${catBtn("site", "Sites")}${catBtn("object", "Objects")}${catBtn("", "Both")}</div>
      <div class="form-grid sites-grid">
      <label class="wide-2">Search<input id="st-q" value="${esc(fl.q)}" placeholder="Stonehenge, Antikythera, bronze, British Museum, Q39671 ..."></label>
      <label>Kind<select id="st-kind"><option value="">Every kind</option>${kindOpts}</select></label>
      <label>Country<select id="st-country"><option value="">Every country</option>${countryOpts}</select></label>
      <label>Status<select id="st-status"><option value="">Any status</option>${statusOpts}</select></label>
      <label ${isPreview() ? "hidden" : ""}>Added<select id="st-new"><option value="">Any time</option>${[7, 30, 365].map((d) => `<option value="${d}" ${String(d) === String(fl.new_days) ? "selected" : ""}>In the last ${d === 365 ? "year" : `${d} days`}</option>`).join("")}</select></label>
      <div class="site-checks wide-2">
        <label class="check small"><input type="checkbox" id="st-cur" ${fl.curated ? "checked" : ""}> Researched only</label>
        <label class="check small"><input type="checkbox" id="st-ori" ${fl.oriented ? "checked" : ""}> With an orientation</label>
        <label class="check small" ${fl.category === "site" ? "" : `style="display:none"`}><input type="checkbox" id="st-meg" ${fl.megalithic ? "checked" : ""}> Megalithic only</label>
      </div></div></section>
    <section class="site-map-wrap">
      <div class="site-map-bar"><span id="st-count" class="small muted" role="status"></span>
        <span class="site-map-btns"><button class="btn ghost small" data-zoom="in" aria-label="Zoom in">+</button><button class="btn ghost small" data-zoom="out" aria-label="Zoom out">−</button>
        <span class="map-pan" role="group" aria-label="Move the map">${[["left", "←", -1, 0], ["up", "↑", 0, 1], ["down", "↓", 0, -1], ["right", "→", 1, 0]].map(([n, a, x, y]) => `<button class="btn ghost small" data-pan="${x},${y}" aria-label="Move ${n}">${a}</button>`).join("")}</span>
        <button class="btn ghost small" data-zoom="europe">Europe</button><button class="btn ghost small" data-zoom="world">World</button></span></div>
      <canvas id="site-map" class="site-map" tabindex="0" role="application" aria-label="Map of the records that match the filters. Arrow keys move the map; plus and minus zoom. The same records are in the list below, as links."></canvas>
      <ul class="site-legend small">${SITE_GROUPS.map(([n, c]) => `<li><span class="swatch${n.startsWith("Objects") ? " diamond" : ""}" style="background:${c}"></span>${esc(n)}</li>`).join("")}
        <li><span class="swatch ring"></span>Researched</li></ul>
      <p class="small muted" style="margin:4px 0 0">Objects are mapped where they were found, when that is known. Drag to move (on a phone, sideways; use the arrows for up and down), scroll or pinch to zoom, select a point to open it. Land outline: Natural Earth. Site data: Wikidata (CC0), <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">© OpenStreetMap contributors</a> (ODbL) and the app's own research.</p>
    </section>
    <div class="sites-cols" ${isPreview() ? `style="grid-template-columns:minmax(0,1fr)"` : ""}>
      <section><h2 class="section-title">${fl.category === "object" ? "Objects" : fl.category === "site" ? "Sites" : "Sites and objects"}</h2><ul class="site-list ${isPreview() ? "sj-atlas-list" : ""}" id="st-list"></ul>
        <div class="decoder-actions"><button class="btn ghost small" id="st-more" hidden>Show more</button>
          ${isPreview() ? "" : `<a class="small" id="st-csv" href="#">Download these as CSV</a><a class="small" id="st-geo" href="#">GeoJSON</a>`}</div></section>
      ${isPreview() ? needsApp("Adding sites and objects, bringing in new ones and downloading the list", "need") : `<aside class="site-side">
        <section class="stat frame"><h2>Keeping it current</h2>
          <p class="small" style="margin:0 0 8px">${fac.refresh.every_days ? `Wikidata and OpenStreetMap are checked every ${fac.refresh.every_days} days while the app runs.` : "Automatic refreshes are off (TD_SITES_REFRESH_DAYS=0)."}
            ${lastNew ? ` The last refresh that found new sites added ${fmtCount(lastNew.added)}.` : ""}</p>
          <ul class="small site-imports">${fac.imports.slice(0, 6).map((r) => `<li><span>${esc(importName(r.source))}</span><span class="muted">${esc((r.finished_at || r.started_at || "").slice(0, 10))}</span><span>${r.status === "done" ? `${fmtCount(r.added)} new, ${fmtCount(r.updated)} updated` : esc(r.status)}</span></li>`).join("")}</ul>
          ${fac.refresh.running ? `<p class="small flag">Importing from ${esc(fac.refresh.running.source)} now.</p>` : ""}
          ${fac.refresh.last_error ? `<p class="small error">Last refresh of ${esc(fac.refresh.last_error.source)} failed: ${esc(fac.refresh.last_error.error)}</p>` : ""}
          <div class="decoder-actions">
            <button class="btn ghost small" data-refresh="wikidata">Check Wikidata now</button><button class="btn ghost small" data-refresh="osm">Check OpenStreetMap now</button>
            <button class="btn ghost small" data-refresh="wikidata_objects">Check Wikidata for objects</button></div>
          <details class="small site-more-import"><summary>Import every archaeological site, not only megaliths</summary>
            <p style="margin:6px 0">Wikidata holds about 325,000 archaeological sites with coordinates; give a country to keep an import small. OpenStreetMap needs an area.</p>
            <div class="form-grid">
              <label>Source<select id="sx-src"><option value="wikidata">Wikidata</option><option value="osm">OpenStreetMap</option></select></label>
              <label>Wikidata country id<input id="sx-country" placeholder="Q142 is France"></label>
              <label class="wide">Area for OpenStreetMap: south, west, north, east<input id="sx-bbox" placeholder="47, -5, 49, -1"></label></div>
            <div class="decoder-actions"><button class="btn ghost small" id="sx-go">Import</button></div></details>
          <label class="small file-pick">Import a file of sites (CSV, GeoJSON, KML or JSON)<input type="file" id="st-file" accept=".csv,.tsv,.txt,.geojson,.json,.kml"></label>
          <span id="st-imp" role="status" class="small"></span></section>
        <section class="stat frame"><h2>New research to check</h2>
          <p class="small" style="margin:0 0 8px">Recent papers on megalithic sites and new discoveries. When one gives a location, add the site.</p>
          <button class="btn ghost small" id="st-leads">Find recent papers</button><div id="st-leads-out" class="small"></div></section>
        ${addSiteForm()}
      </aside>`}</div></div>`);
  wireSiteFilters();
  initSiteMap();
  document.querySelectorAll("[data-refresh]").forEach((b) => b.addEventListener("click", () => startRefresh(b.dataset.refresh)));
  $("st-file")?.addEventListener("change", importSiteFile);
  $("sx-go")?.addEventListener("click", () => {
    const source = $("sx-src").value, country = $("sx-country").value.trim().toUpperCase(), bb = $("sx-bbox").value.split(",").map((x) => Number(x.trim()));
    const body = { source, scope: "archaeological" };
    if (country) body.country_qid = country;
    if (bb.length === 4 && bb.every(Number.isFinite)) body.bbox = bb;
    startRefresh(source, body);
  });
  $("st-leads")?.addEventListener("click", showLeads);
  $("sa-go")?.addEventListener("click", addSite);
  $("sa-cat")?.addEventListener("change", () => {
    const obj = $("sa-cat").value === "object";
    document.querySelectorAll(".sa-obj").forEach((el) => { el.hidden = !obj; });
    $("sa-kind").value = obj ? "artefact" : "megalith";
  });
  await refreshSites();
}

function importName(src) {
  const s = String(src || "");
  if (s === "seed:curated.json") return "Researched list";
  if (s === "seed:wikidata_objects.json") return "Wikidata objects snapshot";
  if (s.startsWith("seed:wikidata")) return "Wikidata snapshot";
  if (s.startsWith("seed:osm")) return "OpenStreetMap snapshot";
  if (s === "refresh:wikidata") return "Wikidata refresh";
  if (s === "refresh:wikidata_objects") return "Wikidata objects refresh";
  if (s === "refresh:osm") return "OpenStreetMap refresh";
  if (s.startsWith("file:")) return `File ${s.slice(5)}`;
  return s === "user" ? "Added by you" : s === "skill" ? "Added by a skill" : s;
}

function addSiteForm() {
  return `<section class="stat frame"><h2>Add a site or object</h2>
    <p class="small" style="margin:0">For a newly reported or unlisted site or find. If it matches one on file, your details are added to that one. An object can go on file without a find spot.</p>
    <div class="form-grid">
      <label class="wide">This is<select id="sa-cat"><option value="site">A site or monument</option><option value="object">An object, tool, device or text</option></select></label>
      <label class="wide">Name<input id="sa-name" placeholder="Name used in the report"></label>
      <label>Latitude<input id="sa-lat" inputmode="decimal" placeholder="51.1789"></label>
      <label>Longitude<input id="sa-lon" inputmode="decimal" placeholder="-1.8262"></label>
      <label>Kind<select id="sa-kind">${Object.entries(state.siteFacets?.kind_labels || {}).map(([k, n]) => `<option value="${esc(k)}" ${k === "megalith" ? "selected" : ""}>${esc(n)}</option>`).join("")}</select></label>
      <label>Country<input id="sa-country"></label>
      <label class="sa-obj" hidden>Material<input id="sa-mat" placeholder="bronze, granite ..."></label>
      <label class="sa-obj" hidden>Held at<input id="sa-held" placeholder="Museum or collection"></label>
      <label class="wide">Source link<input id="sa-url" placeholder="https:// report, paper or survey"></label>
      <label class="wide">Notes<textarea id="sa-notes" rows="2" placeholder="What was found, by whom, and when"></textarea></label>
    </div><div class="decoder-actions"><button class="btn ghost small" id="sa-go">Add it</button><span id="sa-status" role="status" class="small"></span></div></section>`;
}

function wireSiteFilters() {
  const read = () => {
    state.siteFilters = { category: state.siteFilters?.category ?? "site", q: $("st-q").value.trim(), kind: $("st-kind").value, country: $("st-country").value, status: $("st-status").value,
      new_days: $("st-new").value, curated: $("st-cur").checked, oriented: $("st-ori").checked, megalithic: $("st-meg").checked };
    refreshSites();
  };
  let t = 0;
  $("st-q").addEventListener("input", () => { clearTimeout(t); t = setTimeout(() => { if ($("st-q")) read(); }, 300); });
  ["st-kind", "st-country", "st-status", "st-new", "st-cur", "st-ori", "st-meg"].forEach((i) => $(i).addEventListener("change", read));
  let more = false;
  $("st-more").addEventListener("click", async () => {
    if (more) return;
    more = true;
    try { await loadSiteList(true); } catch (err) { siteError(err); }
    more = false;
  });
  document.querySelectorAll("[data-cat]").forEach((b) => b.addEventListener("click", () => {
    state.siteFilters = { ...state.siteFilters, category: b.dataset.cat, kind: "" };
    viewSites().then(() => document.querySelector(`[data-cat="${b.dataset.cat}"]`)?.focus({ preventScroll: true }));
  }));
}

const siteError = (err) => { $("st-count").innerHTML = `<span class="error">${esc(err.message)}</span>`; };
async function refreshSites() {
  const qs = siteQuery(), current = latest("sites");
  if (!isPreview()) {
    $("st-csv").href = `/api/sites/export.csv?${qs}`;
    $("st-geo").href = `/api/sites/export.geojson?${qs}`;
  }
  try {
    const [pts] = await Promise.all([api(`/api/sites/points?${qs}`), loadSiteList(false)]);
    if (!current()) return;
    state.sitePoints = pts;
    drawSiteMap();
  } catch (err) {
    if (!current()) return;
    siteError(err);
    $("st-more").hidden = true;  // the list on screen is for the filters before
  }
}

async function loadSiteList(append) {
  const asked = newest.sites, offset = append ? state.siteOffset + 25 : 0;
  const arrived = whenSlow(() => { if (asked === newest.sites) $("st-count").textContent = "Loading."; });
  const r = await api(`/api/sites?${siteQuery({ limit: 25, offset })}`).finally(arrived);
  if (asked !== newest.sites) return;
  state.siteOffset = offset;
  const rows = r.sites.map((x) => `<li class="frame"><a href="#/sites/${encodeURIComponent(x.site_id)}">
      <span class="sl-name">${esc(x.name)}${x.unnamed ? ` <span class="muted small">(unnamed)</span>` : ""}</span>
      <span class="sl-meta small"><span>${esc(x.kind_label)}</span>${x.category === "object" && x.material ? `<span>${esc(x.material)}</span>` : ""}${x.country ? `<span>${esc(x.country)}</span>` : ""}${x.date_from != null ? `<span>${esc(yearLabel(x.date_from))}${x.date_to != null && x.date_to !== x.date_from ? ` to ${esc(yearLabel(x.date_to))}` : ""}</span>` : ""}</span>
      <span class="sl-tags">${x.curated || x.status !== "recorded" ? siteStatusChip(x.status) : ""}${x.orientations ? `<span class="site-tag">Orientation</span>` : ""}${x.alternatives ? `<span class="site-tag">${x.alternatives} alternative date${x.alternatives > 1 ? "s" : ""}</span>` : ""}${x.readings ? `<span class="site-tag">${x.readings} alternative reading${x.readings > 1 ? "s" : ""}</span>` : ""}${x.category === "object" && state.siteFilters?.category !== "object" ? `<span class="site-tag">Object</span>` : ""}</span>
      ${x.category === "object" && x.held_at ? `<span class="small muted">Held at ${esc(x.held_at)}</span>` : ""}</a></li>`).join("");
  if (append) $("st-list").insertAdjacentHTML("beforeend", rows);
  else $("st-list").innerHTML = rows || `<li class="empty">Nothing matches. ${isPreview() ? "Clear a filter." : "Clear a filter, or add it if it's missing."}</li>`;
  $("st-more").hidden = r.offset + r.sites.length >= r.total;
  const noun = state.siteFilters?.category === "object" ? ["object", "objects"] : state.siteFilters?.category === "site" ? ["site", "sites"] : ["record", "records"];
  $("st-count").textContent = `${fmtCount(r.total)} ${r.total === 1 ? noun[0] : noun[1]} match`;
}

/* The map: an equirectangular canvas with pan and zoom, drawn from parallel arrays so tens of thousands of points stay fast. */
function initSiteMap() {
  const cv = $("site-map");
  const fill = () => Math.max(1, (cv.clientHeight / Math.max(cv.clientWidth, 1)) * 360 / 140);
  const m = state.siteMap ||= { lon: 12, lat: 22, k: fill() };
  const ptrs = new Map();
  let drag = null, moved = false;
  const pos = (e) => { const r = cv.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  const zoomAt = (x, y, factor) => {
    const [lon, lat] = siteUnproject(x, y);
    m.k = Math.min(400, Math.max(1, m.k * factor));
    const [x2, y2] = siteProject(lon, lat);
    const s = siteScale();
    m.lon += (x2 - x) / s; m.lat -= (y2 - y) / s;
    clampMap(); queueMap();
  };
  cv.addEventListener("wheel", (e) => { e.preventDefault(); const [x, y] = pos(e); zoomAt(x, y, e.deltaY < 0 ? 1.25 : 0.8); }, { passive: false });
  cv.addEventListener("pointerdown", (e) => { cv.setPointerCapture(e.pointerId); ptrs.set(e.pointerId, pos(e)); drag = { p: pos(e), lon: m.lon, lat: m.lat }; moved = false; });
  cv.addEventListener("pointermove", (e) => {
    const p = pos(e);
    if (ptrs.size === 2 && ptrs.has(e.pointerId)) {
      const [a, b] = [...ptrs.values()];
      const d0 = Math.hypot(a[0] - b[0], a[1] - b[1]);
      ptrs.set(e.pointerId, p);
      const [c, d] = [...ptrs.values()];
      const d1 = Math.hypot(c[0] - d[0], c[1] - d[1]);
      if (d0 > 0) zoomAt((c[0] + d[0]) / 2, (c[1] + d[1]) / 2, d1 / d0);
      moved = true;
      return;
    }
    if (drag && ptrs.size === 1) {
      const s = siteScale();
      if (Math.hypot(p[0] - drag.p[0], p[1] - drag.p[1]) > 4) moved = true;
      m.lon = drag.lon - (p[0] - drag.p[0]) / s; m.lat = drag.lat + (p[1] - drag.p[1]) / s;
      clampMap(); queueMap();
    } else hoverSite(p);
  });
  const end = (e) => {
    ptrs.delete(e.pointerId);
    if (drag && !moved && ptrs.size === 0) { const hit = nearestSite(pos(e)); if (hit) location.hash = `#/sites/${encodeURIComponent(hit.id)}`; }
    if (ptrs.size === 0) drag = null;
    else drag = { p: [...ptrs.values()][0], lon: m.lon, lat: m.lat };  // one finger left after a pinch: carry on from here
  };
  cv.addEventListener("pointerup", end);
  cv.addEventListener("pointercancel", (e) => { ptrs.delete(e.pointerId); if (!ptrs.size) drag = null; });
  const panBy = (x, y) => { const s = siteScale(); m.lon += (x * cv.clientWidth * 0.2) / s; m.lat += (y * cv.clientHeight * 0.2) / s; clampMap(); queueMap(); };
  document.querySelectorAll("[data-pan]").forEach((b) => b.addEventListener("click", () => panBy(...b.dataset.pan.split(",").map(Number))));
  cv.addEventListener("keydown", (e) => {
    const step = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] }[e.key];
    if (step) panBy(...step);
    else if (e.key === "+" || e.key === "=") zoomAt(cv.clientWidth / 2, cv.clientHeight / 2, 1.6);
    else if (e.key === "-") zoomAt(cv.clientWidth / 2, cv.clientHeight / 2, 1 / 1.6);
    else return;
    e.preventDefault();
  });
  cv.addEventListener("pointerleave", () => { $("tip").hidden = true; });
  cv.addEventListener("dblclick", (e) => { const [x, y] = pos(e); zoomAt(x, y, 2); });
  document.querySelectorAll("[data-zoom]").forEach((b) => b.addEventListener("click", () => {
    const z = b.dataset.zoom, r = cv.getBoundingClientRect();
    if (z === "in") zoomAt(r.width / 2, r.height / 2, 1.6);
    else if (z === "out") zoomAt(r.width / 2, r.height / 2, 1 / 1.6);
    else { Object.assign(m, z === "europe" ? { lon: 6, lat: 50, k: 5.5 } : { lon: 12, lat: 22, k: fill() }); clampMap(); queueMap(); }
  }));
  const ro = new ResizeObserver(() => drawSiteMap());
  ro.observe(cv);
}
function siteScale() { const cv = $("site-map"); return (cv.clientWidth / 360) * state.siteMap.k; }
function siteProject(lon, lat) { const cv = $("site-map"), s = siteScale(), m = state.siteMap; return [cv.clientWidth / 2 + (lon - m.lon) * s, cv.clientHeight / 2 - (lat - m.lat) * s]; }
function siteUnproject(x, y) { const cv = $("site-map"), s = siteScale(), m = state.siteMap; return [m.lon + (x - cv.clientWidth / 2) / s, m.lat - (y - cv.clientHeight / 2) / s]; }
function clampMap() {
  const m = state.siteMap, cv = $("site-map"), s = siteScale();
  const halfW = cv.clientWidth / 2 / s, halfH = cv.clientHeight / 2 / s;
  m.lon = Math.min(180 - Math.min(halfW, 180), Math.max(-180 + Math.min(halfW, 180), m.lon));
  m.lat = Math.min(84 - Math.min(halfH, 70), Math.max(-60 + Math.min(halfH, 70), m.lat));
}
function drawSiteMap() {
  const cv = $("site-map");
  if (!cv) return;
  const w = cv.clientWidth, h = cv.clientHeight, dpr = Math.min(devicePixelRatio || 1, 2);
  if (cv.width !== Math.round(w * dpr) || cv.height !== Math.round(h * dpr)) { cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr); }
  const ctx = cv.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, w, h);
  const css = getComputedStyle(document.documentElement);
  const col = (v) => css.getPropertyValue(v.replace(/^var\(|\)$/g, "")).trim() || "#999";
  clampMap();
  ctx.fillStyle = col("var(--rule-soft)");
  ctx.strokeStyle = col("var(--rule)");
  ctx.lineWidth = 0.8;
  const ws = (w / 360) * state.siteMap.k / 10, wx = w / 2 - state.siteMap.lon * ws * 10, wy = h / 2 + state.siteMap.lat * ws * 10;
  for (const ring of window.TD_WORLD || []) {
    ctx.beginPath();
    for (let i = 0; i < ring.length; i += 2) { const x = wx + ring[i] * ws, y = wy - ring[i + 1] * ws; if (i) ctx.lineTo(x, y); else ctx.moveTo(x, y); }
    ctx.closePath(); ctx.fill(); ctx.stroke();
  }
  const p = state.sitePoints;
  if (!p) return;
  p.g ||= siteGroups(p);
  const groups = SITE_GROUPS.map((g) => col(g[1]));
  const m = state.siteMap, s = (w / 360) * m.k, ox = w / 2 - m.lon * s, oy = h / 2 + m.lat * s;
  const r = Math.min(4, 1.1 + Math.log2(m.k) * 0.55), d = r + 1.2, rings = new Path2D();
  const cw = Math.ceil((w + 11) * dpr), cells = cw * Math.ceil((h + 11) * dpr), seen = new Uint8Array(cells * SITE_GROUPS.length);
  const paths = SITE_GROUPS.map(() => new Path2D());
  for (let i = 0; i < p.id.length; i++) {
    const x = ox + p.lon[i] * s, y = oy - p.lat[i] * s;
    if (x < -5 || y < -5 || x > w + 5 || y > h + 5) continue;
    const g = p.g[i], path = paths[g], cell = g * cells + ((y + 5) * dpr | 0) * cw + ((x + 5) * dpr | 0);
    if (seen[cell] && !(p.f[i] & 1)) continue;  // one path per kind is filled as a union, so a second dot on the same pixel adds nothing
    seen[cell] = 1;
    if (g === 4) { path.moveTo(x, y - d); path.lineTo(x + d, y); path.lineTo(x, y + d); path.lineTo(x - d, y); path.closePath(); }
    else { path.moveTo(x + r, y); path.arc(x, y, r, 0, Math.PI * 2); }
    if (p.f[i] & 1) { rings.moveTo(x + r + 2.6, y); rings.arc(x, y, r + 2.6, 0, Math.PI * 2); }
  }
  ctx.globalAlpha = 0.85;
  paths.forEach((path, g) => { ctx.fillStyle = groups[g]; ctx.fill(path); });
  ctx.globalAlpha = 1;
  ctx.lineWidth = 1.6;
  ctx.strokeStyle = col("var(--ink)");
  ctx.stroke(rings);
}
let mapRaf = 0;
function queueMap() { mapRaf ||= requestAnimationFrame(() => { mapRaf = 0; drawSiteMap(); }); }
function siteGroups(p) {
  const kg = p.kinds.map((k) => { const i = SITE_GROUPS.findIndex((g) => g[2].includes(k)); return i < 0 ? 3 : i; });
  return Uint8Array.from(p.k, (k, i) => (p.f[i] & 32 ? 4 : kg[k]));
}
function nearestSite([x, y]) {
  const p = state.sitePoints, cv = $("site-map");
  if (!p) return null;
  const m = state.siteMap, w = cv.clientWidth, h = cv.clientHeight, s = (w / 360) * m.k, ox = w / 2 - m.lon * s, oy = h / 2 + m.lat * s;
  let best = null, bd = 10;
  for (let i = 0; i < p.id.length; i++) {
    const dx = ox + p.lon[i] * s - x, dy = oy - p.lat[i] * s - y;
    if (dx > 13 || dx < -13 || dy > 13 || dy < -13) continue;
    const d = Math.hypot(dx, dy) - (p.f[i] & 1 ? 3 : 0);
    if (d < bd) { bd = d; best = i; }
  }
  return best == null ? null : { id: p.id[best], name: p.name?.[best], kind: p.kinds[p.k[best]], f: p.f[best], i: best };
}
function hoverSite(pos) {
  const hit = nearestSite(pos), tip = $("tip");
  const cv = $("site-map");
  cv.style.cursor = hit ? "pointer" : "grab";
  if (!hit) { tip.hidden = true; return; }
  const r = cv.getBoundingClientRect();
  tip.innerHTML = `<strong>${esc(hit.name || "Unnamed")}</strong><br><span class="small">${esc(state.siteFacets?.kind_labels?.[hit.kind] || hit.kind)}${hit.f & 32 ? ", object" : ""}${hit.f & 1 ? ", researched" : ""}${hit.f & 2 ? ", contested" : ""}</span>`;
  tip.hidden = false;
  tip.style.left = `${Math.min(innerWidth - 220, r.left + pos[0] + 14)}px`;
  tip.style.top = `${Math.min(innerHeight - tip.offsetHeight - 12, r.top + pos[1] + 14)}px`;
}

async function startRefresh(source, body = null) {
  const st = $("st-imp");
  try {
    await api("/api/sites/import", { method: "POST", body: JSON.stringify(body || { source }) });
    st.textContent = `Checking ${source === "osm" ? "OpenStreetMap" : source === "wikidata_objects" ? "Wikidata for objects" : "Wikidata"}. This runs in the background and can take a few minutes; new records appear when it finishes.`;
  } catch (err) { st.innerHTML = `<span class="error">${esc(err.message)}</span>`; }
}
async function importSiteFile(e) {
  const file = e.target.files?.[0], st = $("st-imp");
  if (!file) return;
  if (file.size > 25e6) { st.innerHTML = `<span class="error">That file is over 25 MB; split it.</span>`; return; }
  st.textContent = `Reading ${file.name}.`;
  try {
    const r = await api("/api/sites/import/file", { method: "POST", body: JSON.stringify({ filename: file.name, content: await file.text() }) });
    st.textContent = `${file.name}: ${fmtCount(r.records)} rows, ${fmtCount(r.added)} new sites, ${fmtCount(r.updated)} matched sites already on file.${r.error ? ` ${r.error}` : ""}`;
    state.siteFilters = { ...state.siteFilters, new_days: "" };
    await refreshSites();
  } catch (err) { st.innerHTML = `<span class="error">${esc(err.message)}</span>`; }
}
async function addSite() {
  const st = $("sa-status");
  const url = $("sa-url").value.trim(), obj = $("sa-cat").value === "object";
  const num = (i) => ($(i).value.trim() === "" ? null : readNumber($(i).value));
  const odd = ["sa-lat", "sa-lon"].find((i) => Number.isNaN(num(i)));
  if (odd) { fieldError(odd, "sa-status", "Write it as a number of degrees, like 51.1789. South and west are minus."); return; }
  const body = { name: $("sa-name").value.trim(), category: obj ? "object" : "site", lat: num("sa-lat"), lon: num("sa-lon"), kinds: [$("sa-kind").value],
    country: $("sa-country").value.trim() || null, notes: $("sa-notes").value.trim(), source: url ? { url } : null };
  if (obj) { body.material = $("sa-mat").value.trim() || null; body.held_at = $("sa-held").value.trim() || null; }
  const placed = Number.isFinite(body.lat) && Number.isFinite(body.lon);
  if (!body.name || (!obj && !placed) || ((body.lat == null) !== (body.lon == null))) {
    st.innerHTML = `<span class="error">${obj ? "Give a name; a find spot needs both latitude and longitude." : "Give a name, a latitude and a longitude."}</span>`; return;
  }
  try {
    const r = await api("/api/sites", { method: "POST", body: JSON.stringify(body) });
    location.hash = `#/sites/${encodeURIComponent(r.site_id)}`;
  } catch (err) { st.innerHTML = `<span class="error">${esc(err.message)}</span>`; }
}
async function showLeads() {
  const out = $("st-leads-out");
  out.innerHTML = `<p class="muted">Searching OpenAlex.</p>`;
  try {
    const r = await api("/api/sites/leads");
    out.innerHTML = r.leads.length ? `<ul class="site-leads">${r.leads.slice(0, 15).map((x) => {
      const link = x.doi ? `https://doi.org/${encodeURI(x.doi)}` : safeUrl(x.url);
      return `<li>${link ? `<a href="${esc(link)}" target="_blank" rel="noopener noreferrer">${esc(x.title)}</a>` : esc(x.title)}<br><span class="muted">${esc([x.authors?.slice(0, 2).join(", "), x.venue, x.date].filter(Boolean).join(" · "))}</span></li>`;
    }).join("")}</ul>` : `<p class="muted">No recent papers found.</p>`;
  } catch (err) { out.innerHTML = `<p class="error">${esc(err.message)}</p>`; }
}

/* ----- one site ----- */
async function viewSite(id) {
  const d = await api(`/api/sites/${encodeURIComponent(id)}`);
  state.site = d;
  if (!state.claims?.length) { try { state.claims = await api("/api/claims"); } catch (_) { /* optional */ } }
  const claimText = (cid) => state.claims.find((c) => c.claim_id === cid)?.text || cid;
  const ref = (src) => {
    const link = safeUrl(src?.url);
    if (!src || !(src.title || link)) return "";
    return ` <span class="small muted">Source: ${link ? `<a href="${esc(link)}" target="_blank" rel="noopener noreferrer">${esc(src.title || linkHost(link))}</a>` : esc(src.title)}.</span>`;
  };
  const md = d.mainstream_date;
  const alts = d.alternative_dates || [];
  const oris = d.orientation_list || [];
  const obj = d.category === "object";
  const coords = d.lat != null ? `${obj ? "Found at " : ""}${d.lat.toFixed(4)}°, ${d.lon.toFixed(4)}°` : obj ? "Find spot not known" : "Position not known yet";
  const reads = d.alternative_readings || [];
  const fa = d.found_at || {};
  const readList = `<ul class="site-alts">${reads.map((a) => `<li><p>${esc(a.summary)}${a.proposed_by ? ` <span class="small muted">${esc(a.proposed_by)}</span>` : ""}</p><p class="small">${ref(a.source)}${a.added_by ? ` <span class="muted">Added by ${esc(a.added_by)}.</span>` : ""}</p></li>`).join("")}</ul>`;
  const objectBlock = obj ? `<section class="site-facts frame"><dl>
      <div><dt>Found</dt><dd>${esc(fa.place || "Not recorded")}${fa.year_found != null ? `, ${fa.year_found >= 1000 ? `in ${fa.year_found}` : esc(yearLabel(fa.year_found))}` : ""}${fa.how ? `<br><span class="small muted">${esc(fa.how)}</span>` : ""}${ref(fa.source)}</dd></div>
      <div><dt>Held at</dt><dd>${esc(d.held_at || "Not recorded")}</dd></div>
      <div><dt>Material</dt><dd>${esc(d.material || "Not recorded")}</dd></div></dl></section>
    <section class="site-accounts">
      <div class="frame"><h2>What it is: the mainstream reading</h2>${d.mainstream_reading ? `<p>${esc(d.mainstream_reading.summary)}</p><p class="small">${ref(d.mainstream_reading.source)}</p>` : `<p class="empty">No reading on file yet.</p>`}</div>
      <div class="frame"><h2>Alternative readings</h2>${reads.length ? readList : `<p class="empty">No alternative reading on file.</p>`}</div>
    </section>` : "";
  paint(`<div class="page site-page">
    <p class="small" style="margin:26px 0 0"><a href="#/sites">${obj ? "All objects" : "All sites"}</a></p>
    <h1 class="title" tabindex="-1" style="margin-top:6px">${esc(d.name)}</h1>
    <p class="site-meta">${siteStatusChip(d.status)}<span>${esc((d.kind_labels || d.kinds).join(", "))}</span>${d.country ? `<span>${esc(d.country)}</span>` : ""}<span>${esc(coords)}</span>${d.megalithic || obj ? "" : `<span>Not megalithic</span>`}</p>
    ${d.alt_names?.length ? `<p class="small muted" style="margin:6px 0 0">Also known as ${esc(d.alt_names.slice(0, 8).join("; "))}.</p>` : ""}
    ${d.notes ? `<p class="lede" style="max-width:72ch">${esc(d.notes)}</p>` : ""}
    <p class="small muted">${esc(d.status_text)}.</p>
    <div class="decoder-actions">${d.lat != null && !obj ? `<button class="btn solid" id="site-sky">Open in the sky engine</button>` : ""}
      ${d.pipeline?.length ? `<button class="btn ghost small" id="site-pipe">Research pipeline, ${d.pipeline.filter((p) => p.status !== "open").length} of 7</button>` : ""}
      ${isPreview() ? `<a class="btn ghost small" href="#/search/${encodeURIComponent(d.name)}">Search the archive for this</a>` : `<a class="btn ghost small" href="#/subject/${encodeURIComponent(d.name)}${d.external_ids?.wikidata ? `?qid=${encodeURIComponent(d.external_ids.wikidata)}` : ""}">Research this ${obj ? "object" : "site"}</a>`}
      ${(d.links || []).map((l) => `<a class="btn ghost small" href="${esc(safeUrl(l.url) || "#")}" target="_blank" rel="noopener noreferrer">${esc(l.label)}</a>`).join("")}</div>
    ${objectBlock}
    <section class="site-accounts">
      <div class="frame"><h2>Mainstream date</h2>${md && (md.label || md.basis) ? `<p class="site-date">${esc(md.label || "Not dated")}</p><p class="small">${esc(md.basis || "")}${ref(md.source)}</p>` : `<p class="empty">No date on file yet.${d.periods?.length ? ` Period: ${esc(d.periods.join(", "))}.` : ""}</p>`}</div>
      <div class="frame"><h2>Alternative dates</h2>${alts.length ? `<ul class="site-alts">${alts.map((a) => `<li><p class="site-date">${esc(a.label || "No date given")}${a.proposed_by ? ` <span class="small muted">proposed by ${esc(a.proposed_by)}</span>` : ""}</p><p class="small">${esc(a.basis || "")}${ref(a.source)}</p></li>`).join("")}</ul>` : `<p class="empty">No alternative dating on file.</p>`}</div>
    </section>
    ${!obj && reads.length ? `<section class="block"><h2>Alternative readings</h2>${readList}</section>` : ""}
    ${obj && !oris.length ? "" : `<section class="block" style="max-width:none"><h2>Orientation</h2>
      ${oris.length ? `<ul class="site-oris">${oris.map((o) => `<li class="frame"><p class="so-az">${o.azimuth_deg != null ? `${azText(o.azimuth_deg)}°` : o.azimuth_range_deg ? `${azText(o.azimuth_range_deg[0])}° to ${azText(o.azimuth_range_deg[1])}°` : "Not measured"}
          ${o.horizon_altitude_deg != null ? `<span class="small muted">horizon ${o.horizon_altitude_deg}° high</span>` : ""}</p>
          <p class="so-feature">${esc(o.feature || "Axis")}</p>${o.claimed_target ? `<p class="small">Claimed: ${esc(o.claimed_target)}</p>` : ""}
          <p class="small">${ref(o.source)}${o.added_by ? ` <span class="muted">Added by ${esc(o.added_by)}.</span>` : ""}</p></li>`).join("")}</ul>` : `<p class="empty">No published orientation on file.</p>`}
      ${d.orientations ? `<h3 style="margin-top:22px">What it faced</h3><div class="decoder-actions" style="margin-top:4px"><label class="small so-tol">Tolerance <select id="so-tol"><option value="0.5">±0.5°</option><option value="1" selected>±1°</option><option value="2">±2°</option></select></label></div><div id="site-orient"><p class="small muted">Computing.</p></div>` : ""}
    </section>`}
    <section class="block wide-block" id="site-physical" hidden></section>
    ${d.claim_ids.length || d.anomaly_ids.length ? `<section class="block"><h2>In the archive</h2><ul class="a-claims">
      ${d.claim_ids.map((c) => `<li><a href="#/claim/${encodeURIComponent(c)}">${esc(claimText(c))}</a></li>`).join("")}
      ${d.anomaly_ids.map((a) => `<li><a href="#/anomalies/${encodeURIComponent(a)}">Anomaly ledger: ${esc(a)}</a></li>`).join("")}</ul></section>` : ""}
    ${pipelineHtml(d)}
    <section class="block"><h2>Where this record comes from</h2><ul class="small site-sources">${(d.sources || []).map((x) => {
      const link = safeUrl(x.url);
      return `<li><strong>${esc(importName(x.origin === "curated" ? "seed:curated.json" : x.origin === "wikidata" ? "Wikidata" : x.origin === "osm" ? "OpenStreetMap" : x.origin === "file" ? `file:${x.name || "a file"}` : x.origin))}</strong>${link ? ` <a href="${esc(link)}" target="_blank" rel="noopener noreferrer">${esc(x.record || "record")}</a>` : x.record ? ` ${esc(x.record)}` : ""}
        <span class="muted">${esc(x.license || "")}${x.first_seen ? `; first seen ${esc(x.first_seen.slice(0, 10))}` : ""}${x.last_seen && x.last_seen !== x.first_seen ? `, last seen ${esc(x.last_seen.slice(0, 10))}` : ""}</span></li>`;
    }).join("")}</ul>${d.coords_from ? `<p class="small muted">Name and position from ${esc({ curated: "the researched list (Wikidata coordinates)", wikidata: "Wikidata", osm: "OpenStreetMap", file: "an imported file", user: "a person's report", skill: "a skill's report" }[d.coords_from] || d.coords_from)}.</p>` : ""}</section>
    ${isPreview() ? needsApp("Adding to this record, and running the seven-phase research pipeline on it,") : addDetailsForm(d)}</div>`);
  $("site-sky")?.addEventListener("click", () => openSiteInSky(d));
  sitePhysical(d);
  if (d.orientations) {
    const run = () => loadOrientation(d, Number($("so-tol").value));
    $("so-tol").addEventListener("change", run);
    run();
  }
  $("sd-go")?.addEventListener("click", () => saveSiteDetails(d.site_id));
  wirePipeline(d);
  $("site-pipe")?.addEventListener("click", () => $("pipeline")?.scrollIntoView({ block: "start", behavior: reduced() ? "auto" : "smooth" }));
}

const PIPE_STATUS = { filed: ["Filed", "var(--g-established)"], in_dossier: ["In a dossier", "var(--g-plausible_contested, var(--gold))"], open: ["Not yet", "var(--g-untestable)"] };
function pipelineHtml(d) {
  const pipe = d.pipeline || [], filed = d.analyses || [];
  if (!pipe.length) return "";
  const skills = [...new Set(pipe.map((p) => p.skill))];
  const titles = Object.fromEntries(pipe.map((p) => [p.skill, p.skill_title]));
  const done = pipe.filter((p) => p.status !== "open").length;
  return `<section class="block wide-block" id="pipeline"><h2>Research pipeline</h2>
    <p class="small muted" style="max-width:76ch">The seven phases of the archaeological-intelligence-orchestrator skill, ${done} of 7 covered so far. Run a phase with its skill in Claude or Gemini: copy the request, and the skill reads this record's <a href="/api/sites/${encodeURIComponent(d.site_id)}/brief.json" target="_blank" rel="noopener">brief</a> and files its findings back here. The app redoes each skill's figures and shows them beside the skill's own. Findings never change a claim's verdict; only evidence does.</p>
    <ol class="pipe">${pipe.map((p, i) => { const [label, col] = PIPE_STATUS[p.status] || [p.status, "var(--ink-soft)"];
      return `<li class="frame"><div class="pipe-head"><span class="pipe-n">${p.n}</span><div class="pipe-t"><strong>${esc(p.title)}</strong><span class="small muted">${esc(p.skill_title)}</span></div><span class="site-status" style="--c:${col}">${label}</span></div>
        ${p.hint ? `<p class="small">${esc(p.hint)}</p>` : ""}
        <div class="pipe-actions"><button class="btn ghost small" data-copy-req="${i}">Copy the request</button>
          ${p.analysis_ids?.length ? `<button class="btn ghost small" data-goto-an="${p.analysis_ids[0]}">See what was filed</button>` : p.dossier_ids?.length ? `<button class="btn ghost small" data-goto-an="${p.dossier_ids[0]}">See the dossier</button>` : ""}</div>
        <details class="small pipe-req"><summary>Show the request</summary><p class="prompt">${esc(p.request)}</p></details></li>`; }).join("")}</ol>
    ${filed.length ? `<h3 style="margin-top:22px">Filed on this record</h3><div class="site-analyses">${filed.map((a) => `<div id="an-${a.id}">${analysisBlock(a)}</div>`).join("")}</div>` : ""}
    ${isPreview() ? "" : `<details class="frame gather pipe-file"><summary>File a skill's output on this record</summary>
      <p class="small muted" style="margin:8px 0 0">Ran a skill where it couldn't reach the app? Paste its whole output, including the JSON block.</p>
      <div class="form-grid">
        <label>Skill<select id="pf-skill">${skills.map((k) => `<option value="${esc(k)}">${esc(titles[k])}</option>`).join("")}</select></label>
        <label>Produced by<input id="pf-by" placeholder="Claude Opus 5.5, Gemini..."></label>
        <label class="wide">The skill's output<textarea id="pf-text" rows="7" spellcheck="false"></textarea></label></div>
      <div class="decoder-actions"><button class="btn solid" id="pf-go">File it</button><span id="pf-status" role="status" class="small"></span></div></details>`}</section>`;
}
function wirePipeline(d) {
  document.querySelectorAll("[data-goto-an]").forEach((b) => b.addEventListener("click", () => {
    const box = document.getElementById(`an-${b.dataset.gotoAn}`);
    box?.querySelector("details")?.setAttribute("open", "");
    box?.scrollIntoView({ block: "start", behavior: reduced() ? "auto" : "smooth" });
  }));
  document.querySelectorAll("[data-copy-req]").forEach((b) => b.addEventListener("click", async () => {
    const p = d.pipeline[Number(b.dataset.copyReq)];
    try { await navigator.clipboard.writeText(p.request); b.textContent = "Copied"; }
    catch (_) { b.closest("li").querySelector("details").open = true; b.textContent = "Select the text below"; }
    setTimeout(() => { b.textContent = "Copy the request"; }, 2500);
  }));
  $("pf-go")?.addEventListener("click", async () => {
    const st = $("pf-status"), text = $("pf-text").value.trim();
    if (text.length < 10) { st.textContent = "Paste the skill's output first."; return; }
    st.textContent = "Filing and checking.";
    try {
      const a = await api("/api/analyses", { method: "POST", body: JSON.stringify({ skill: $("pf-skill").value, site_id: d.site_id, text, produced_by: $("pf-by").value.trim() || null }) });
      await viewSite(d.site_id);
      document.getElementById(`an-${a.id}`)?.querySelector("details")?.setAttribute("open", "");
      document.getElementById(`an-${a.id}`)?.scrollIntoView({ block: "start" });
      document.querySelector(`#an-${a.id} summary`)?.focus({ preventScroll: true });
    } catch (err) { st.innerHTML = `<span class="error">${esc(err.message)}</span>`; }
  });
}

function openSiteInSky(d) {
  const mid = d.mainstream_date && (d.mainstream_date.from_year != null || d.mainstream_date.to_year != null)
    ? Math.round(((d.mainstream_date.from_year ?? d.mainstream_date.to_year) + (d.mainstream_date.to_year ?? d.mainstream_date.from_year)) / 2) : -2559;
  const key = `site:${d.site_id}`;
  if (state.skyInfo) state.skyInfo.sites[key] = { name: d.name, lat: d.lat, lon: d.lon };
  state.skySites = { ...(state.skySites || {}), [key]: { name: d.name, lat: d.lat, lon: d.lon } };
  state.skyForm = { site: key, lat: Math.round(d.lat * 10000) / 10000, year: yearLabel(mid), horizon: 0, refraction: true, catalogue: "" };
  location.hash = "#/sky";
}

async function loadOrientation(d, tol) {
  const box = $("site-orient"), current = latest("orientation");
  box.innerHTML = `<p class="small muted">Computing.</p>`;
  try {
    const r = await api(`/api/sites/${encodeURIComponent(d.site_id)}/orientation?tolerance=${tol}`);
    if (!current()) return;
    const evName = (e) => `${e.body === "Moon" ? "Moon, " : "Sun, "}${e.event}`;
    const cell = (x) => {
      if (x.meridian) {
        const ps = x.pole_star ? `Nearest the pole${x.pole_star.stars_considered ? `, of ${fmtCount(x.pole_star.stars_considered)} stars to magnitude 4` : ""}: <strong>${esc(x.pole_star.name)}</strong>, ${x.pole_star.from_pole_deg.toFixed(2)}° away` : "";
        return `<td><span class="muted">Points along the ${esc(x.meridian)} meridian, where nothing rises or sets.</span></td><td>${ps || `<span class="muted">Stars cross the meridian here; use the sky engine's meridian tools.</span>`}</td>`;
      }
      const sm = x.sun_moon.length ? x.sun_moon.map((e) => `<strong>${esc(evName(e))}</strong> <span class="muted">${e.off_by >= 0 ? "+" : ""}${e.off_by.toFixed(1)}°</span>`).join("<br>")
        : `<span class="muted">None within ±${tol}°${x.nearest ? `; nearest: ${esc(evName(x.nearest))}, ${x.nearest.off_by >= 0 ? "+" : ""}${x.nearest.off_by.toFixed(1)}°` : ""}</span>`;
      const st = x.stars.length ? x.stars.map((s) => `${esc(s.name)} ${esc(s.event)} <span class="muted">${s.off_by >= 0 ? "+" : ""}${s.off_by.toFixed(2)}°</span>`).join("<br>") : `<span class="muted">${x.stars_considered ? `None of the ${fmtCount(x.stars_considered)} stars to magnitude 2` : "No star brighter than magnitude 2"}</span>`;
      return `<td>${sm}</td><td>${st}</td>`;
    };
    const table = (a) => `<div class="table-scroll" tabindex="0" role="group" aria-label="Table; scrolls sideways if it doesn't fit"><table class="matches orient-table"><thead><tr><th>Date</th><th>Sun and Moon</th><th>Bright stars rising or setting there</th></tr></thead><tbody>
      ${a.dates.map((x) => `<tr><td>${esc(x.year_label)}<br><span class="small muted">${esc(x.label)}${x.who ? `, ${esc(x.who)}` : ""}</span>${x.earth_model ? `<br><span class="small muted">Earth models ${esc(earthErrText(x.earth_model))}</span>` : ""}</td>${cell(x)}</tr>`).join("")}</tbody></table></div>`;
    const pairs = [];
    for (let i = 0; i < r.axes.length; i += 2) pairs.push([r.axes[i], r.axes[i + 1]]);
    box.innerHTML = pairs.map(([a, b]) => `<div class="orient-axis"><h4>${esc(a.feature || "Axis")}: ${azText(a.azimuth)}°${a.horizon_deg ? ` <span class="small muted">with hills ${azText(a.horizon_deg)}° high</span>` : ""}</h4>
      ${a.claimed_target ? `<p class="small" style="margin:0 0 6px">Claimed: ${esc(a.claimed_target)}</p>` : ""}${table(a)}
      ${a.horizon_deg && a.chance_sun_moon != null ? `<p class="small">With that horizon, a random axis meets one of these Sun or Moon directions <strong>${Math.round(a.chance_sun_moon * 100)}%</strong> of the time.</p>` : ""}
      ${b ? `<details class="orient-other"><summary class="small">Read the other way, ${azText(b.azimuth)}°${b.dates.some((x) => x.sun_moon.length || x.stars.length) ? " (something lines up)" : ""}</summary>${table(b)}</details>` : ""}</div>`).join("")
      + `<p class="small">${r.chance_sun_moon != null ? `At this latitude${r.axes.some((a) => a.horizon_deg) ? ", with a flat horizon," : ""} a randomly oriented axis, read both ways, comes within ±${tol}° of one of these Sun or Moon directions <strong>${Math.round(r.chance_sun_moon * 100)}%</strong> of the time. ${r.chance_sun_moon > 0.25 ? "So a solar or lunar match on its own says little; the case rests on the monument's design and context." : "So a match is uncommon by chance, provided the axis and the target were chosen before looking."}` : ""}${r.chance_stars != null ? ` It comes within ±${tol}° of a bright star <strong>${Math.round(r.chance_stars * 100)}%</strong> of the time${r.chance_stars > 0.25 ? ", so a star on an axis says little on its own" : ""}.` : ""}</p>
      <ul class="small muted">${r.notes.slice(0, 3).map((n) => `<li>${esc(n)}</li>`).join("")}</ul>`;
  } catch (err) { box.innerHTML = `<p class="error">${esc(err.message)}</p>`; }
}

function addDetailsForm(d) {
  return `<section class="frame stat site-add"><h2>Add to this record</h2>
    <p class="small" style="margin:0">Measurements and datings you add are kept with their source, beside the record's own.</p>
    <div class="form-grid">${d.category === "object" ? "" : `
      <label>Feature<input id="sd-feature" placeholder="Passage axis, entrance, avenue..."></label>
      <label>Azimuth, degrees from true north<input id="sd-az" inputmode="decimal"></label>
      <label>Horizon altitude, degrees<input id="sd-hz" inputmode="decimal" placeholder="0"></label>
      <label>Claimed target<input id="sd-target" placeholder="Midwinter sunrise, Sirius rising..."></label>`}
      <label>Alternative date, from<input id="sd-from" placeholder="10500 BC"></label>
      <label>To<input id="sd-to" placeholder="optional"></label>
      <label>Proposed by<input id="sd-who"></label>
      <label>Basis<input id="sd-basis" placeholder="One line on the argument"></label>
      <label class="wide">Alternative reading: what it is or was for<textarea id="sd-reading" rows="2" placeholder="${d.category === "object" ? "A star map; a battery; a lost-technology part ..." : "What the site was for, by another account"}"></textarea></label>
      <label class="wide">Source link<input id="sd-url" placeholder="https://"></label>
      <label class="wide">Note<textarea id="sd-note" rows="2"></textarea></label>
    </div><div class="decoder-actions"><button class="btn ghost small" id="sd-go">Save</button><span id="sd-status" role="status" class="small"></span></div></section>`;
}
async function saveSiteDetails(id) {
  const st = $("sd-status"), v = (i) => ($(i) ? $(i).value.trim() : "");
  const url = v("sd-url"), source = url ? { url } : null;
  const body = { orientations: [], alternative_dates: [], notes: v("sd-note"), source };
  const odd = ["sd-az", "sd-hz"].find((i) => v(i) && Number.isNaN(readNumber(v(i))));
  if (odd) { fieldError(odd, "sd-status", "Write it as a number of degrees, like 49.9."); return; }
  if (!v("sd-az") && (v("sd-feature") || v("sd-hz") || v("sd-target"))) { fieldError("sd-az", "sd-status", "Add the azimuth these belong to."); return; }
  if (v("sd-to") && !v("sd-from")) { fieldError("sd-from", "sd-status", "Add the date it starts from."); return; }
  if (v("sd-az")) body.orientations.push({ feature: v("sd-feature"), azimuth_deg: readNumber(v("sd-az")), horizon_altitude_deg: v("sd-hz") ? readNumber(v("sd-hz")) : null, claimed_target: v("sd-target"), source });
  if (v("sd-from")) body.alternative_dates.push({ from: v("sd-from"), to: v("sd-to") || null, proposed_by: v("sd-who") || null, basis: v("sd-basis"), source });
  if (v("sd-reading")) body.alternative_readings = [{ summary: v("sd-reading"), proposed_by: v("sd-who") || null, source }];
  if (!body.orientations.length && !body.alternative_dates.length && !body.alternative_readings && !body.notes) { st.innerHTML = `<span class="error">Fill in an azimuth, a date, a reading or a note.</span>`; return; }
  try {
    await api(`/api/sites/${encodeURIComponent(id)}/additions`, { method: "POST", body: JSON.stringify(body) });
    await viewSite(id);
    $("sd-go")?.focus({ preventScroll: true });
    $("sd-status").textContent = "Saved to this record.";
  } catch (err) { st.innerHTML = `<span class="error">${esc(err.message)}</span>`; }
}


/* ======================= Search and subjects ======================= */
const GROUP_ORDER = ["sites", "objects", "claims", "anomalies", "library", "sources", "evidence", "analyses", "lexicon", "subjects"];
const OUTSIDE_LABEL = { papers: "Papers (OpenAlex)", independent: "Independent research (Zenodo)", books: "Books (Open Library)", old_texts: "Old texts (Internet Archive)" };
const subjectHash = (q, qid) => `#/subject/${encodeURIComponent(q)}${qid ? `?qid=${encodeURIComponent(qid)}` : ""}`;

function resultMeta(g, it) {
  const m = it.meta || {}, bits = [];
  if (g === "claims") { if (m.stance && m.stance !== "unclassified") bits.push(m.stance === "alternative" ? "Alternative claim" : m.stance === "orthodox" ? "Mainstream claim" : m.stance); if (m.grade) bits.push(GRADE_NAMES[m.grade] || m.grade); }
  if (g === "anomalies") bits.push(ANOMALY_STATUS[m.status]?.[0] || m.status || "", m.field || "");
  if (g === "sites" || g === "objects") { bits.push(state.siteFacets?.kind_labels?.[m.kind] || (m.kind || "").replace(/_/g, " ")); if (m.country) bits.push(m.country); if (m.held_at) bits.push(`Held at ${m.held_at}`); }
  if (g === "sources") { if (m.year) bits.push(m.year); if (m.layer) bits.push({ advocate: "Advocate source", counter: "Critical source", primary: "Primary source", neutral: "Neutral source" }[m.layer] || m.layer); }
  if (g === "evidence") bits.push({ supports: "Supports", refutes: "Refutes", qualifies: "Qualifies", context: "Context" }[m.stance] || m.stance, m.claim_id);
  if (g === "analyses") bits.push(m.skill);
  if (g === "library") bits.push({ person: "Person", claim: "Claim made by" }[m.what] || LIB_KINDS[m.kind][0], m.who, m.year, LIB_SIDES[m.side]?.[0], LIB_STATUS[m.status]?.[0], m.basis === "record" ? "Not read yet" : "",
    m.confirmed === false ? "Details not confirmed" : "");
  if (g === "subjects") { bits.push(m.watch ? "Watched" : "Not watched"); if (m.new) bits.push(`${m.new} new`); }
  return bits.filter(Boolean).map((b) => `<span>${esc(String(b))}</span>`).join("");
}
function resultItem(g, it) {
  const status = (g === "sites" || g === "objects") && it.meta?.status && (it.meta.curated || it.meta.status !== "recorded") ? siteStatusChip(it.meta.status) : "";
  const href = it.route?.startsWith("#") ? it.route : safeUrl(it.route);
  const ext = href && !href.startsWith("#") ? ` target="_blank" rel="noopener noreferrer"` : "";
  return `<li class="frame"><a href="${esc(href || "#")}"${ext}><span class="sl-name">${esc(it.title)}</span>
    <span class="sl-meta small">${status}${resultMeta(g, it)}</span>${it.snippet && it.snippet !== it.title ? `<span class="small sr-snip">${g === "library" ? { work: "What it says: ", person: "Their view: " }[it.meta.what] || "" : ""}${esc(it.snippet)}</span>` : ""}</a></li>`;
}
function atlasLink(g, total, q) {
  const cat = g === "objects" ? "object" : "site";
  return `<a class="small" href="#/sites" data-atlas-q="${esc(q)}" data-atlas-cat="${cat}">See all ${fmtCount(total)} in the atlas</a>`;
}

async function viewSearch(q) {
  q = (q || "").trim();
  if (!state.siteFacets) { try { state.siteFacets = await api("/api/sites/facets"); } catch (_) { /* labels only */ } }
  paint(`<div class="page search-page">
    <h1 class="title" tabindex="-1" style="margin-top:26px">${q ? `Search: ${esc(q)}` : "Search everything"}</h1>
    <p class="lede">One search across claims, the anomaly ledger, every site and object in the atlas, sources, evidence, ${isPreview() ? "the lexicon, the library of published work, and the stones and places with measurements." : "skill analyses, the lexicon, your saved subjects, the library of published work, and the stones and places with measurements. To pull in Wikipedia, Wikidata, papers, books, old texts and independent research too, research it as a subject."}</p>
    <form class="find-big" id="sr-form" role="search" aria-label="Search the archive and atlas"><label class="visually-hidden" for="sr-q">Search everything</label>
      <input id="sr-q" type="search" value="${esc(q)}" placeholder="Göbekli Tepe, Antikythera, Younger Dryas, Orion, vitrified forts ..." autocomplete="off">
      <button class="btn solid" type="submit">Search</button></form>
    ${q && !isPreview() ? `<p class="decoder-actions"><a class="btn ghost" href="${subjectHash(q)}">Research “${esc(q)}” as a subject, with outside sources</a></p>` : ""}
    <div id="sr-out">${q ? `<p class="muted">Searching.</p>` : ""}</div>
    <section class="block" id="sr-subjects"></section></div>`, q ? null : "#sr-q");
  $("sr-form").addEventListener("submit", (e) => { e.preventDefault(); const v = $("sr-q").value.trim(); if (v) goTo(`#/search/${encodeURIComponent(v)}`); });
  if (!isPreview()) loadSubjectList(q ? "" : "Your subjects");
  if (!q) return;
  try {
    const words = q.toLowerCase().split(/\s+/), quiet = (p) => p.catch(() => null);  // the two lists beside the archive: the page stands without them
    const [r, stones, measured] = await Promise.all([api(`/api/search?q=${encodeURIComponent(q)}&per_group=8`), quiet(api(`/api/materials?limit=8&q=${encodeURIComponent(q.slice(0, 200))}`)), quiet(api("/api/measurements"))]);
    const places = (measured?.places || []).filter((p) => words.every((w) => p.name.toLowerCase().includes(w)));
    const more = [["Stones and metals", stones?.total || 0, (stones?.items || []).map((m) => ({ title: m.name, route: `#/measurements/stone/${encodeURIComponent(m.id)}`, snippet: m.sites ? `Used at ${m.sites} place${m.sites === 1 ? "" : "s"} on file` : "" }))],
      ["Places with measurements", places.length, places.slice(0, 8).map((p) => ({ title: p.name, route: `#/measurements/place/${encodeURIComponent(p.id)}`, snippet: "Sound, stone, wear or precision, part by part" }))]].filter(([, n]) => n);
    const groups = GROUP_ORDER.map((t) => r.groups.find((g) => g.type === t)).filter(Boolean), total = r.total + more.reduce((a, [, n]) => a + n, 0);
    $("sr-out").innerHTML = groups.length || more.length ? `<p class="small muted" role="status">${fmtCount(total)} matching record${total === 1 ? "" : "s"}.</p>
      <div class="search-groups">${groups.map((g) => `<section class="search-group"><h2 class="section-title">${esc(g.label)} <span class="muted small">${fmtCount(g.total)}</span></h2>
        <ul class="site-list">${g.items.map((it) => resultItem(g.type, it)).join("")}</ul>
        ${(g.type === "sites" || g.type === "objects") && g.total > g.items.length ? atlasLink(g.type, g.total, q) : g.type === "library" && g.total > g.items.length ? `<a class="small" href="#/library/find/${encodeURIComponent(q)}">Search the library for this</a>` : g.total > g.items.length ? `<p class="small muted">Showing the best ${g.items.length}.</p>` : ""}</section>`).join("")}${more.map(([label, n, items]) => `<section class="search-group"><h2 class="section-title">${label} <span class="muted small">${fmtCount(n)}</span></h2>
        <ul class="site-list">${items.map((it) => resultItem("measured", it)).join("")}</ul>${n > items.length ? `<p class="small muted">Showing the first ${items.length}.</p>` : ""}</section>`).join("")}</div>`
      : `<p class="empty" role="status">Nothing in the archive or the atlas matches “${esc(q)}”. Every word has to match; try fewer words${isPreview() ? "" : ", or research it as a subject to see what outside sources hold"}.</p>`;
  } catch (err) { $("sr-out").innerHTML = `<p class="error">${esc(err.message)}</p>`; }
}

async function loadSubjectList(heading) {
  const box = $("sr-subjects");
  if (!box) return;
  try {
    const r = await api("/api/subjects");
    if (!r.subjects.length) { box.innerHTML = heading ? `<h2 class="section-title">${esc(heading)}</h2><p class="empty">No saved subjects yet. Research a place or topic and save it; watched subjects are re-checked ${r.check_every_days ? `every ${r.check_every_days} days` : "when you ask"} for new papers, books, deposits and atlas records.</p>` : ""; return; }
    box.innerHTML = `<h2 class="section-title">${esc(heading || "Your subjects")}</h2><ul class="site-list subject-list">${r.subjects.map((x) => `<li class="frame"><a href="${subjectHash(x.query, x.qid)}">
      <span class="sl-name">${esc(x.title)}</span><span class="sl-meta small"><span>${x.watch ? "Watched" : "Not watched"}</span>${x.checked_at ? `<span>Checked ${esc(x.checked_at.slice(0, 10))}</span>` : ""}</span>
      ${x.new_count ? `<span class="sl-tags"><span class="site-status" style="--c:var(--focus)">${x.new_count} new</span></span>` : ""}</a></li>`).join("")}</ul>`;
  } catch (_) { box.innerHTML = ""; }
}

async function viewSubject(arg) {
  const [rawQ, rawQid] = String(arg || "").split("?qid=");
  const q = (rawQ || "").trim(), qidIn = /^Q\d+$/.test(rawQid || "") ? rawQid : null;
  if (!q) return viewSearch("");
  if (!state.siteFacets) { try { state.siteFacets = await api("/api/sites/facets"); } catch (_) { /* labels only */ } }
  paint(`<div class="page subject-page">
    <p class="small" style="margin:26px 0 0"><a href="#/search/${encodeURIComponent(q)}">Search results for “${esc(q)}”</a></p>
    <h1 class="title" tabindex="-1" style="margin-top:6px" id="sj-title">${esc(q)}</h1>
    <p class="small muted" id="sj-desc"></p>
    <div class="decoder-actions" id="sj-actions"></div>
    <div id="sj-new"></div>
    <section class="block wide-block"><h2 class="section-title">In the atlas</h2><div id="sj-atlas"><p class="muted small">Looking.</p></div></section>
    <div class="subject-cols">
      <section><h2 class="section-title">In the archive</h2><div id="sj-local"><p class="muted small">Looking.</p></div></section>
      <section><h2 class="section-title">Outside sources</h2><div id="sj-outside">${isPreview() ? needsApp("Gathering what Wikipedia, Wikidata, OpenAlex, Open Library, the Internet Archive and Zenodo hold") : `<p class="muted small">Asking Wikipedia, Wikidata, OpenAlex, Open Library, the Internet Archive and Zenodo. This takes a few seconds.</p>`}</div></section>
    </div></div>`);
  const ctx = { q, qid: qidIn, subject: null, outside: null };
  const local = api(`/api/search?q=${encodeURIComponent(q)}&per_group=6`).catch((e) => ({ error: e.message, groups: [] }));
  const saved = api(`/api/subjects/find?q=${encodeURIComponent(q)}${qidIn ? `&qid=${qidIn}` : ""}`).catch(() => ({ subject: null }));
  const [lr, sv] = await Promise.all([local, saved]);
  ctx.subject = sv.subject;
  ctx.qid = ctx.qid || ctx.subject?.qid || null;
  drawSubjectActions(ctx);
  const atlas = ["sites", "objects"].map((t) => lr.groups.find((g) => g.type === t)).filter(Boolean);
  $("sj-atlas").innerHTML = lr.error ? `<p class="error">${esc(lr.error)}</p>` : atlas.length ? atlas.map((g) => `<h3 class="sj-h3">${esc(g.label)} <span class="muted small">${fmtCount(g.total)}</span></h3>
      <ul class="site-list sj-atlas-list">${g.items.map((it) => resultItem(g.type, it)).join("")}</ul>${g.total > g.items.length ? atlasLink(g.type, g.total, q) : ""}`).join("")
    : `<p class="empty">No site or object in the atlas matches.${isPreview() ? "" : " If this is a place or find that should be there, add it on the Atlas page."}</p>`;
  const rest = GROUP_ORDER.filter((t) => !["sites", "objects", "subjects"].includes(t)).map((t) => lr.groups.find((g) => g.type === t)).filter(Boolean);
  $("sj-local").innerHTML = lr.error ? `<p class="error">${esc(lr.error)}</p>` : rest.length ? rest.map((g) => `<h3 class="sj-h3">${esc(g.label)} <span class="muted small">${fmtCount(g.total)}</span></h3>
      <ul class="site-list">${g.items.map((it) => resultItem(g.type, it)).join("")}</ul>`).join("")
    : `<p class="empty">Nothing in the archive yet.${isPreview() ? "" : " Decode a text or add a claim about it to start."}</p>`;
  if (!isPreview()) loadOutside(ctx, false).then(() => { setTitle(); });
}

function drawSubjectActions(ctx) {
  const box = $("sj-actions"), sub = ctx.subject, draft = $("sj-notes")?.value;
  if (!box) return;
  if (isPreview()) { box.innerHTML = sub ? `<span class="site-tag">Saved subject</span>` : ""; drawNewBanner(ctx); return; }
  box.innerHTML = sub
    ? `<label class="check small"><input type="checkbox" id="sj-watch" ${sub.watch ? "checked" : ""}> Watch for new material</label>
       <button class="btn ghost small" id="sj-check">Check for new material now</button>
       <button class="btn ghost small" id="sj-del">Remove from saved subjects</button>
       <span class="small muted" id="sj-status" role="status">${sub.checked_at ? `Last checked ${esc(sub.checked_at.slice(0, 10))}.` : ""}</span>
       <label class="wide sj-notes">Your notes<textarea id="sj-notes" rows="3" placeholder="Leads, questions, what to look at next">${esc(draft ?? sub.notes ?? "")}</textarea></label>
       <button class="btn ghost small" id="sj-save-notes">Save notes</button>`
    : `<button class="btn solid" id="sj-save">Save this subject and watch it</button><span class="small muted" id="sj-status" role="status">Saved subjects are re-checked for new papers, books, deposits and atlas records.</span>`;
  const st = (t, err) => { const el = $("sj-status"); if (el) el.innerHTML = err ? `<span class="error">${esc(t)}</span>` : esc(t); };
  $("sj-save")?.addEventListener("click", async () => {
    st("Saving.");
    try { ctx.subject = await api("/api/subjects", { method: "POST", body: JSON.stringify({ query: ctx.q, qid: ctx.qid, title: ctx.outside?.wikipedia?.title || null }) }); drawSubjectActions(ctx); drawOutside(ctx); $("sj-watch")?.focus(); st("Saved. It will be watched for new material."); }
    catch (err) { st(err.message, true); }
  });
  $("sj-watch")?.addEventListener("change", async (e) => {
    try { ctx.subject = await api(`/api/subjects/${encodeURIComponent(sub.subject_id)}`, { method: "PATCH", body: JSON.stringify({ watch: e.target.checked }) }); st(e.target.checked ? "Watching." : "Not watching."); }
    catch (err) { st(err.message, true); }
  });
  $("sj-save-notes")?.addEventListener("click", async () => {
    try { ctx.subject = await api(`/api/subjects/${encodeURIComponent(sub.subject_id)}`, { method: "PATCH", body: JSON.stringify({ notes: $("sj-notes").value }) }); st("Notes saved."); }
    catch (err) { st(err.message, true); }
  });
  $("sj-check")?.addEventListener("click", async () => {
    st("Checking every source again.");
    try { ctx.subject = await api(`/api/subjects/${encodeURIComponent(sub.subject_id)}/check`, { method: "POST" }); await loadOutside(ctx, false); drawSubjectActions(ctx); st(ctx.subject.new_count ? `${ctx.subject.new_count} new since the last check.` : "Nothing new since the last check."); }
    catch (err) { st(err.message, true); }
  });
  $("sj-del")?.addEventListener("click", async () => {
    if (!confirm(`Remove “${ctx.q}” from your saved subjects?${sub.notes || $("sj-notes").value.trim() ? " Your notes on it will be deleted too." : ""}`)) return;
    try { await api(`/api/subjects/${encodeURIComponent(sub.subject_id)}`, { method: "DELETE" }); ctx.subject = null; drawSubjectActions(ctx); drawOutside(ctx); $("sj-save")?.focus(); st("Removed from your saved subjects."); }
    catch (err) { st(err.message, true); }
  });
  drawNewBanner(ctx);
}

function drawNewBanner(ctx) {
  const box = $("sj-new"), sub = ctx.subject;
  if (!box) return;
  const sites = sub?.snapshot?.new_sites || [];
  if (!sub?.new_count) { box.innerHTML = ""; return; }
  box.innerHTML = `<p class="flag">${sub.new_count} new since ${sub.snapshot?.previous_check ? esc(sub.snapshot.previous_check.slice(0, 10)) : "it was saved"}, marked New below.${sites.length ? ` New in the atlas: ${sites.slice(0, 6).map((x) => `<a href="#/sites/${encodeURIComponent(x.site_id)}">${esc(x.name || x.site_id)}</a>`).join(", ")}.` : ""}</p>`;
}

async function loadOutside(ctx, fresh) {
  const box = $("sj-outside"), current = latest("outside");
  try {
    const found = await api(`/api/subject/outside?q=${encodeURIComponent(ctx.q)}${ctx.qid ? `&qid=${encodeURIComponent(ctx.qid)}` : ""}${fresh ? "&fresh=true" : ""}`);
    if (!current()) return;
    ctx.outside = found;
    drawOutside(ctx);
  } catch (err) { if (current()) box.innerHTML = `<p class="error">${esc(err.message)}</p>`; }
}

function drawOutside(ctx) {
  const o = ctx.outside, box = $("sj-outside");
  if (!o || !box) return;
  const isNew = new Set(ctx.subject?.new_items || []);
  const key = (kind, it) => `${kind}:${it.id || it.doi || it.url || it.title}`;
  const newTag = (kind, it) => (isNew.has(key(kind, it)) ? `<span class="site-status" style="--c:var(--focus)">New</span> ` : "");
  const link = (u, t) => { const h = safeUrl(u); return h ? `<a href="${esc(h)}" target="_blank" rel="noopener noreferrer">${esc(t)}</a>` : esc(t); };
  const err = (k) => (o.errors?.[k] ? `<p class="small muted">${esc(o.sources?.[k] || k)}: ${esc(o.errors[k])}</p>` : "");
  const wp = o.wikipedia, wd = o.wikidata;
  if (wp?.title && $("sj-title")) { $("sj-title").textContent = wp.title; $("sj-desc").textContent = wp.description || ""; }
  else if (wd?.label && $("sj-title")) { $("sj-title").textContent = wd.label; $("sj-desc").textContent = wd.description || ""; }
  if (!ctx.qid && (wp?.wikidata || wd?.qid)) ctx.qid = wp?.wikidata || wd?.qid;
  const lists = ["papers", "independent", "books", "old_texts"].map((k) => {
    const items = o[k] || [];
    const row = (it) => {
      const who = (it.authors || it.creators || (it.creator ? [it.creator] : [])).slice(0, 3).join(", ");
      const when = it.year || (it.date || "").slice(0, 10);
      const extra = k === "papers" ? [it.venue, it.cited_by_count ? `cited ${fmtCount(it.cited_by_count)} times` : "", it.recent ? "recent" : "", it.is_retracted ? "RETRACTED" : ""]
        : k === "books" ? [it.editions > 1 ? `${it.editions} editions` : "", it.readable ? "readable online" : ""]
        : k === "old_texts" ? [it.downloads ? `${fmtCount(it.downloads)} downloads` : ""] : [it.type];
      return `<li>${newTag(k, it)}${link(it.url || (it.doi ? `https://doi.org/${it.doi}` : ""), it.title)}<br><span class="muted small">${esc([who, when, ...extra].filter(Boolean).join(" · "))}</span></li>`;
    };
    return `<section class="sj-outside-group"><h3 class="sj-h3">${esc(OUTSIDE_LABEL[k])}</h3>${items.length ? `<ul class="sj-items">${items.slice(0, 10).map(row).join("")}</ul>` : o.errors?.[k] ? "" : `<p class="empty small">Nothing found.</p>`}${err(k)}</section>`;
  }).join("");
  const facts = (wd?.facts || []).slice(0, 14);
  box.innerHTML = `${wp ? `<div class="frame sj-wiki">${wp.thumbnail && safeUrl(wp.thumbnail) ? `<img src="${esc(safeUrl(wp.thumbnail))}" alt="" loading="lazy">` : ""}<p>${esc(wp.extract || "")}</p><p class="small">${link(wp.url, "Read on Wikipedia")}. <span class="muted">Text: Wikipedia contributors, <a href="https://creativecommons.org/licenses/by-sa/4.0/" target="_blank" rel="noopener noreferrer">CC BY-SA 4.0</a>.${wp.thumbnail && wikiFilePage(wp.thumbnail) ? ` Photo: ${link(wikiFilePage(wp.thumbnail), "author and licence")}.` : ""}</span>${wp.others?.length ? ` <span class="muted">Other articles: ${wp.others.map((t) => esc(t)).join("; ")}</span>` : ""}</p></div>` : err("wikipedia")}
    ${facts.length ? `<div class="frame sj-facts"><h3 class="sj-h3">Wikidata ${wd.qid ? link(`https://www.wikidata.org/wiki/${wd.qid}`, wd.qid) : ""}</h3><dl>${facts.map((f) => `<div><dt>${esc(f.property)}</dt><dd>${esc((f.values || []).slice(0, 4).join("; "))}</dd></div>`).join("")}</dl></div>` : err("wikidata")}
    ${lists}
    <p class="small muted">Outside results are fetched live and kept for six hours. <button class="btn ghost small" id="sj-fresh">Fetch again now</button></p>`;
  $("sj-fresh")?.addEventListener("click", () => { box.innerHTML = `<p class="muted small">Fetching again.</p>`; loadOutside(ctx, true); });
}

document.addEventListener("click", (e) => {
  const a = e.target.closest("[data-atlas-q]");
  if (!a) return;
  state.siteFilters = { category: a.dataset.atlasCat, q: a.dataset.atlasQ, kind: "", country: "", status: "", curated: false, oriented: false, megalithic: false, new_days: "" };
});

/* ======================= Router ======================= */
function setNav(view) {
  document.querySelectorAll(".nav a").forEach((a) => {
    if (a.dataset.nav === view) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  });
  const nav = document.querySelector(".nav"), cur = nav.querySelector("[aria-current]");
  if (cur) { const n = nav.getBoundingClientRect(), c = cur.getBoundingClientRect(); nav.scrollLeft += c.left + c.width / 2 - (n.left + n.width / 2); }
}
async function show(route) {
  window.TDConstellation?.destroy();
  try {
    if (route.view === "home") await viewHome();
    else if (route.view === "dashboard") await viewDashboard();
    else if (route.view === "claims" || route.view === "decode") await viewClaims(route.id, { openDecoder: route.view === "decode" });
    else if (route.view === "lexicon") await viewLexicon();
    else if (route.view === "coincidence") await viewCoincidence();
    else if (route.view === "anomalies") await viewAnomalies(route.id);
    else if (route.view === "sky") await viewSky();
    else if (route.view === "sites") await viewSites(route.id);
    else if (route.view === "constellation") await viewConstellation(route.id);
    else if (route.view === "skills") await viewSkills();
    else if (route.view === "models") await viewModels();
    else if (route.view === "search") await viewSearch(route.id);
    else if (route.view === "subject") await viewSubject(route.id);
    else if (route.view === "library") await viewLibrary(route.id);
    else if (route.view === "measurements") await viewMeasurements(route.id);
  } catch (err) {
    paint(`<div class="page"><h1 class="title" tabindex="-1" style="margin-top:26px">Can't load this page</h1><p class="error">${esc(err.message)}</p>
      ${isPreview() ? "" : `<p class="muted">If the backend isn't running, start it from backend/ with: uvicorn app.main:create_app --factory --port 8765</p>`}</div>`);
  }
}
// Each history entry gets a number, so going back can return to where that page was scrolled.
const places = new Map();
let entry = 0;
history.scrollRestoration = "manual";
function visit() {
  places.set(entry, scrollY);
  const known = history.state?.td;
  entry = known ?? performance.now();
  if (known == null) try { history.replaceState({ ...history.state, td: entry }, ""); } catch (_) { /* a sandboxed page may not keep it */ }
  state.scrollBack = places.get(entry) || 0;
}
// Asking for the page you're on loads it again, so a search that failed can be retried.
function goTo(hash) { const at = parseRoute(location.hash), to = parseRoute(hash); if (at.view === to.view && at.id === to.id) render(); else location.hash = hash; }
async function render() {
  navSeq++;
  visit();
  const nav = navSeq, route = parseRoute(location.hash);
  const navView = route.view === "decode" ? "claims" : route.view === "subject" ? "search" : route.view;
  setNav(navView);
  $("tip").hidden = true;
  stopCoincidence();
  state.cameFrom = document.activeElement;
  if (route.view === "claims" && state.view === "claims" && route.id && state.painted !== undefined && $("detail")) {
    state.painted = nav;
    await selectClaim(route.id);
    land("#claim-heading");
    const top = matchMedia("(max-width: 820px)").matches ? $("detail") : $("view");
    if (state.scrollBack) scrollTo(0, state.scrollBack); else top.scrollIntoView({ block: "start" });
    return;
  }
  state.view = navView;
  document.title = pageTitle(PAGE_NAMES[route.view]);
  const v = $("view");
  v.inert = true;
  v.setAttribute("aria-busy", "true");
  whenSlow(() => {
    if (state.painted === nav) return;
    v.innerHTML = `<div class="page"><h1 class="title" style="margin-top:26px">${esc(PAGE_NAMES[route.view] || "Truth-Decoder")}</h1><p class="muted">Loading.</p></div>`;
    $("route-status").textContent = "Loading.";
  });
  await show(route);
  // Lists that arrived after the first drawing make the page tall enough to go back to where it was.
  if (nav === navSeq && state.scrollBack && scrollY < state.scrollBack) scrollTo(0, state.scrollBack);
}

function setModeLine() {
  const m = state.health?.models || {};
  const el = $("mode");
  el.classList.remove("offline");
  if (state.health?.mode === "preview") el.textContent = `View-only copy, made ${new Date(`${state.health.built}T12:00`).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" })}. Verdicts were graded by hand.`;
  else if (state.health?.mode === "fake") { el.textContent = "Offline test mode. Re-run verdicts are a heuristic, not model judgements."; el.classList.add("offline"); }
  else el.textContent = state.health?.jury
    ? `Jury of ${state.health.jury} judges. Advocate: ${fmtModel(m.advocate)}. Critic: ${fmtModel(m.critic)}.`
    : `Judge: ${fmtModel(m.judge)}. Advocate: ${fmtModel(m.advocate)}. Critic: ${fmtModel(m.critic)}.`;
}

document.addEventListener("click", async (e) => {
  const skyBtn = e.target.closest("[data-sky-open]");
  if (skyBtn) {
    const lat = Number(skyBtn.dataset.lat);
    const site = Object.entries(state.skyInfo?.sites || { giza: { lat: 29.9792 } }).find(([, v]) => Math.abs(v.lat - lat) < 0.01)?.[0] || "custom";
    state.skyForm = { site, lat, year: "2560 BC", horizon: 0, refraction: true };
    state.skyWhen = { star: skyBtn.dataset.star, quantity: skyBtn.dataset.q, side: skyBtn.dataset.side, target: Number(skyBtn.dataset.value), from: "13000 BC", to: "AD 2000" };
    location.hash = "#/sky";
    return;
  }
  const del = e.target.closest("[data-del-analysis]");
  if (del) {
    if (!confirm("Remove this analysis? The claim and its verdict aren't affected.")) return;
    try {
      await api(`/api/analyses/${del.dataset.delAnalysis}`, { method: "DELETE" });
      if (parseRoute().view === "sites" && state.site) await viewSite(state.site.site_id); else await selectClaim(state.selected);
      (heading() || $("view")).focus({ preventScroll: true });
    } catch (err) { alert(err.message); }
    return;
  }
  const link = e.target.closest(".claim-link");
  if (link) { location.hash = `#/claim/${encodeURIComponent(link.dataset.id)}`; return; }
  const assessBtn = e.target.closest("[data-assess]");
  if (assessBtn) { assessCandidate(Number(assessBtn.dataset.assess)); return; }
  const addBtn = e.target.closest("[data-add]");
  if (addBtn) { addCandidate(Number(addBtn.dataset.add)); return; }
  const citingBtn = e.target.closest("[data-citing]");
  if (citingBtn) {
    $("gather")?.setAttribute("open", "");
    $("gather")?.scrollIntoView({ behavior: reduced() ? "auto" : "smooth", block: "start" });
    runFinder(`/api/sources/${encodeURIComponent(citingBtn.dataset.citing)}/citing?claim_id=${encodeURIComponent(state.selected)}`, "GET",
      "Finding papers that cite this source, with the sentences they cite it in.", "Papers citing this source, with the sentences that cite it.");
    return;
  }
  const cite = e.target.closest("[data-cite]");
  if (cite) {
    const el = document.getElementById(`ev-${cite.dataset.cite}`);
    if (el) {
      document.querySelectorAll(".evidence li.highlight").forEach((x) => x.classList.remove("highlight"));
      el.classList.add("highlight");
      el.scrollIntoView({ behavior: reduced() ? "auto" : "smooth", block: "center" });
    }
  }
});
addEventListener("hashchange", render);
addEventListener("keydown", (e) => { if (e.key === "Escape") $("tip").hidden = true; });
document.querySelector(".skip").addEventListener("click", (e) => { e.preventDefault(); $("view").focus(); $("view").scrollIntoView(); });
onScheme(() => { if ($("site-map")) drawSiteMap(); });
function setMotion(off) {
  if (off) document.documentElement.dataset.motion = "off"; else delete document.documentElement.dataset.motion;
  $("motion").setAttribute("aria-pressed", String(off));
  try { localStorage.setItem("td-motion", off ? "off" : "on"); } catch (_) { /* private mode */ }
  document.dispatchEvent(new Event("visibilitychange"));
}
$("motion").addEventListener("click", () => setMotion(document.documentElement.dataset.motion !== "off"));
try { if (localStorage.getItem("td-motion") === "off") setMotion(true); } catch (_) { /* private mode */ }
$("find")?.addEventListener("submit", (e) => {
  e.preventDefault();
  const v = $("find-q").value.trim();
  goTo(v ? `#/search/${encodeURIComponent(v)}` : "#/search");
  $("find-q").value = "";
});

async function loadHealth() {
  try {
    state.health = await api("/api/health", {}, () => true);
    state.healthLost = false;
    setModeLine();
  } catch (_) {
    state.healthLost = true;
    $("mode").textContent = "The backend isn't responding.";
  }
}

// The web fonts wait their turn: index.html loads them as a print sheet, and they're switched on once they've arrived.
const fonts = $("fonts"), useFonts = () => { fonts.media = "all"; };
if (fonts?.sheet) useFonts(); else fonts?.addEventListener("load", useFonts);

(async function init() {
  startSky();
  await loadHealth();
  await render();
})();
