/* Ask the view-only copy and the running app the same random questions and compare the answers.
     node tools/web_view_check.js <copy folder> <app address> [how many] [seed]
   tools/build_web_view.py runs this after a build. It ends with an error if any answer differs. */
const fs = require("fs"), path = require("path"), assert = require("assert");
const view = require("../frontend/webview.js");

const [dir, base, many = "200", seed = "1"] = process.argv.slice(2);
const json = (name) => JSON.parse(fs.readFileSync(path.join(dir, "data", `${name}.json`), "utf8"));
const about = JSON.parse(fs.readFileSync(path.join(dir, "index.html"), "utf8").match(/id="web-view-about">(.*?)<\/script>/s)[1]);
view.use(about, async (name) => json(name));

let s = Number(seed) % 2147483647 || 1;
const rnd = () => (s = (s * 48271) % 2147483647) / 2147483647;
const pick = (a) => a[Math.floor(rnd() * a.length)], maybe = (p) => rnd() < p;

// Left out of the copy on purpose, because no page shows them.
const UNUSED = { sites: ["origins", "first_seen"], site: ["origins", "first_seen", "updated_at", "created_by", "pipeline"], sky: ["ra", "distance_pc_then", "designation", "vmag_range", "notes", "earth_model"] };
const without = (x, keys) => (Array.isArray(x) ? x.map((y) => without(y, keys)) : x && typeof x === "object" ? Object.fromEntries(Object.entries(x).filter(([k]) => !keys.includes(k)).map(([k, v]) => [k, without(v, keys)])) : x === 0 ? 0 : x);  // -0 is 0
const byId = (p) => p.id.map((id, i) => [id, p.name[i], p.lat[i], p.lon[i], p.kinds[p.k[i]], p.f[i]]).sort((a, b) => (a[0] < b[0] ? -1 : 1));  // the app promises no order for the points

(async () => {
  const { list, labels } = await view.atlas(), lib = json("library"), words = json("search"), facets = json("sites-facets");
  const names = [...list.map((x) => x.name).filter(Boolean)], notes = [...lib.works.map((w) => w.title), ...lib.claims.map((c) => c.text), ...words.claims.map((c) => c.text), ...words.evidence.map((e) => e.text), ...words.sources.map((e) => e.title), ...words.anomalies.map((e) => e.title)];
  const word = (from = pick(maybe(0.5) ? names : notes)) => {
    let w = pick(from.split(/\s+/)) || "stone";
    if (maybe(0.25)) w = w.slice(0, 3 + Math.floor(rnd() * 4));
    if (maybe(0.15)) w = w.toUpperCase();
    if (maybe(0.05)) w += pick(["!", " -", "%", "_", "'s", " ?"]);
    return w;
  };
  const ask = () => { const r = rnd(); return r < 0.5 ? word() : r < 0.75 ? ((t) => `${word(t)} ${word(t)}`)(pick(maybe(0.5) ? names : notes)) : r < 0.8 ? `${word()} ${word()}` : r < 0.9 ? pick(maybe(0.5) ? names : notes) : pick(["pyramid", "sphinx", "Göbekli Tepe", "stone vessels", "nuraghe", "dolmen", "Orion", "Egypt", "1991", "Q39671", "...", "10.1016", "schoch", "müller"]); };
  const q = (o) => new URLSearchParams(Object.entries(o).filter(([, v]) => v !== undefined && v !== "")).toString();
  const filters = () => ({ category: pick(["site", "site", "object", undefined]), q: maybe(0.45) ? ask().slice(0, 200) : undefined, kind: maybe(0.3) ? pick(Object.keys(facets.kinds)) : undefined, country: maybe(0.3) ? pick(facets.countries).name : undefined,
    status: maybe(0.2) ? pick(Object.keys(facets.statuses)) : undefined, curated: maybe(0.15) ? "true" : undefined, megalithic: maybe(0.5) ? "true" : undefined, oriented: maybe(0.1) ? "true" : undefined,
    date_from: maybe(0.1) ? Math.round(rnd() * -6000) : undefined, date_to: maybe(0.1) ? Math.round(rnd() * 2000 - 3000) : undefined });
  const libFilters = () => ({ q: maybe(0.6) ? ask().slice(0, 200) : undefined, person: maybe(0.2) ? pick(lib.people).id : undefined, side: maybe(0.3) ? pick(["alternative", "mainstream", "neutral"]) : undefined, kind: maybe(0.2) ? pick(["paper", "book", "article", "video"]) : undefined,
    claim: maybe(0.25) ? (maybe(0.5) ? pick(lib.claims).id : `${pick(words.claims).id},${pick(words.claims).id}`) : undefined, limit: pick([5, 10, 30]), offset: pick([0, 0, 0, 30]) });
  const facing = fs.readdirSync(path.join(dir, "data", "facing")).map((f) => f.replace(".json", ""));
  const KINDS = {
    search: [70, () => [`/api/search?${q({ q: ask().slice(0, 200), per_group: pick([6, 8]) })}`]],
    "atlas lists": [35, () => [`/api/sites?${q({ ...filters(), limit: pick([12, 25]), offset: pick([0, 0, 25, 100]) })}`, UNUSED.sites]],
    "atlas map": [10, () => [`/api/sites/points?${q(filters())}`]],
    records: [20, () => [`/api/sites/${pick(maybe(0.4) ? list.slice(0, 203) : list).id}`, UNUSED.site]],
    "what it faced": [5, () => [`/api/sites/${pick(facing)}/orientation?tolerance=${pick(["0.5", "1", "2"])}`]],
    library: [20, () => [`/api/library?${q(libFilters())}`]],
    "library claims": [7, () => [`/api/library/claims?${q({ q: maybe(0.6) ? ask().slice(0, 200) : maybe(0.3) ? pick(lib.claims).id : undefined, person: maybe(0.3) ? pick(lib.people).id : undefined })}`]],
    "library people": [8, () => [maybe(0.5) ? `/api/library/people/${pick(lib.people).id}` : `/api/library/people?${q({ q: ask().slice(0, 200), limit: 30 })}`]],
    sky: [15, () => ["/api/sky/compute", UNUSED.sky, { lat: Math.round((rnd() * 178 - 89) * 1e4) / 1e4, year: pick(about.sky_dates), horizon_alt: pick([0, 0, 1.5, 3]), refraction: maybe(0.8), limit: 250 }]],
    "whole pages": [10, () => { const [a, n] = pick(Object.entries(about.kept).filter(([, x]) => x)); return [`/api/${a}/${encodeURIComponent(pick(Object.keys(json(`${a}/${Math.floor(rnd() * n)}`))))}`]; }],
  };
  const total = Object.values(KINDS).reduce((n, [w]) => n + w, 0), plan = Object.entries(KINDS).flatMap(([k, [w, make]]) => Array.from({ length: Math.max(1, Math.round((w / total) * Number(many))) }, () => [k, make]));
  const right = {}, wrong = [];
  let nothing = 0;
  for (const [kind, make] of plan) {
    const [url, unused = [], body] = make(), options = body && { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
    const res = await fetch(base + url, options), theirs = await res.json(), r = await view.ask(url, options), ours = await r.json();
    const tidy = (x) => without(kind === "atlas map" && x.id ? byId(x) : x, unused);
    right[kind] ??= [0, 0];
    right[kind][1]++;
    if (res.ok && (theirs.total === 0 || theirs.id?.length === 0)) nothing++;
    try { assert.strictEqual(r.status, res.status); assert.deepStrictEqual(JSON.parse(JSON.stringify(tidy(ours))), tidy(theirs)); right[kind][0]++; }
    catch (e) { wrong.push(`${url} ${body ? JSON.stringify(body) : ""}\n${e.message.split("\n").slice(0, 24).join("\n")}`); }
  }
  console.log(`Compared ${plan.length} random questions (seed ${seed}; ${nothing} had no match in either): ${plan.length - wrong.length} the same. ${Object.entries(right).map(([k, [a, b]]) => `${k} ${a}/${b}`).join(", ")}.`);
  for (const w of wrong.slice(0, 8)) console.log(`\nDIFFERENT: ${w}`);
  process.exit(wrong.length ? 1 : 0);
})();
