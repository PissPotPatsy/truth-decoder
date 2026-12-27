/* The view-only copy: the app's own pages, answered from files instead of a server.
   tools/build_web_view.py makes the files (data/*.json) and puts this script just before app.js; the app itself never loads it.
   Three parts: plain addresses for a host that keeps only letters, digits and hyphens after the #; the answers to the API
   calls the pages make (atlas, library, search, sky and what was captured whole); and one refusal for everything that needs
   the app. The answers follow backend/app/{sites,library,search,sky}.py: change one, change the other.
   tools/web_view_check.js asks both the same questions and compares. */
(function (root) {
  const inPage = typeof document !== "undefined";
  const ABOUT = inPage ? JSON.parse(document.getElementById("web-view-about").textContent) : {};

  /* ---------- Addresses ----------
     "#/claim/CLM-KYB-001" is "#claim-CLM-KYB-001" here. Any other character is written as --hex- (its UTF-8 bytes). */
  const HEADS = ["library/person", "library/people", "library/work", "library/claims", "library/find", "library/about", "claim", "claims", "dashboard", "anomalies",
    "sky", "sites", "constellation", "coincidence", "lexicon", "skills", "models", "decode", "search", "subject", "library", "measurements"];
  const headSlug = (h) => h.replace("/", "-");
  const toHex = (s) => Array.from(new TextEncoder().encode(s), (b) => b.toString(16).padStart(2, "0")).join("");
  const fromHex = (h) => new TextDecoder().decode(Uint8Array.from(h.match(/../g), (b) => parseInt(b, 16)));
  const wrap = (s) => s.replace(/-(?=-)|[^A-Za-z0-9-]+/g, (m) => `--${toHex(m)}-`);
  const unwrap = (s) => s.replace(/--((?:[0-9a-f]{2})+)-/g, (_, h) => fromHex(h));
  const decoded = (s) => { try { return decodeURIComponent(s); } catch (_) { return s; } };

  function slugOf(hash) {  // "#/library/person/graham-hancock" -> "library-person-graham-hancock"
    const path = decoded(String(hash).replace(/^#\/?/, ""));
    if (!path) return "home";
    const head = HEADS.find((h) => path === h || path.startsWith(`${h}/`));
    return !head ? wrap(path) : path === head ? headSlug(head) : `${headSlug(head)}-${wrap(path.slice(head.length + 1))}`;
  }
  function routeOf(hash) {  // and back; an address already in the app's own form is left as it is
    const slug = String(hash || "").replace(/^#/, "");
    if (!slug || slug.startsWith("/")) return hash;
    const head = HEADS.find((h) => slug === headSlug(h) || slug.startsWith(`${headSlug(h)}-`));
    if (!head) return `#/${encodeURIComponent(unwrap(slug))}`;
    const rest = slug.slice(headSlug(head).length + 1);
    return `#/${head}${rest ? `/${encodeURIComponent(unwrap(rest))}` : ""}`;
  }

  /* ---------- Files ---------- */
  class Refused extends Error { constructor(status, message) { super(message); this.status = status; } }
  const NEEDS_APP = "This is a view-only copy. That needs the app.";
  let read = async (name) => {
    let res;
    try { res = await fetch(`data/${name}.json`); } catch (_) { /* offline */ }
    if (!res?.ok) throw new Refused(503, "This part didn't load. Check your connection, then try again.");
    return res.json();
  };
  const files = new Map();
  function file(name) {
    if (!files.has(name)) files.set(name, read(name).catch((e) => { files.delete(name); throw e; }));
    return files.get(name);
  }
  // Made once from files, on first use.
  const once = (make) => { let p = null; return () => (p ||= make().catch((e) => { p = null; throw e; })); };

  /* ---------- Text ---------- */
  const PLAIN = { ß: "ss", ẞ: "ss", ø: "o", æ: "ae", œ: "oe", ł: "l", đ: "d", ð: "d", þ: "th", ı: "i", ħ: "h", ŧ: "t", ς: "σ", ſ: "s" };
  const PLAIN_RE = new RegExp(`[${Object.keys(PLAIN).join("")}]`, "g");
  const ACCENTS = /[\u0300-\u036f\u0483-\u0489\u0591-\u05bd\u05bf\u05c1\u05c2\u05c4\u05c5\u05c7\u0610-\u061a\u064b-\u065f\u0670\u02b0-\u02ff\u1ab0-\u1aff\u1dc0-\u1dff\u20d0-\u20ff\ufe20-\ufe2f\u200b-\u200d\ufeff\u00ad]/g;
  const NOT_WORD = /(?:(?![\u0900-\uffff])\p{M}|[^\p{L}\p{N}\p{M}])+/gu;
  function fold(text) {
    let t = String(text ?? "");
    if (/^[\x00-\x7f]*$/.test(t)) t = t.toLowerCase().replace(/[^a-z0-9]+/g, " ");
    else t = t.normalize("NFKD").toLowerCase().replace(PLAIN_RE, (c) => PLAIN[c]).replace(ACCENTS, "").normalize("NFC").replace(NOT_WORD, " ");
    return t.replace(/sss+/g, "ss").trim();
  }
  const words = (q, n = 8) => fold(q).split(/\s+/).filter(Boolean).slice(0, n);
  const holds = (text, ws) => ws.every((w) => text.includes(w));
  const byText = (a, b) => (a < b ? -1 : a > b ? 1 : 0);
  function score(title, ws, phrase) { return title === phrase ? 4 : phrase && title.includes(phrase) ? 3 : holds(title, ws) ? 2 : 1; }
  function snippet(text, ws, width = 180) {
    text = String(text || "").replace(/\s+/g, " ").trim();
    if (text.length <= width) return text;
    const low = fold(text);
    let at = -1;
    for (const w of ws) { at = low.indexOf(w); if (at >= 0) break; }
    const start = at < 0 ? 0 : Math.max(0, Math.trunc((at * text.length) / Math.max(low.length, 1)) - Math.floor(width / 3));
    const end = Math.min(text.length, start + width);
    let cut = text.slice(start, end);
    if (start > 0) { const sp = cut.indexOf(" "); cut = `…${sp < 0 ? cut : cut.slice(sp + 1)}`; }
    if (end < text.length) { const sp = cut.lastIndexOf(" "); cut = `${sp < 0 ? cut : cut.slice(0, sp)}…`; }
    return cut;
  }
  // As Python rounds: to the nearest, and an exact half to the even digit.
  function round(x, places) {
    const k = 10 ** places, half = Math.abs(x) * 2 ** 40;
    if (Number.isInteger(half) && Math.abs((Math.abs(x) * k) % 1) === 0.5) { const n = Math.floor(Math.abs(x) * k); return (Math.sign(x) * (n % 2 ? n + 1 : n)) / k; }
    return Number(x.toFixed(places));
  }

  /* ---------- The atlas ----------
     atlas.json: a line of word lists, then one line per record, in the order the lists show them:
     [id, name, latitude, longitude, country, kind, {what isn't usual about it}]. A bare number is a Wikidata id. */
  const siteId = (id, rare) => (typeof id === "number" ? `${rare.obj ? "OBJ" : "SITE"}-Q${id}` : id);
  const atlas = once(async () => {
    const [[head, ...rows], fac] = await Promise.all([file("atlas"), file("sites-facets")]);
    const list = rows.map(([id, name, lat, lon, c, k, rare = {}]) => ({
      id: siteId(id, rare), name, lat, lon, country: head.countries[c] ?? null, kind: head.kinds[k], object: !!rare.obj, status: rare.status || "recorded", curated: !!rare.researched,
      megalithic: rare.megalithic !== false, from: rare.from ?? null, to: rare.to ?? null, faces: rare.faces || 0, dates: rare.dates || 0, readings: rare.readings || 0,
      material: rare.material ?? null, held: rare.held ?? null, kinds: rare.kinds || [head.kinds[k]], alt: rare.also || [], found: rare.found || "", text: null }));
    return { list, seen: head.first_seen, labels: fac.kind_labels };
  });
  const siteText = (x, labels) => (x.text ??= fold([x.name, ...x.alt, x.country || "", ...x.kinds.map((k) => labels[k] || k), x.id, x.material || "", x.held || "", x.found].join(" ")));

  function sitesWhere(a, p) {
    const yes = (k) => (p.has(k) ? /^(true|1|yes|on)$/i.test(p.get(k)) : null);
    const q = p.get("q"), kind = p.get("kind"), country = p.get("country"), status = p.get("status"), category = p.get("category"), days = Number(p.get("new_days") || 0);
    const curated = yes("curated"), megalithic = yes("megalithic"), oriented = yes("oriented"), from = p.has("date_from") ? Number(p.get("date_from")) : null, to = p.has("date_to") ? Number(p.get("date_to")) : null;
    const ws = q && q.trim() ? words(q.slice(0, 200), 6) : null;
    if (ws && !ws.length) return [];
    if (days && Date.parse(a.seen) < Date.now() - days * 864e5) return [];
    return a.list.filter((x) => (!category || x.object === (category === "object")) && (!kind || x.kind === kind) && (!status || x.status === status)
      && (!country || x.country === country || !!x.country?.startsWith(`${country} (`)) && (curated == null || x.curated === curated) && (megalithic == null || x.megalithic === megalithic)
      && (!oriented || x.faces > 0) && (from == null || ((x.to ?? x.from) != null && (x.to ?? x.from) >= from)) && (to == null || ((x.from ?? x.to) != null && (x.from ?? x.to) <= to))
      && (!ws || holds(siteText(x, a.labels), ws)));
  }
  const siteSummary = (x, labels) => ({ site_id: x.id, category: x.object ? "object" : "site", name: x.name || labels[x.kind] || "Site", unnamed: !x.name, material: x.material, held_at: x.held,
    readings: x.readings, lat: x.lat, lon: x.lon, country: x.country, kind: x.kind, kind_label: labels[x.kind] || x.kind, kinds: x.kinds, megalithic: x.megalithic, status: x.status,
    curated: x.curated, date_from: x.from, date_to: x.to, orientations: x.faces, alternatives: x.dates });
  async function siteList(p) {
    const a = await atlas(), found = sitesWhere(a, p), offset = Math.max(0, Number(p.get("offset") || 0)), limit = Math.max(1, Math.min(500, Number(p.get("limit") || 50)));
    return { total: found.length, offset, sites: found.slice(offset, offset + limit).map((x) => siteSummary(x, a.labels)) };
  }
  async function sitePoints(p) {
    const a = await atlas(), kinds = Object.keys(a.labels), at = Object.fromEntries(kinds.map((k, i) => [k, i]));
    const out = { kinds, id: [], name: [], lat: [], lon: [], k: [], f: [] };
    for (const x of sitesWhere(a, p)) {
      if (x.lat == null) continue;
      out.id.push(x.id); out.name.push(x.name); out.lat.push(round(x.lat, 4)); out.lon.push(round(x.lon, 4)); out.k.push(at[x.kind] ?? kinds.length - 1);
      out.f.push((x.curated ? 1 : 0) | (x.status.startsWith("contested") || x.status === "forgery" ? 2 : 0) | (x.faces ? 4 : 0) | (x.status === "reported" ? 8 : 0) | (x.object ? 32 : 0));
    }
    return out;
  }

  /* One record: records/<n>.json holds only what differs from the usual public-database record. */
  const shelf = (id, of) => { let h = 0; for (const c of id) h = (h * 31 + c.charCodeAt(0)) % of; return h; };
  const USUAL = { category: "site", material: null, held_at: null, country: null, megalithic: true, status: "recorded", curated: false, lat: null, lon: null, date_from: null, date_to: null, alt_names: [],
    periods: [], heritage: [], external_ids: {}, mainstream_date: null, alternative_dates: [], orientation_list: [], orientations: 0, notes: "", coords_from: "wikidata", claim_ids: [], anomaly_ids: [],
    mainstream_reading: null, alternative_readings: [], found_at: null };
  async function site(id) {
    const [rows, fac] = await Promise.all([file(`records/${shelf(id, ABOUT.shelves)}`), file("sites-facets")]);
    const rec = rows.find((r) => r.site_id === id);
    if (!rec) throw new Refused(404, `No site with id ${id}.`);
    const { seen, ...own } = rec, d = { ...structuredClone(USUAL), ...structuredClone(own) }, labels = fac.kind_labels, qid = id.match(/-(Q\d+)$/)?.[1];
    d.kinds ||= [d.kind];
    if (qid && !own.external_ids?.wikidata) d.external_ids = { wikidata: qid, ...d.external_ids };
    d.sources ||= [{ origin: "wikidata", record: qid, url: `https://www.wikidata.org/wiki/${qid}`, license: "CC0-1.0", name: "", first_seen: seen, last_seen: seen }];
    const e = d.external_ids, links = [];
    if (e.wikidata) links.push({ label: "Wikidata", url: `https://www.wikidata.org/wiki/${e.wikidata}` });
    if (e.enwiki) links.push({ label: "Wikipedia", url: `https://en.wikipedia.org/wiki/${String(e.enwiki).replaceAll(" ", "_")}` });
    for (const o of (e.osm || []).slice(0, 3)) { const kind = { n: "node", w: "way", r: "relation" }[o[0]]; if (kind) links.push({ label: "OpenStreetMap", url: `https://www.openstreetmap.org/${kind}/${o.slice(1)}` }); }
    if (d.lat != null) {
      const [lat, lon] = [d.lat, d.lon].map((x) => (Number.isInteger(x) ? `${x}.0` : x));
      links.push({ label: "Map", url: `https://www.openstreetmap.org/?mlat=${lat}&mlon=${lon}#map=17/${lat}/${lon}` });
    }
    return { ...d, name: d.name || labels[d.kind] || "Site", unnamed: !d.name, readings: d.alternative_readings.length, alternatives: d.alternative_dates.length, kind_label: labels[d.kind] || d.kind,
      kind_labels: d.kinds.map((k) => labels[k] || k), status_text: fac.status_text[d.status] || "", category_label: fac.category_labels[d.category], links, analyses: [], pipeline: [] };
  }
  async function facing(id, p) {
    const r = (await file(`facing/${id}`))[String(Number(p.get("tolerance") || 1))];
    if (!r) throw new Refused(409, NEEDS_APP);
    return r;
  }

  /* ---------- The library ---------- */
  const SIDES = ["alternative", "mainstream", "neutral"], LIB_KINDS = ["paper", "preprint", "book", "chapter", "report", "dataset", "article", "video", "podcast", "talk"];
  const FACETS = { side: SIDES, kind: LIB_KINDS, status: ["ok", "corrected", "retracted", "withdrawn"], basis: ["read", "record"] };
  const STRENGTH = ["replicated", "measurement", "analysis", "primary_text", "argument", "testimony"];
  const library = once(async () => {
    const d = await file("library"), index = (rows) => new Map(rows.map((r) => [r.id, r]));
    const lib = { ...d, person: index(d.people), claim: index(d.claims), work: index(d.works), worksBy: new Map(d.people.map((p) => [p.id, []])), claimsBy: new Map(d.people.map((p) => [p.id, []])) };
    for (const w of d.works) for (const p of w.people || []) lib.worksBy.get(p).push(w);
    for (const c of d.claims) for (const p of c.proponents) if (p.person) lib.claimsBy.get(p.person).push(c);
    const name = (id) => { const p = lib.person.get(id); return [p.name, ...(p.also || [])].join(" "); };
    const texts = new Map(), titles = new Map(), keep = (m, id, make) => { if (!m.has(id)) m.set(id, fold(make())); return m.get(id); };
    lib.title = (r) => keep(titles, r.id, () => (r.name ? name(r.id) : r.title ?? r.text));
    lib.text = (r) => keep(texts, r.id, () => (r.name ? [name(r.id), r.role || "", ...(r.views || []), ...(r.relation || [])]
      : r.proponents ? [r.text, ...r.proponents.map((p) => p.name), ...[r.reply, r.answer].filter(Boolean).map((x) => x.text)]
      : [r.title, ...r.authors, ...(r.people || []).map(name), r.venue || "", r.claim || "", r.evidence || "", r.note || "", ...(r.places || []), r.doi || "", String(r.year || "")]).join(" "));
    return lib;
  });
  function libFound(lib, rows, q) {
    const ws = words(q || "");
    if (!ws.length) return (q || "").trim() ? [] : rows;
    const phrase = fold(q);
    return rows.filter((r) => holds(lib.text(r), ws)).map((r) => [score(lib.title(r), ws, phrase), r]).sort((a, b) => b[0] - a[0]).map((x) => x[1]);
  }
  const newest = (a, b) => (b.year || -9999) - (a.year || -9999) || byText(a.title, b.title);
  const gone = (w) => (w.status === "retracted" || w.status === "withdrawn" ? 1 : 0);
  const strong = (w) => { const i = STRENGTH.indexOf(w.evidence_type); return i < 0 ? 9 : i; };
  const strongest = (a, b) => (a.basis !== "read") - (b.basis !== "read") || gone(a) - gone(b) || strong(a) - strong(b) || newest(a, b);
  function libWorkOut(lib, w) {
    const { by = [], authors, people = [], ...out } = w, listed = new Set(by.filter(Boolean));
    return { ...out, authors: authors.map((a, i) => ({ name: a, ...(by[i] ? { id: by[i] } : {}) })), also_by: people.filter((p) => !listed.has(p)).map((p) => ({ id: p, name: lib.person.get(p).name })) };
  }
  const count = (rows, key, order) => Object.fromEntries(order.map((k) => [k, rows.filter((r) => r[key] === k).length]).filter(([, n]) => n));
  const page = (p, limit) => [Number(p.get("limit") || limit), Number(p.get("offset") || 0)];
  async function libWorks(p) {
    const lib = await library(), q = p.get("q"), person = p.get("person"), claim = p.get("claim"), [limit, offset] = page(p, 30), keys = Object.keys(FACETS);
    if (lib.work.has(q)) { const w = lib.work.get(q); return { total: 1, limit, offset, items: [libWorkOut(lib, w)].slice(offset), facets: Object.fromEntries(keys.map((k) => [k, { [w[k]]: 1 }])) }; }
    let rows = person ? lib.worksBy.get(person) || [] : lib.works;
    if (claim && lib.claim.has(claim)) { const ids = new Set(lib.claim.get(claim).works || []); rows = rows.filter((w) => ids.has(w.id)); }
    else if (claim) { const asked = new Set(claim.split(",")); rows = rows.filter((w) => (w.app_claims || []).some((c) => asked.has(c))); }
    rows = libFound(lib, [...rows].sort(claim ? strongest : newest), q);
    const fits = (w, but) => keys.every((k) => k === but || !p.get(k) || w[k] === p.get(k)), hits = rows.filter((w) => fits(w));
    return { total: hits.length, limit, offset, items: hits.slice(offset, offset + limit).map((w) => libWorkOut(lib, w)), facets: Object.fromEntries(keys.map((k) => [k, count(rows.filter((w) => fits(w, k)), k, FACETS[k])])) };
  }
  const libPersonOut = (lib, p) => ({ id: p.id, name: p.name, role: p.role || "", view: p.views?.[0] || "", works: lib.worksBy.get(p.id).length, claims: lib.claimsBy.get(p.id).length });
  async function libPeople(p) {
    const lib = await library(), [limit, offset] = page(p, 50);
    const rows = libFound(lib, [...lib.people].sort((a, b) => lib.worksBy.get(b.id).length - lib.worksBy.get(a.id).length), p.get("q"));
    return { total: rows.length, limit, offset, items: rows.slice(offset, offset + limit).map((x) => libPersonOut(lib, x)) };
  }
  const libClaimOut = (c) => ({ id: c.id, text: c.text, proponents: c.proponents, reply: c.reply ?? null, answer: c.answer ?? null, app_claim: c.app_claim ?? null, works: (c.works || []).length });
  async function libClaims(p) {
    const lib = await library(), q = p.get("q"), person = p.get("person"), own = p.get("app_claim"), [limit, offset] = page(p, 30);
    const from = person ? lib.claimsBy.get(person) || [] : lib.claims;
    const rows = lib.claim.has(q) ? [lib.claim.get(q)] : libFound(lib, from.filter((c) => !own || c.app_claim === own), q);
    return { total: rows.length, limit, offset, items: rows.slice(offset, offset + limit).map(libClaimOut) };
  }
  async function libPersonFull(id) {
    const lib = await library(), p = lib.person.get(id);
    if (!p) throw new Refused(404, "Nobody in the library has that address.");
    const shared = new Map();
    for (const w of lib.worksBy.get(id)) for (const x of w.people || []) if (x !== id) shared.set(x, (shared.get(x) || 0) + 1);
    const nameOf = (x) => lib.person.get(x).name;
    return { views: p.views || [], relation: p.relation || [], links: p.links || [], also: p.also || [], ...libPersonOut(lib, p),
      publishes_with: [...shared].sort((a, b) => b[1] - a[1] || byText(nameOf(a[0]), nameOf(b[0]))).slice(0, 12).map(([x, n]) => ({ id: x, name: nameOf(x), works: n })), claims: lib.claimsBy.get(id).map(libClaimOut) };
  }
  async function libSearch(q, ws) {
    const lib = await library(), phrase = fold(q), out = [];
    for (const [what, rows, bonus] of [["person", lib.people, 0.4], ["claim", lib.claims, 0.2], ["work", lib.works, 0]]) {
      for (const r of libFound(lib, rows, q)) {
        const item = what === "person" ? { title: r.name, text: r.views?.[0] || "", route: `#/library/person/${r.id}`, meta: { what } }
          : what === "claim" ? { title: r.text, text: "", route: `#/library/claims/${r.id}`, meta: { what, who: r.proponents.slice(0, 3).map((p) => p.name).join(", ") } }
          : { title: r.title, text: r.claim || "", route: `#/library/work/${r.id}`, meta: { what, year: r.year, side: r.side, kind: r.kind, status: r.status, basis: r.basis, confirmed: r.confirmed } };
        out.push({ type: "library", id: r.id, title: item.title, text: item.text, route: item.route, meta: item.meta, score: score(lib.title(r), ws, phrase) + bonus });
      }
    }
    return out;
  }

  /* ---------- Search ----------
     search.json lists what the other groups match on and show. Sites and objects come from the atlas. */
  const GROUPS = { claims: "Claims", anomalies: "Anomaly ledger", sites: "Sites and monuments", objects: "Objects, tools and devices", sources: "Sources", evidence: "Evidence", lexicon: "Lexicon", library: "Library" };
  const folded = new WeakMap();
  const matchText = (r) => { if (!folded.has(r)) folded.set(r, r.match.filter(Boolean).map(fold).join(" ")); return folded.get(r); };
  async function search(p) {
    const q = (p.get("q") || "").trim().slice(0, 200), ws = words(q), per = Math.max(1, Math.min(50, Number(p.get("per_group") || 8))), phrase = fold(q);
    if (!ws.length) throw new Refused(422, "Type a word or two to search for.");
    const asked = (p.get("groups") || "").split(",").filter((g) => GROUPS[g]), want = (g) => !asked.length || asked.includes(g);
    const [s, a, books] = await Promise.all([file("search"), want("sites") || want("objects") ? atlas() : null, want("library") ? libSearch(q, ws) : []]);
    const groups = [];
    for (const type of Object.keys(GROUPS).filter(want)) {
      let items, total;
      if (type === "sites" || type === "objects") {
        const first = ws.slice(0, 6), rows = a.list.filter((x) => x.object === (type === "objects") && holds(siteText(x, a.labels), first));
        total = rows.length;
        items = rows.slice(0, 200).map((x) => ({ type: x.object ? "object" : "site", id: x.id, title: x.name || "Unnamed", text: s.about[x.id] || [x.country, x.held, x.material].filter(Boolean).join(", "), route: `#/sites/${x.id}`,
          meta: { kind: x.kind, country: x.country, status: x.status, curated: x.curated, held_at: x.held }, score: score(fold([x.name, ...x.alt].join(" ")), ws, phrase) + (x.curated ? 2 : 0) }));
      } else if (type === "library") items = books;
      else {
        items = s[type].filter((r) => holds(matchText(r), ws)).map((r) => ({ type: { claims: "claim", anomalies: "anomaly", sources: "source" }[type] || type, id: r.id, title: type === "evidence" ? snippet(r.title, ws, 110) : r.title,
          text: r.text, route: r.route, meta: r.meta, score: score(fold(r.scored ?? r.title), ws, phrase) }));
      }
      items.sort((x, y) => y.score - x.score);
      total ??= items.length;
      if (total) groups.push({ type, label: GROUPS[type], total, items: items.slice(0, per).map(({ score: _, text, ...it }) => ({ ...it, snippet: snippet(text, ws) })) });
    }
    return { q, groups, total: groups.reduce((n, g) => n + g.total, 0) };
  }

  /* ---------- The sky ----------
     sky-dates.json holds each star's declination for a set of dates; where a star rises and how high it climbs at any latitude
     and horizon follow from that. Dates before 13,000 BC have a file of their own, sky/<year>.json. */
  const RAD = Math.PI / 180, SUN_SEMIDIAMETER = 0.2667;
  const yearLabel = (y) => { y = Math.round(y); const n = y <= 0 ? 1 - y : y, num = n >= 20000 ? n.toLocaleString("en-US") : String(n); return y <= 0 ? `${num} BC` : `AD ${num}`; };
  const cot = (deg) => 1 / Math.tan(deg * RAD) / 60;
  const lowered = (alt) => { const h = Math.max(alt, -1); return cot(h + 7.31 / (h + 4.4)); };          // Bennett, from the altitude seen
  const lifted = (alt) => { const h = Math.max(alt, -1); return 1.02 * cot(h + 10.3 / (h + 5.11)); };   // Saemundsson, from the true altitude
  function risesAt(dec, lat, horizon, refraction, sun = false) {
    const h = (horizon - (refraction ? lowered(horizon) : 0) - (sun ? SUN_SEMIDIAMETER : 0)) * RAD, phi = lat * RAD;
    const c = (Math.sin(dec * RAD) - Math.sin(phi) * Math.sin(h)) / (Math.cos(phi) * Math.cos(h));
    return Math.abs(c) <= 1 ? Math.acos(c) / RAD : null;
  }
  const crosses = (alt, refraction) => (alt < -1 ? null : alt + (refraction ? lifted(alt) : 0));
  const nearestDate = (list, year) => list.reduce((best, y) => (Math.abs(y - year) < Math.abs(best - year) ? y : best));
  const skyFile = (year) => file(year >= -12999 ? "sky-dates" : `sky/${year}`);
  async function skyAt(body) {
    const lat = Number(body.lat), horizon = Number(body.horizon_alt || 0), refraction = body.refraction !== false, dates = ABOUT.sky_dates;
    if (!(lat >= -89 && lat <= 89)) throw new Refused(422, "Latitude must be between -89 and 89 degrees.");
    if (body.year < ABOUT.sky_range[0] || body.year > ABOUT.sky_range[1]) throw new Refused(422, `Years must be between ${yearLabel(ABOUT.sky_range[0])} and ${yearLabel(ABOUT.sky_range[1])}.`);
    const year = nearestDate(dates, body.year), f = await skyFile(year), d = f.at.find((x) => x.year === year), two = (x) => (x == null ? null : round(x, 2));
    const stars = d.stars.map(([dec, con, more], i) => {
      const s = more || f.stars[i], az = two(risesAt(dec, lat, horizon, refraction)), level = horizon - (refraction ? lowered(horizon) : 0);
      const middle = Math.min(Math.abs(lat), Math.abs(dec)) * (lat * dec < 0 ? -1 : 1), up = crosses(90 - Math.abs(lat - dec), refraction);
      return { ...s, dec: round(dec, 4), constellation: f.constellations[con], rising_azimuth: az, setting_azimuth: az == null ? null : round(360 - risesAt(dec, lat, horizon, refraction), 2), never_sets: az == null && middle > level,
        upper_culmination: up == null ? null : { alt: round(up, 2), side: dec < lat ? "south" : "north", culmination: "upper" }, lower_culmination: two(crosses(Math.abs(lat + dec) - 90, refraction)) };
    });
    const sun = Object.fromEntries(d.sun.map(([key, dec, con]) => {
      const az = risesAt(dec, lat, horizon, refraction, true);
      return [key, { dec: round(dec, 3), rising_azimuth: two(az), setting_azimuth: az == null ? null : round(360 - az, 2), noon_altitude: two(crosses(90 - Math.abs(lat - dec), refraction)), constellation: f.constellations[con] }];
    }));
    return { year, year_label: yearLabel(year), lat, horizon_alt: horizon, refraction, catalogue: d.catalogue, deep_time: d.deep, obliquity: d.obliquity, equinox_constellation: sun.march_equinox.constellation, sun, stars,
      ...(d.deep ? { earth_model: d.earth_model, flag_text: f.flag_text } : {}),
      ...(year === body.year ? {} : { preview_note: `This copy holds the sky for ${dates.length} set dates. ${yearLabel(year)} is the nearest to ${yearLabel(body.year)}; the app works out any date.` }) };
  }
  async function wheel(p) {
    const lo = Number(p.get("from_year") ?? -12999), at = p.has("at") ? Number(p.get("at")) : lo + 13000;
    const year = lo === -12999 && !p.has("at") ? 0 : nearestDate(ABOUT.sky_dates, at);
    return (await skyFile(year)).wheel;
  }

  /* ---------- Asking ---------- */
  async function answer(path, options = {}) {
    const url = new URL(path, "http://here"), p = url.searchParams, at = url.pathname.replace(/^\/api\//, "").split("/").map(decoded), [a, b, c] = at;
    if (options.method && options.method !== "GET") {
      if (url.pathname === "/api/sky/compute") return skyAt(JSON.parse(options.body));
      throw new Refused(409, NEEDS_APP);
    }
    if (a === "health") return { ...ABOUT.health, mode: "preview", built: ABOUT.built };
    if (a === "search") return search(p);
    if (a === "library") return !b ? libWorks(p) : b === "claims" ? libClaims(p) : c ? libPersonFull(c) : libPeople(p);
    if (a === "sites" && b !== "facets") return !b ? siteList(p) : b === "points" ? sitePoints(p) : c === "orientation" ? facing(b, p) : c === "physical" && c in ABOUT.kept ? file(c).then((all) => all[b] || all[""]) : c || b === "leads" ? Promise.reject(new Refused(409, NEEDS_APP)) : site(b);
    if (a === "sky" && b === "precession") return wheel(p);
    if (a === "subjects") return b ? { subject: null } : { subjects: [], check_every_days: 0 };
    const name = at.join("-").replace(/\.json$/, "");
    if (name in ABOUT.kept) return file(name);  // kept whole, word for word
    if (at.length !== 2 || !ABOUT.kept[a]) throw new Refused(409, NEEDS_APP);
    const ones = await file(`${a}/${shelf(b, ABOUT.kept[a])}`);
    if (!Object.hasOwn(ones, b)) throw new Refused(404, { claims: `No claim with id ${b}.`, anomalies: `No anomaly with id ${b}.` }[a] || "This copy has nothing at that address.");
    return ones[b];
  }
  // What fetch() would give app.js: enough of a Response. Pages may change what they're given, so each gets its own copy.
  async function ask(path, options) {
    try { const value = await answer(path, options); return { ok: true, status: 200, json: async () => structuredClone(value) }; }
    catch (e) { if (!e.status) throw e; return { ok: false, status: e.status, statusText: "", json: async () => ({ detail: e.message }) }; }
  }

  const api = { ask, answer, slugOf, routeOf, fold, round, shelf, siteText, atlas, use(about, reader) { Object.assign(ABOUT, about); read = reader; } };
  if (!inPage) { module.exports = api; return; }

  /* ---------- In the page ---------- */
  root.TDWebView = api;
  const parse = root.TDHelpers.parseRoute;
  root.TDHelpers.parseRoute = (hash) => parse(routeOf(hash));
  // Links get their plain address as they're drawn. Other sites open outside the frame by a plain link.
  const tidyLink = (a) => {
    if (a.getAttribute("href")?.startsWith("#/")) a.setAttribute("href", `#${slugOf(a.getAttribute("href"))}`);
    a.removeAttribute("target");
  };
  document.querySelectorAll("a").forEach(tidyLink);
  new MutationObserver((changes) => {
    for (const c of changes) for (const n of c.addedNodes) if (n.nodeType === 1) { if (n.matches("a")) tidyLink(n); n.querySelectorAll("a").forEach(tidyLink); }
  }).observe(document.body, { childList: true, subtree: true });
  // A page that sets location.hash itself is moved on to the plain form, in the same place in the history.
  addEventListener("hashchange", (e) => {
    if (!location.hash.startsWith("#/")) return;
    e.stopImmediatePropagation();
    location.replace(`#${slugOf(location.hash)}`);
  });
})(typeof window !== "undefined" ? window : globalThis);
