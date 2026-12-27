/* Measurements: sound part by part, maps of where things differ and why they might, the stones, and how weather wears them.
   Read-only, from /api/measurements, /api/materials and /api/erosion. It uses app.js's helpers (api, paint, esc). */
const MS_NO_GRADE = "Nothing here changes a grade. Only evidence filed on a claim does.";
const MS_TABS = { places: ["Places", "#/measurements"], stones: ["Stones", "#/measurements/stones"], wear: ["Wear and age", "#/measurements/wear"] };
const MS_KIND = { measured: ["Measured", "var(--ms-measured)"], calculated: ["Calculated", "var(--ms-calculated)"], claimed: ["Claimed", "var(--g-untestable)"] };
const MS_OF = { air_sound: "Sound in air", stone_vibration: "Stone ringing", structure_vibration: "Stone shaking, not sound", stone_wave_speed: "Wave speed in the stone", cymatic_pattern: "Cymatic pattern", electromagnetic: "Radio waves, not sound" };
const MS_CHECK = { ok: "Re-read and confirmed", corrected: "Corrected on re-reading", unconfirmed: "Not re-checked yet" };
const MS_SIDE = { alternative: ["Alternative", "var(--gold)"], mainstream: ["Mainstream", "var(--focus)"], physical: ["Everyday causes", "var(--ink-soft)"] };
const MS_LAYER = { sound: "Sound", stone: "Stone", wear: "Wear", precision: "Precision" };
const MS_WEAR_KIND = { carbonate: "Limestone and marble", soft_limestone: "Soft limestone", sandstone: "Sandstone", hard_igneous: "Granite, andesite and basalt", tuff: "Volcanic tuff" };

const { heatScale, decayWords } = TDHelpers;
const msChip = (text, color) => `<span class="site-status" style="--c:${color}">${esc(text)}</span>`;
const msTag = (text) => `<span class="site-tag">${esc(text)}</span>`;
const msLink = (s, fallback = "Source") => { if (!s) return ""; const u = safeUrl(s.url), t = s.title || (u ? linkHost(u).replace(/^www\./, "").replace(/^doi\.org$/, "The paper") : fallback); return u ? `<a href="${esc(u)}" target="_blank" rel="noopener noreferrer">${esc(t)}</a>` : esc(t); };
const msNum = (x, d = 3) => { const n = Number(x); if (!Number.isFinite(n)) return "?"; return Math.abs(n) >= 1000 ? Math.round(Number(n.toPrecision(Math.max(d, 4)))).toLocaleString("en-US") : String(Number(n.toPrecision(Math.max(d, String(Math.trunc(Math.abs(n))).length)))); };
const msSpan = (lo, hi, unit = "", d = 4) => (lo === hi ? msNum(lo, d) : `${msNum(lo, d)} to ${msNum(hi, d)}`) + (unit === "times" ? "×" : unit ? ` ${unit}` : "");
const msMany = (n, one, many = `${one}s`) => `${fmtCount(n)} ${n === 1 ? one : many}`;
const msYear = (y) => (Math.round(y) === 0 ? "1 BC" : y < 0 ? `${Math.round(-y) >= 10000 ? Math.round(-y).toLocaleString("en-US") : Math.round(-y)} BC` : `AD ${Math.round(y)}`);
const msRound = (y) => (y > 1000 ? Math.round(y / 10) * 10 : Math.round(y / 100) * 100);  // recent dates to ten years, older ones to a hundred
const msMm = (x) => (x >= 1000 ? `${msNum(x / 1000, 2)} m` : `${msNum(x, 2)} mm`);
const msLossSpan = (l) => (l.p95 < 1000 ? `${msNum(l.p5, 2)} to ${msNum(l.p95, 2)} mm` : `${msMm(l.p5)} to ${msMm(l.p95)}`);
const msCap = (s) => String(s || "").replace(/^./, (c) => c.toUpperCase());
const msUnit = (u) => ({ "g/cm3": "g/cm³", "m/s": "m/s", "1e-6/K": "millionths per °C" }[u] || u || "");
const msTabs = (on) => `<nav class="seg" aria-label="Show">${Object.entries(MS_TABS).map(([k, [n, href]]) => `<a class="seg-btn" href="${href}" ${k === on ? `aria-current="page"` : ""}>${n}</a>`).join("")}</nav>`;

/* Addresses: #/measurements, .../place/<id>, .../stones, .../stone/<id>, .../wear[/<stone id>] */
async function viewMeasurements(id) {
  const [what, ...rest] = String(id || "").split("/"), arg = rest.join("/");
  if (what === "place" && arg) return msPlace(arg);
  if (what === "stone" && arg) return msStone(arg);
  if (what === "stones") return msStones();
  if (what === "wear") return msWear(arg);
  return msPlaces();
}

/* ---------- Places ---------- */
async function msPlaces() {
  const d = await api("/api/measurements");
  const row = (p) => `<li class="frame" data-find="${esc(`${p.name} ${p.layers.map((l) => MS_LAYER[l]).join(" ")}`.toLowerCase())}"><a href="#/measurements/place/${encodeURIComponent(p.id)}"><span class="sl-name">${esc(p.name)}</span>
    <span class="sl-tags">${p.maps ? msChip(msMany(p.maps, "map"), "var(--gold)") : ""}${p.layers.map((l) => msTag(MS_LAYER[l])).join("")}</span>
    <span class="sl-meta small">${[["measured", "measured"], ["calculated", "calculated"], ["claimed", "claimed"]].filter(([k]) => p.results[k]).map(([k, n]) => `<span>${p.results[k]} ${n}</span>`).join("")}${p.untested ? `<span>${msMany(p.untested, "part")} untested</span>` : ""}${p.differences ? `<span>${msMany(p.differences, "difference")}</span>` : ""}</span></a></li>`;
  paint(`<div class="page ms"><h1 class="title" tabindex="-1" style="margin-top:26px">Measurements</h1>
    <p class="lede">What teams have measured inside and around these places, one part at a time. Results that disagree stay side by side, and parts nobody has tested are listed too. ${MS_NO_GRADE}</p>
    ${msTabs("places")}
    <div class="ms-find"><label>Find a place<input id="ms-q" type="search" autocomplete="off" placeholder="Pyramid, Newgrange, sound, wear ..."></label></div>
    <p class="small muted" id="ms-count" role="status">${msMany(d.places.length, "place")}, those with a map first.</p>
    <h2 class="visually-hidden">Places</h2><ul class="site-list ms-places" id="ms-list">${d.places.map(row).join("")}</ul>
    <section class="block" style="margin-top:34px"><h2>Resonance and cymatics: what a test shows</h2><p>${esc(d.about.measured)}</p><p>${esc(d.about.cymatic)}</p><p>${esc(d.about.found)}</p></section>
    <section class="block"><h2>Figures traced back to their source</h2><ul class="ms-traced">${d.claims_checked.map((c) => `<li><strong>${esc(c.claim)}</strong><br>${esc(c.finding)} <span class="small muted">${msLink(c.source)}</span></li>`).join("")}</ul></section></div>`);
  $("ms-q").addEventListener("input", () => {
    const words = $("ms-q").value.toLowerCase().split(/\s+/).filter(Boolean);
    let n = 0;
    document.querySelectorAll("#ms-list > li").forEach((li) => { li.hidden = !words.every((w) => li.dataset.find.includes(w)); n += !li.hidden; });
    $("ms-count").textContent = n ? `${msMany(n, "place")}.` : "No place matches. Try fewer words.";
  });
}

/* ---------- One place ---------- */
async function msPlace(id) {
  const d = await api(`/api/measurements/${encodeURIComponent(id)}`);
  const s = d.summary, mapped = new Set(d.maps.flatMap((m) => m.layers.map((l) => l.difference)));
  const others = d.differences.filter((x) => !mapped.has(x.id));
  paint(`<div class="page ms"><p class="small" style="margin:22px 0 0"><a href="#/measurements">All measurements</a></p>
    <h1 class="title" tabindex="-1" style="margin-top:6px">${esc(d.name)}</h1>
    <p class="site-meta">${d.site ? `<a href="#/sites/${encodeURIComponent(d.site.site_id)}">Its page in the atlas</a>` : ""}${["measured", "calculated", "claimed"].filter((k) => s.results[k]).map((k) => `<span>${s.results[k]} ${k}</span>`).join("")}${d.untested.length ? `<span>${msMany(d.untested.length, "part")} untested</span>` : ""}</p>
    ${d.maps.map((m, i) => `<section class="ms-map" id="ms-map-${i}" aria-labelledby="ms-map-h-${i}"></section>`).join("")}
    ${others.length ? `<section class="block wide-block"><h2>${d.maps.length ? "Other differences" : "Where it differs"}</h2>${others.map(msDifference).join("")}</section>` : ""}
    ${d.parts.length ? `<section class="block wide-block"><h2>Every part, every result</h2>
      <p class="small muted">${esc(d.about.vibration)}</p>
      <div class="seg" role="group" aria-label="Show results that were">${["all", "measured", "calculated", "claimed"].filter((k) => k === "all" || s.results[k]).map((k) => `<button class="seg-btn" data-ms-kind="${k}" aria-pressed="${k === "all"}">${k === "all" ? "All" : MS_KIND[k][0]}</button>`).join("")}</div>
      <div id="ms-parts">${d.parts.map((p) => msPart(p, d.parts.length < 4)).join("")}</div></section>` : ""}
    ${d.untested.length ? `<section class="block"><h2>Not tested yet</h2><p class="small muted">No published test was found for these. That isn't proof that none exists.</p><ul>${d.untested.map((u) => `<li>${esc(u)}</li>`).join("")}</ul>${d.search_note ? `<p class="small muted">${esc(d.search_note)}</p>` : ""}</section>` : ""}
    ${d.recordings.length ? `<section class="block"><h2>Recordings you can open</h2><ul>${d.recordings.map((r) => `<li>${msLink({ title: r.what, url: r.url })}<br><span class="small muted">${esc([r.size, r.licence, r.access].filter(Boolean).join(". "))}</span></li>`).join("")}</ul></section>` : ""}
    <p class="small muted">${MS_NO_GRADE}</p></div>`);
  d.maps.forEach((m, i) => msMap(m, d, $(`ms-map-${i}`), i));
  document.querySelectorAll("[data-ms-kind]").forEach((b) => b.addEventListener("click", () => {
    const k = b.dataset.msKind;
    document.querySelectorAll("[data-ms-kind]").forEach((x) => x.setAttribute("aria-pressed", x === b));
    document.querySelectorAll("#ms-parts .ms-part-row").forEach((row) => {
      const rs = [...row.querySelectorAll("[data-kind]")];
      rs.forEach((r) => { r.hidden = k !== "all" && r.dataset.kind !== k; });
      row.hidden = rs.every((r) => r.hidden);
    });
  }));
}

const msHz = (hz) => (hz?.length ? `${hz.map((h) => msNum(h, 5)).join(", ")} Hz` : "");
function msDecay(d) {
  if (!d) return "";
  if (d.list) return `<li>${d.list.map(([k, v]) => `${esc(decayWords(k))}: ${esc(v)}${typeof v === "number" ? " s" : ""}`).join("; ")}.</li>`;
  return `<li>Seconds to die away, by pitch:<div class="table-scroll" tabindex="0" role="group" aria-label="Table; scrolls sideways if it doesn't fit"><table class="matches"><thead><tr><th>Hz</th>${d.hz.map((h) => `<th>${h}</th>`).join("")}</tr></thead><tbody>${Object.entries(d.rows).map(([k, v]) => `<tr><th>${esc(decayWords(k))}</th>${v.map((x) => `<td>${x ?? "–"}</td>`).join("")}</tr>`).join("")}</tbody></table></div></li>`;
}
function msResult(r) {
  const head = r.speed ? `${msNum(r.speed.mean, 4)} m/s, give or take ${r.speed.sd}, over ${msMany(r.speed.blocks, "block")}` : msHz(r.hz) || (r.decay?.list?.length === 1 ? `${r.decay.list[0][1]} s to die away` : "");
  return `<li class="ms-result" data-kind="${r.kind}"><p class="ms-result-h">${msChip(...MS_KIND[r.kind])} <strong>${esc(head || "No single figure given")}</strong> <span class="small muted">${esc(MS_OF[r.of] || "")}</span></p>
    <p class="small">${esc([r.who, r.year].filter(Boolean).join(", "))}${r.source ? `. ${msLink(r.source)}` : ""}${r.source?.licence?.startsWith("CC") ? ` <span class="muted">(${esc(r.source.licence.split(";")[0])})</span>` : ""}</p>
    <ul class="small">${r.method ? `<li>How: ${esc(r.method)}${r.instrument ? `. With: ${esc(r.instrument)}` : ""}</li>` : ""}${r.positions ? `<li>Where: ${esc(r.positions)}</li>` : ""}
      ${r.height ? `<li>Strength of shaking, sideways against up and down: ${r.height.join(", ")}</li>` : ""}${r.decay && !(head && r.decay.list?.length === 1 && !r.hz) ? msDecay(r.decay) : ""}${r.decay_note ? `<li>${esc(r.decay_note)}</li>` : ""}
      ${r.level_db ? `<li>Loudness against the source, in dB: ${esc(Object.entries(r.level_db).map(([k, v]) => `${k} ${v}`).join(", "))}</li>` : ""}
      ${r.caveat ? `<li>${esc(r.caveat)}</li>` : ""}${r.disagree ? `<li>Other tests: ${esc(r.disagree)}</li>` : ""}${r.note ? `<li>${esc(r.note)}</li>` : ""}</ul>
    <p class="small muted">${r.by_app ? "Worked out by this app from published sizes." : `${MS_CHECK[r.check]}.${r.basis === "secondhand" ? " Quoted from another work, not read in the original." : ""}`}</p></li>`;
}
function msPart(p, open) {
  const main = p.results.filter((r) => r.kind === "measured").concat(p.results).find((r) => r.hz?.length || r.speed || r.decay);
  const n = (k) => p.results.filter((r) => r.kind === k).length;
  return `<details class="ms-part-row" ${open ? "open" : ""}><summary><span class="ms-part-n">${esc(msCap(p.part))}</span> <span class="small muted">${["measured", "calculated", "claimed"].filter(n).map((k) => `${n(k)} ${k}`).join(", ")}${main?.hz && p.results.length === 1 ? `: ${esc(msHz(main.hz))}` : ""}</span></summary>
    <ul class="ms-results">${p.results.map(msResult).join("")}</ul></details>`;
}

/* ---------- Why it might differ ---------- */
function msWhy(d) {
  const by = (w) => (w.by === "app" ? `This app's own reasoning${w.looked ? "; no published author was found for it" : ""}` : w.by ? esc(w.by) : "No single author found");
  return `<div class="ms-why">${Object.entries(MS_SIDE).map(([side, [name, color]]) => {
    const rows = d.why.filter((w) => w.side === side);
    return `<section style="--c:${color}"><h4>${name}</h4>${rows.length ? `<ul>${rows.map((w) => `<li><p>${esc(w.text)}</p>
      <p class="small muted">${by(w)}${w.source ? `. ${msLink(w.source)}` : ""}</p>
      <ul class="small">${w.predicts ? `<li><strong>If so, expect:</strong> ${esc(w.predicts)}</li>` : ""}${w.test ? `<li><strong>How to test it:</strong> ${esc(w.test)}</li>` : ""}<li><strong>Tested:</strong> ${esc(w.tested || "not yet")}</li></ul></li>`).join("")}</ul>` : `<p class="small muted">None on file yet.</p>`}</section>`;
  }).join("")}</div><p class="small muted">What to expect and how to test it are this app's suggestions, not the words of the people named.</p>`;
}
const msFacts = (d) => `${d.flag ? `<p class="small flag">${esc(msCap(d.flag))}.</p>` : ""}${d.size ? `<p class="small"><strong>How big is it?</strong> ${esc(typeof d.size === "string" ? msCap(d.size) : d.size)}</p>` : ""}${d.note ? `<p class="small muted">${esc(d.note)}</p>` : ""}`;

/* A difference with no plan yet: its parts as tiles, coloured on one scale. */
function msDifference(d) {
  const nums = d.cells.filter((c) => c.lo != null), unit = d.unit || "";
  const like = (c) => nums.filter((x) => (x.kind === "calculated") === (c.kind === "calculated"));  // measured and calculated figures never share a colour scale
  const shade = (c) => { const own = like(c); return own.length > 1 ? `ms-${c.kind === "calculated" ? "c" : "h"}${heatScale(own, { smallest: Math.max(0, ...own.map((x) => x.hi)) * 0.05 }).stepOf(c)}` : "ms-words"; };  // within 5% counts as the same
  const show = (c) => [c.lo != null ? msSpan(c.lo, c.hi, unit) : "", c.text].filter(Boolean).join("; ");
  const doubts = new Set(d.cells.map(msDoubt)), same = doubts.size === 1 ? [...doubts][0] : "";  // said once when it holds for every tile
  return `<article class="ms-diff frame"><h3>${esc(msCap(d.quantity))}</h3><p class="small muted">${msTag(MS_LAYER[d.layer])} ${d.cells.length ? "No plan to draw it on yet, so the parts stand side by side." : esc((d.parts || []).join("; "))}</p>
    ${d.cells.length ? `<ul class="ms-tiles">${d.cells.map((c) => `<li class="${c.lo != null ? shade(c) : "ms-words"}"><strong>${esc(msCap(c.part))}</strong><span>${esc(show(c) || "No figure")}</span>${c.kind ? `<span class="ms-tile-kind">${MS_KIND[c.kind][0]}</span>` : ""}${!same && msDoubt(c) ? `<span class="ms-tile-doubt">${msDoubt(c)}</span>` : ""}</li>`).join("")}</ul>${same ? `<p class="small muted">Every figure here: ${esc(same.charAt(0).toLowerCase() + same.slice(1))}</p>` : ""}` : ""}
    ${msFacts(d)}<p class="small muted">${d.sources?.length ? `From ${d.sources.map((s) => msLink(s)).join("; ")}` : ""}</p>
    <details ${d.cells.length ? "" : "open"}><summary>What might explain it <span class="small muted">${msMany(d.why.length, "idea")}</span></summary>${msWhy(d)}</details></article>`;
}

/* ---------- The maps ---------- */
function msMap(m, place, box, n) {
  const st = { layer: m.layers[0].id, view: m.views[0].id, part: null, note: null };
  const layer = () => m.layers.find((l) => l.id === st.layer);
  const partOf = (id) => m.parts.find((p) => p.id === id);
  const diffOf = (l) => place.differences.find((d) => d.id === l.difference);
  const notesOf = (l) => [...new Set(Object.values(l.peaks).flat())].sort((a, b) => a - b);
  const sharing = (l, hz) => Object.keys(l.peaks).filter((k) => l.peaks[k].includes(hz));
  const unitOf = (l) => (l.what ? l.what : l.unit);
  const words = (l, id) => {
    const v = l.values[id];
    if (l.peaks) return l.peaks[id] ? (l.peaks[id].includes(st.note) ? `the ${st.note} Hz note fits` : `the ${st.note} Hz note doesn't fit`) : "not worked out";
    if (!v) return l.kind === "calculated" ? "not worked out" : "not tested";
    return v.text || msSpan(v.lo, v.hi, unitOf(l));
  };
  const scaleOf = (l) => heatScale(Object.values(l.values).filter((v) => v.lo != null), { smallest: l.smallest || 0, signed: l.kind === "difference" });
  const classOf = (l, scale, id) => {
    if (l.peaks) return !l.peaks[id] ? "none" : l.peaks[id].includes(st.note) ? "c4" : "tested";
    const v = l.values[id];
    if (!v) return "none";
    return l.kind === "words" ? `h${v.level * 2}` : `${l.kind === "difference" ? "d" : l.kind === "calculated" ? "c" : "h"}${scale.stepOf(v)}`;
  };

  box.innerHTML = `<h2 id="ms-map-h-${n}">${esc(m.title)}</h2><p class="small muted">${esc(m.note)}</p>
    <div class="ms-controls"><label>Colour it by<select data-ms="layer">${m.layers.map((l) => `<option value="${esc(l.id)}">${l.kind === "calculated" ? "Calculated: " : l.kind === "measured" ? "Measured: " : ""}${esc(l.kind === "calculated" || l.kind === "measured" ? l.label.charAt(0).toLowerCase() + l.label.slice(1) : l.label)}</option>`).join("")}</select></label>
      ${m.views.length > 1 ? `<div class="seg" role="group" aria-label="Show">${m.views.map((v) => `<button class="seg-btn" data-ms-view="${esc(v.id)}">${esc(v.label)}</button>`).join("")}</div>` : ""}
      <label>Go to a part<select data-ms="part"><option value="">Pick one, or tap the drawing</option>${m.parts.map((p) => `<option value="${esc(p.id)}">${esc(p.label)}</option>`).join("")}</select></label>
      <div class="ms-notes" data-ms="notes"></div></div>
    <div class="ms-grid"><div class="ms-draw"><div data-ms="svg"></div><div data-ms="legend"></div></div><div class="ms-side frame" data-ms="side" aria-live="polite"></div></div>
    <details class="ms-table"><summary>The same figures as a table</summary><div data-ms="table"></div></details><div data-ms="why"></div>`;
  const at = (k) => box.querySelector(`[data-ms="${k}"]`);

  const viewOf = (id) => {  // the view a picked part can be seen in, the present one if it can
    const s = partOf(id)?.shape, pts = s && (s.poly || s.line || s.lines[0]);
    const holds = (v) => { const [x, y, w, h] = v.box; return pts.every(([a, b]) => a >= x && a <= x + w && b >= y && b <= y + h); };
    return !pts || holds(m.views.find((v) => v.id === st.view)) ? st.view : (m.views.find(holds)?.id || st.view);
  };
  // A part's spoken name always holds the words drawn on it, so that speech control can find it.
  const named = (p, drawn, said) => { const name = `${p.label}: ${said}`; return name.toLowerCase().includes(drawn.toLowerCase()) ? name : `${drawn}. ${name}`; };
  function svg(l, scale) {
    const view = m.views.find((v) => v.id === st.view), [x, y, w, h] = view.box, width = Math.max(280, at("svg").clientWidth || 700), u = w / width;  // u: map units in one screen pixel
    const pts = (ps) => ps.map((p) => p.join(",")).join(" ");
    const draw = (s, cls, extra = "") => {
      const lines = s.lines || (s.line ? [s.line] : null);
      return lines ? lines.map((ln) => `<polyline points="${pts(ln)}" class="${cls} ms-line" style="stroke-width:${Math.max(s.w, 5 * u)}" ${extra}/>`).join("") : `<polygon points="${pts(s.poly)}" class="${cls}" ${extra}/>`;
    };
    const back = (m.back || []).map((s) => (s.poly ? `<polygon points="${pts(s.poly)}" class="ms-back"/>` : `<polyline points="${pts(s.line)}" class="ms-ground"/>`)).join("") + (m.outline || []).map((s) => `<polygon points="${pts(s.poly)}" class="ms-outline"/>`).join("");
    const shapes = m.parts.map((p) => {
      const c = classOf(l, scale, p.id), s = p.shape, flat = s.poly || s.line || s.lines[0], all = s.lines ? s.lines.flat() : flat;
      if (all.every((q) => q[0] <= x) || all.every((q) => q[0] >= x + w) || all.every((q) => q[1] <= y) || all.every((q) => q[1] >= y + h)) return "";  // outside this drawing: nothing to see, tap or tab to
      const xs = flat.map((q) => q[0]), ys = flat.map((q) => q[1]), bw = Math.max(...xs) - Math.min(...xs), bh = Math.max(...ys) - Math.min(...ys);
      const v = l.values[p.id], label = l.peaks ? (p.short || p.label) : v?.lo != null ? `${p.short ? `${p.short}: ` : ""}${msSpan(v.lo, v.hi, "", 3)}` : p.short || (m.back.length ? "" : p.label);
      const fits = s.poly && label && label.length * 6.6 * u < bw && 15 * u < bh;
      const cx = (Math.max(...xs) + Math.min(...xs)) / 2, cy = (Math.max(...ys) + Math.min(...ys)) / 2;
      const wide = s.poly ? `<polygon points="${pts(s.poly)}" class="ms-hit" style="stroke-width:${Math.max(0, 24 * u - Math.min(bw, bh))}"/>` : (s.lines || [s.line]).map((ln) => `<polyline points="${pts(ln)}" class="ms-hit" style="stroke-width:${24 * u}"/>`).join("");
      return `<g class="ms-part${st.part === p.id ? " on" : ""}${p.approx ? " approx" : ""}" data-part="${esc(p.id)}" tabindex="0" role="button" aria-pressed="${st.part === p.id}" aria-label="${esc(named(p, fits ? label : "", words(l, p.id)))}">${s.poly ? "" : draw(s, "ms-casing")}${draw(s, `ms-fill ms-${c}`)}${wide}
        ${fits ? `<text x="${cx}" y="${cy + 4.4 * u}" text-anchor="middle" class="ms-lbl ms-on-${c}" style="font-size:${12.5 * u}px">${esc(label)}</text>` : ""}</g>`;
    }).join("");
    const bar = m.scale_m?.[st.view], bx = x + 10 * u, by = y + h - 12 * u;
    const furniture = `${bar ? `<g class="ms-scale"><line x1="${bx}" x2="${bx + bar}" y1="${by}" y2="${by}" style="stroke-width:${2 * u}"/><text x="${bx}" y="${by - 6 * u}" style="font-size:${12 * u}px">${bar} m</text></g>` : ""}
      ${m.ends ? `<text class="ms-end" x="${x + 6 * u}" y="${y + 16 * u}" style="font-size:${13 * u}px">${esc(m.ends[0])}</text><text class="ms-end" text-anchor="end" x="${x + w - 6 * u}" y="${y + 16 * u}" style="font-size:${13 * u}px">${esc(m.ends[1])}</text>` : ""}
      ${(m.captions || []).map((c) => `<text class="ms-end" text-anchor="middle" x="${c.x}" y="${c.y}" style="font-size:${Math.min(13 * u, w / 27)}px">${esc(c.text)}</text>`).join("")}`;
    return `<svg class="ms-svg" viewBox="${x} ${y} ${w} ${h}" role="group" aria-label="${esc(`${m.title}. ${l.label}. Each part is a button.`)}"><defs><pattern id="ms-hatch-${n}" patternUnits="userSpaceOnUse" width="${7 * u}" height="${7 * u}" patternTransform="rotate(45)"><rect width="${7 * u}" height="${7 * u}" class="ms-hatch-bg"/><line y2="${7 * u}" class="ms-hatch" style="stroke-width:${2.4 * u}"/></pattern></defs>
      <g style="--hatch:url(#ms-hatch-${n})">${back}${shapes}${furniture}</g></svg>`;
  }

  function legend(l, scale) {
    const none = `<li><span class="ms-key ms-key-none"></span>${l.kind === "calculated" ? "Not worked out" : "Not tested"}</li>`;
    if (l.peaks) return `<ul class="ms-legend"><li><span class="ms-key ms-c4"></span>The ${st.note} Hz note fits</li><li><span class="ms-key ms-tested"></span>It doesn't</li>${none}</ul>`;
    if (l.kind === "words") return `<ul class="ms-legend">${l.levels.map(([k, t]) => `<li><span class="ms-key ms-h${k * 2}"></span>${esc(t)}</li>`).join("")}${none}</ul>`;
    const cls = l.kind === "difference" ? "d" : l.kind === "calculated" ? "c" : "h", unit = l.unit ? ` ${l.unit}` : "";
    const steps = l.kind === "difference" ? [[0, "Well below the sum"], [1, "Below"], [2, `Within ${l.smallest}${unit}: too close to call`], [3, "Above"], [4, "Well above the sum"]] : scale.steps.map((s) => [s.step, `${msSpan(s.lo, s.hi, "", 3)}${unit}`]);
    return `<ul class="ms-legend">${steps.map(([k, t]) => `<li><span class="ms-key ms-${cls}${k}"></span>${esc(t)}</li>`).join("")}${none}${Object.values(l.values).some((v) => v.lo !== v.hi) ? `<li class="muted">Ranges that overlap share a colour</li>` : ""}</ul>`;
  }

  function side(l) {
    const p = partOf(st.part), sized = m.dims.filter((s) => !l.sources?.some((x) => x.title === s.title));
    const sources = `<p class="small muted">${l.sources?.length ? `Figures: ${l.sources.map((s) => msLink(s)).join("; ")}.` : ""}${sized.length ? ` Sizes: ${sized.map((s) => msLink(s)).join("; ")}.` : ""}</p>`;
    const general = `<p>${msChip(...(l.kind === "calculated" ? MS_KIND.calculated : l.kind === "difference" ? ["Measured minus calculated", "var(--ms-calculated)"] : l.kind === "words" ? ["Described in words", "var(--g-untestable)"] : MS_KIND.measured))}${l.mixed ? ` ${msChip("Mixed methods", "var(--g-speculative)")}` : ""}</p><p class="small">${esc(l.note)}</p>${l.error ? `<p class="small"><strong>How sure?</strong> ${esc(l.error)}</p>` : ""}${sources}`;
    if (!p) return `<h3>${esc(l.label)}</h3>${general}<p class="small muted">Tap a part to see its figures.</p>`;
    const v = l.values[p.id];
    const rows = l.peaks?.[p.id] ? `Notes that fit it: ${l.peaks[p.id].join(", ")} Hz` : v?.n ? `From ${msMany(v.n, l.id === "speed" ? "block" : "point")}` : v?.tests ? `From ${msMany(v.tests, "test")}` : "";
    return `<h3>${esc(p.label)}</h3><p class="ms-big">${esc(msCap(words(l, p.id)))}</p>${rows ? `<p class="small">${esc(rows)}.</p>` : ""}${v && msDoubt(v) ? `<p class="small flag">${msDoubt(v)}</p>` : ""}${p.approx ? `<p class="small muted">Placed or sized roughly on this drawing.</p>` : ""}
      <h4>${esc(l.label)}</h4>${general}`;
  }

  function table(l) {
    return `<div class="table-scroll" tabindex="0" role="group" aria-label="Table; scrolls sideways if it doesn't fit"><table class="matches"><thead><tr><th>Part</th>${m.layers.filter((x) => !x.peaks).map((x) => `<th>${esc(x.label)}${x.unit ? ` (${esc(x.unit)})` : ""}${x.kind === "calculated" ? ", calculated" : ""}</th>`).join("")}</tr></thead>
      <tbody>${m.parts.map((p) => `<tr><td>${esc(p.label)}</td>${m.layers.filter((x) => !x.peaks).map((x) => { const v = x.values[p.id]; return `<td>${v ? `${esc(v.text || msSpan(v.lo, v.hi))}${msDoubt(v) ? `<br><span class="small muted">${msDoubt(v)}</span>` : ""}` : `<span class="muted">${x.kind === "calculated" ? "Not worked out" : "Not tested"}</span>`}</td>`; }).join("")}</tr>`).join("")}</tbody></table></div>`;
  }

  function draw({ keepFocus = false } = {}) {
    const l = layer(), scale = scaleOf(l), d = diffOf(l);
    if (l.peaks && st.note == null) st.note = notesOf(l).reduce((a, b) => (sharing(l, b).length > sharing(l, a).length ? b : a));
    at("svg").innerHTML = svg(l, scale);
    at("legend").innerHTML = legend(l, scale);
    at("side").innerHTML = side(l);
    at("part").value = st.part || "";
    box.querySelectorAll("[data-ms-view]").forEach((b) => b.setAttribute("aria-pressed", b.dataset.msView === st.view));
    at("notes").innerHTML = l.peaks ? `<div role="group" aria-label="${esc(m.measured.label)}. Pick a note"><p class="small">${msChip("Measured", "var(--ms-measured)")} The average over the six rooms has these notes, in Hz. Pick one to see which rooms it fits.</p>${notesOf(l).map((hz) => `<button class="ms-note" data-note="${hz}" aria-pressed="${hz === st.note}">${hz}<i class="visually-hidden"> Hz, fits </i><span>${sharing(l, hz).length}</span><i class="visually-hidden"> ${sharing(l, hz).length === 1 ? "room" : "rooms"}</i></button>`).join("")}</div>` : "";
    if (keepFocus) box.querySelector(keepFocus)?.focus();
  }
  function whole() {
    const l = layer(), d = diffOf(l);
    draw();
    at("table").innerHTML = table(l);
    at("why").innerHTML = d ? `<details class="ms-why-box"><summary>Why might it differ? <span class="small muted">${msMany(d.why.length, "idea")}</span></summary>${msFacts(d)}${msWhy(d)}</details>` : "";
  }
  at("layer").addEventListener("change", (e) => { st.layer = e.target.value; whole(); });
  at("part").addEventListener("change", (e) => { st.part = e.target.value || null; st.view = viewOf(st.part); draw(); });
  box.addEventListener("click", (e) => {
    const view = e.target.closest("[data-ms-view]"), note = e.target.closest("[data-note]"), part = e.target.closest("[data-part]");
    if (view) { st.view = view.dataset.msView; draw(); }
    else if (note) { st.note = Number(note.dataset.note); draw({ keepFocus: `[data-note="${note.dataset.note}"]` }); }
    else if (part) pick(part.dataset.part);
  });
  box.addEventListener("keydown", (e) => {
    const part = e.target.closest?.("[data-part]");
    if (part && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); pick(part.dataset.part); }
  });
  const pick = (id) => { st.part = st.part === id ? null : id; draw({ keepFocus: `[data-part="${id}"]` }); };
  box.addEventListener("pointerover", (e) => {
    const g = e.target.closest?.("[data-part]"), tip = $("tip");
    if (!g || e.pointerType === "touch") { tip.hidden = true; return; }
    tip.innerHTML = `<strong>${esc(partOf(g.dataset.part).label)}</strong>${esc(msCap(words(layer(), g.dataset.part)))}`;
    tip.hidden = false;
    tip.style.left = `${Math.min(e.clientX + 14, innerWidth - 270)}px`; tip.style.top = `${e.clientY + 16}px`;
  });
  box.addEventListener("pointerleave", () => { $("tip").hidden = true; });
  let seen = 0;
  new ResizeObserver(() => { const w = at("svg")?.clientWidth; if (w && Math.abs(w - seen) > 8) { seen = w; draw(); } }).observe(at("svg"));
  whole();
}

/* ---------- Stones ---------- */
const msFigure = (v, unit) => (v ? `${esc(msSpan(v.low, v.high, unit ?? msUnit(v.unit)))}${v.estimate ? ` <span class="ms-est" title="${esc(v.label)}">estimate</span>` : ""}${v.quoted || !v.checked ? ` <span class="ms-doubt">${[v.quoted && "quoted", !v.checked && "not re-checked"].filter(Boolean).join(", ")}</span>` : ""}` : `<span class="muted">Not known</span>`);
/* How far a figure was checked, in words: nothing to add when it was read in its own source and confirmed by a second reader. */
const msDoubts = (x) => [x.basis === "secondhand" ? "Quoted from another work" : x.basis === "abstract" ? "Only the summary of the study was read" : "", x.check === "unconfirmed" ? "Not re-checked yet" : ""].filter(Boolean);
const msDoubt = (x) => (msDoubts(x).length ? `${msDoubts(x).join(". ")}.` : "");
const msEstimate = (w) => (w?.estimate ? ` <span class="ms-est" title="${esc(w.note)}">estimate</span>` : "");
const msLoss = (w) => (w?.per_1000_years ? `${esc(msLossSpan(w.per_1000_years))}${msEstimate(w)}` : `<span class="muted">Not known</span>`);
async function msStones() {
  const d = await api("/api/materials");
  paint(`<div class="page ms"><h1 class="title" tabindex="-1" style="margin-top:26px">Stones and metals</h1>
    <p class="lede">What the builders used, and how heavy and strong it is. A stone nobody has tested borrows figures from its nearest tested relatives, marked "estimate". ${MS_NO_GRADE}</p>
    ${msTabs("stones")}<div class="ms-find"><label>Find a stone or metal<input id="ms-q" type="search" autocomplete="off" placeholder="Granite, Aswan, copper ..."></label></div>
    <p class="small muted" id="ms-count" role="status">${msMany(d.total, "material")}, those with figures first, then the most used.</p>
    <div class="table-scroll" tabindex="0" role="group" aria-label="Table; scrolls sideways if it doesn't fit"><table class="matches ms-stones"><thead><tr><th>Material</th><th>Density, g/cm³</th><th>Crushing strength, MPa</th><th>Soaked, MPa</th><th>Weather takes in 1,000 years</th><th>Used at</th></tr></thead>
      <tbody id="ms-list">${d.items.map((m) => `<tr data-find="${esc(`${m.name} ${m.rock}`.toLowerCase())}"><td><a href="#/measurements/stone/${encodeURIComponent(m.id)}">${esc(m.name)}</a></td><td>${msFigure(m.density, "")}</td><td>${msFigure(m.crush, "")}</td><td>${msFigure(m.crush_wet, "")}</td><td>${msLoss(m.wear)}</td><td>${m.sites || `<span class="muted">0</span>`}</td></tr>`).join("")}</tbody></table></div>
    <p class="small muted">1 MPa is the weight of about 100 tonnes on a square metre. Wear figures are 90% ranges for stone in the open, all of them estimates from the wear of dated buildings and rock faces; a place's own rain shifts them a little. "Quoted" means the figure was read in another work, not in the original; "not re-checked" means no second reader has confirmed it yet.</p></div>`);
  $("ms-q").addEventListener("input", () => {
    const words = $("ms-q").value.toLowerCase().split(/\s+/).filter(Boolean);
    let n = 0;
    document.querySelectorAll("#ms-list > tr").forEach((tr) => { tr.hidden = !words.every((w) => tr.dataset.find.includes(w)); n += !tr.hidden; });
    $("ms-count").textContent = n ? `${msMany(n, "material")}.` : "No material matches. Try fewer words.";
  });
}

const MS_PROP = { bulk_density: "Density", grain_density: "Density of the grains", porosity: "Pores", ucs_dry: "Crushing strength, dry", ucs_saturated: "Crushing strength, soaked", ucs: "Crushing strength", tensile_dry: "Pulling strength, dry",
  tensile_saturated: "Pulling strength, soaked", flexural_dry: "Bending strength, dry", flexural_saturated: "Bending strength, soaked", youngs_modulus: "Stiffness", p_wave: "Speed of sound waves", mohs: "Hardness (Mohs)", abrasion: "Wear by rubbing",
  thermal_expansion: "Swelling with heat", water_absorption: "Water it takes up", hardness_vickers: "Hardness (Vickers)", unit_weight: "Weight per volume", specific_gravity: "Density against water" };
const MS_MATCH = { quarry: "That quarry's stone", monument: "Taken from the monument", artefact: "Taken from an object", formation: "Same rock unit", other_quarry: "Stone from elsewhere", generic: "General figure", element: "The pure metal", alloy: "The alloy", mineral: "The mineral" };
const MS_WALLS = ["greywacke", "quartzite", "silcrete", "laterite", "conglomerate", "schist", "mudbrick", "chalk", "mortar"];  // built with, but with no wear record: your own rate only
async function msStone(id) {
  const m = await api(`/api/materials/${encodeURIComponent(id)}`);
  const src = (k) => msLink(m.sources[k]);
  const lim = (k, label) => `<div><dt>${label}</dt><dd>${msFigure(m.limits[k])}${m.limits[k]?.estimate ? `<br><span class="small muted">${esc(m.limits[k].label)}</span>` : ""}</dd></div>`;
  const bent = (k) => ({ pull: "Pulling strength", "bend and pull": "Bending and pulling strength" }[m.limits[k]?.test] || "Bending strength");
  const w = m.wear, pulled = Object.values(m.limits).some((v) => v?.test === "pull");
  paint(`<div class="page ms"><p class="small" style="margin:22px 0 0"><a href="#/measurements/stones">All stones and metals</a></p>
    <h1 class="title" tabindex="-1" style="margin-top:6px">${esc(m.name)}</h1>
    <p class="site-meta"><span>${esc(msCap(m.rock.replace(/_/g, " ")))}</span>${m.quarry ? `<span>${esc(m.quarry)}</span>` : ""}<span>${msMany(m.own_tests, "test figure")} of its own</span></p>
    ${m.note ? `<p class="lede" style="max-width:72ch">${esc(m.note)}</p>` : ""}
    <section class="site-facts frame"><dl><div><dt>Density</dt><dd>${msFigure(m.density)}${m.density?.estimate ? `<br><span class="small muted">${esc(m.density.label)}</span>` : ""}</dd></div>
      ${lim("crush_dry", "Crushing strength, dry")}${lim("crush_wet", "Crushing strength, soaked")}${lim("bend_dry", `${bent("bend_dry")}, dry`)}${lim("bend_wet", `${bent("bend_wet")}, soaked`)}
      <div><dt>Weather takes in 1,000 years</dt><dd>${msLoss(w)}<br><span class="small muted">${esc(w.note)}${w.kind ? " A place's own rain shifts it a little." : ""}</span></dd></div></dl>${pulled ? `<p class="small muted">Pulling strength: a disc of stone split in tension. No bending test is on file; stone usually takes somewhat more in bending.</p>` : ""}</section>
    ${w.kind || MS_WALLS.includes(m.rock) ? `<div class="decoder-actions"><a class="btn ghost small" href="#/measurements/wear/${encodeURIComponent(id)}">${w.kind ? "Work out its wear or age" : "Work out its wear with your own rate"}</a></div>` : ""}
    ${m.rows.length ? `<section class="block wide-block" style="margin-top:28px"><h2>Every test on file</h2><div class="table-scroll" tabindex="0" role="group" aria-label="Table; scrolls sideways if it doesn't fit"><table class="matches"><thead><tr><th>What</th><th>Figure</th><th>Sample</th><th>Source</th><th>Checked</th></tr></thead><tbody>
      ${m.rows.map((r) => `<tr><td>${esc(MS_PROP[r.p] || r.p)}</td><td>${esc(msSpan(r.min ?? r.typ, r.max ?? r.typ))} ${esc(msUnit(r.unit)) || `<span class="error">no unit printed</span>`}${r.typ != null && r.min != null ? `<br><span class="small muted">middle ${msNum(r.typ, 4)}</span>` : ""}</td>
        <td class="small">${esc(MS_MATCH[r.match] || r.match)}${r.n ? `, ${msMany(r.n, "piece")}` : ""}${r.cond ? `<br><span class="muted">${esc(r.cond)}</span>` : ""}</td><td class="small">${src(r.src)}${r.basis === "secondhand" ? `<br><span class="muted">Quoted from another work</span>` : ""}</td><td class="small">${esc(MS_CHECK[r.check])}</td></tr>`).join("")}</tbody></table></div></section>` : `<p class="empty">No test of this material itself is on file.${m.stand_ins.length ? ` Its figures are borrowed from: ${m.stand_ins.map((s) => `<a href="#/measurements/stone/${encodeURIComponent(s.id)}">${esc(s.name)}</a>`).join(", ")}.` : ""}</p>`}
    ${m.composition.length ? `<section class="block wide-block"><h2>What it is made of</h2>${m.composition.map(msComposition(src)).join("")}</section>` : ""}
    ${m.sites.length ? `<section class="block"><h2>Used at</h2><ul>${m.sites.map((s) => `<li>${esc(s.name)}${s.role ? ` <span class="small muted">${esc(s.role)}</span>` : ""}</li>`).join("")}</ul></section>` : ""}</div>`);
}
const msComposition = (src) => (c) => {
  const flat = (v) => (Array.isArray(v) ? v.join(" to ") : v && typeof v === "object" ? Object.entries(v).map(([k, x]) => `${k} ${flat(x)}`).join(", ") : v);
  const entries = Array.isArray(c.values) ? c.values.map((v) => ["", v]) : Object.entries(c.values);
  const kind = String(c.kind).replace(/_/g, " ").replace("wt%", "by weight, %").replace("vol%", "by volume, %").replace("area%", "by area, %");
  return `<p><strong>${esc(msCap(kind))}:</strong> ${entries.map(([k, v]) => esc(`${k} ${flat(v)}`.trim())).join("; ")}. <span class="small muted">${c.cond ? `${esc(msCap(c.cond))}. ` : ""}${src(c.src)}. ${esc(MS_CHECK[c.check])}.</span></p>`;
};

/* ---------- Wear and age ---------- */
const msParseYear = (t) => { const s = String(t || "").trim().replace(/,/g, ""); let m = s.match(/^(\d+)\s*(?:BC|BCE)$/i); if (m) return -Number(m[1]); m = s.match(/^(?:AD|CE)?\s*(\d+)\s*(?:AD|CE)?$/i); if (m) return Number(m[1]); m = s.match(/^-(\d+)$/); return m ? -Number(m[1]) : null; };
async function msWear(stone) {
  const [info, stones] = await Promise.all([api("/api/erosion"), api("/api/materials")]);
  const sphinx = info.presets[0], blank = { stone: stone || "", rate_class: "", region: "", process: "any", end_year: 2026, exposure: [], rain: [], starts: [{ year: -2500, label: "Later date", side: "mainstream" }, { year: -7000, label: "Older date", side: "alternative" }] };
  const usable = stones.items.filter((m) => m.wear.per_1000_years).sort((a, b) => a.name.localeCompare(b.name));
  const unrated = stone && !usable.some((m) => m.id === stone) && stones.items.find((m) => m.id === stone);
  if (unrated) Object.assign(blank, { stone: "", rate: true, measured_note: `No field record of wear is on file for ${unrated.name}, so give your own rate, in mm in 1,000 years.` });
  paint(`<div class="page ms"><h1 class="title" tabindex="-1" style="margin-top:26px">Wear and age</h1>
    <p class="lede">How much would weather take from a stone since a given date? And if you know the loss, which dates suit it? Try both chronologies side by side. ${MS_NO_GRADE}</p>
    ${msTabs("wear")}
    <aside class="frame ms-record"><h2>How far to trust it</h2><p id="mw-record"></p><details><summary>See the ${info.validation.total} tests of other structures</summary>${msRecord(info.validation)}</details></aside>
    <div class="decoder-actions"><button class="btn ghost small" data-preset="sphinx">Load the Sphinx example</button><button class="btn ghost small" data-preset="blank">Start from scratch</button></div>
    <form class="frame ms-form" id="ms-form" novalidate></form>
    <div id="ms-out" role="region" aria-label="Result" tabindex="-1"></div>
    <section class="block" style="margin-top:28px"><h2>How it is worked out</h2><p>${esc(info.about.plain)}</p><p>${esc(info.about.better_method)}</p><ul>${info.about.limits.map((x) => `<li>${esc(x)}</li>`).join("")}</ul><p>${esc(info.about.class_notes)}</p>
      <details><summary>The ${info.rates.length} field records</summary>${msRates(info.rates)}</details></section></div>`);
  if (isPreview()) {  // the wear sums need the app
    $("ms-form").outerHTML = needsApp("Working out the wear for your own dates and stones");
    document.querySelectorAll("[data-preset]").forEach((b) => b.remove());
    $("mw-record").textContent = [info.record.text, info.classes.find((c) => c.id === "soft_limestone")?.record].filter(Boolean).join(" ");
    return;
  }
  let preset = null;
  const opt = (rows, sel) => rows.map(([v, n]) => `<option value="${esc(v)}" ${v === sel ? "selected" : ""}>${esc(n)}</option>`).join("");
  const said = (t) => `<span class="ms-cell-l" aria-hidden="true">${t}</span>`;  // the column's name, shown where a phone stacks the cells
  const cell = (k, v, label, cls = "") => `<td class="${cls}">${said(esc(label.replace(/, (percent|mm a year)$/, (_, u) => (u === "percent" ? ", %" : ", mm"))))}<input data-f="${k}" value="${esc(v ?? "")}" aria-label="${esc(label)}" class="${cls}" autocomplete="off"></td>`;
  const drop = `<td><button type="button" class="btn ghost small" data-ms-drop aria-label="Remove this row">Remove</button></td>`;
  const ROWS = {
    starts: (r = {}) => `<tr>${cell("year", r.year != null ? msYear(r.year) : "", "Starting date", "yr")}${cell("label", r.label, "Whose date", "long")}<td>${said("Side")}<select data-f="side" aria-label="Side">${opt([["", "No side"], ["alternative", "Alternative"], ["mainstream", "Mainstream"]], r.side || "")}</select></td>${drop}</tr>`,
    exposure: (r = {}) => `<tr>${cell("from", r.from != null ? msYear(r.from) : "", "From", "yr")}${cell("to", r.to != null ? msYear(r.to) : "", "To", "yr")}${cell("low", r.low != null ? Math.round(r.low * 100) : "", "Lowest share in the open, percent")}${cell("high", r.high != null ? Math.round(r.high * 100) : "", "Highest share in the open, percent")}${drop}</tr>`,
    rain: (r = {}) => `<tr>${cell("from", r.from != null ? msYear(r.from) : "", "From", "yr")}${cell("to", r.to != null ? msYear(r.to) : "", "To", "yr")}${cell("low", r.low, "Low rain, mm a year")}${cell("typical", r.typical, "Typical rain, mm a year")}${cell("high", r.high, "High rain, mm a year")}${drop}</tr>`,
  };
  const table = (k, heads, rows, add) => `<div class="table-scroll ms-rows"><table class="ms-edit" data-rows="${k}"><thead><tr>${heads.map((h) => `<th>${h}</th>`).join("")}<th><span class="visually-hidden">Remove</span></th></tr></thead><tbody>${rows.map(ROWS[k]).join("")}</tbody></table></div><button type="button" class="btn ghost small" data-ms-add="${k}">${add}</button>`;
  function form(p) {
    preset = p;
    const rain = p.region ? info.climates.find((c) => c.id === p.region)?.slices || [] : p.rain;
    $("ms-form").innerHTML = `<h2>${esc(p.name || "Your own question")}</h2>${p.trial_note || p.measured_note ? `<p class="small">${esc(p.trial_note ? `${p.trial_note} Type a loss of your own to test it instead.` : p.measured_note)}</p>` : ""}
      <div class="form-grid"><label>Stone<select id="mw-stone"><optgroup label="Kinds of stone">${opt(info.classes.map((c) => [`class:${c.id}`, `${c.name} (${msMany(c.records, "record")})`]), p.stone ? "" : p.rate_class ? `class:${p.rate_class}` : "")}</optgroup><optgroup label="Stones on file">${opt(usable.map((m) => [m.id, m.name]), p.stone)}</optgroup><option value="own" ${p.rate ? "selected" : ""}>My own rate</option></select></label>
        <label id="mw-rate-box" hidden>Your rate, mm in 1,000 years<span class="ms-two"><input id="mw-rate-lo" inputmode="decimal" aria-label="Lowest rate" placeholder="low"><input id="mw-rate-hi" inputmode="decimal" aria-label="Highest rate" placeholder="high"></span></label>
        <label>Rain history<select id="mw-region">${opt([["", "None, or my own below"], ...info.climates.map((c) => [c.id, c.name])], p.region)}</select></label>
        <label>What wears it<select id="mw-process">${opt([["any", "Any weather: salt, heat, wind and rain"], ["rain", "Mostly rain (the case that favours rain)"]], p.process)}</select></label>
        <label>Rain gathered from uphill, times<input id="mw-runoff" inputmode="decimal" value="1"></label>
        <label>Wear while buried, % of open wear<input id="mw-buried" inputmode="decimal" value="0"></label>
        <label>Loss reached by<input id="mw-end" value="${esc(msYear(p.end_year))}"></label>
        <label>Measured loss, mm<span class="ms-two"><input id="mw-lo" inputmode="decimal" aria-label="Lowest measured loss" placeholder="low"><input id="mw-hi" inputmode="decimal" aria-label="Highest measured loss" placeholder="high"></span></label></div>
      <p class="small muted">${esc(info.about.runoff)}</p><p class="small muted">${esc(info.about.burial)}</p>
      <h3>Starting dates to compare</h3>${table("starts", ["Date", "Whose", "Side"], p.starts, "Add a date")}
      <details class="ms-adv"><summary>Time in the open <span class="small muted">${p.exposure.length ? msMany(p.exposure.length, "period") : "always, unless you add periods"}</span></summary>${p.exposure_note ? `<p class="small muted">${esc(p.exposure_note)}</p>` : ""}${table("exposure", ["From", "To", "Least open, %", "Most open, %"], p.exposure, "Add a period")}</details>
      <details class="ms-adv"><summary>Rain through time <span class="small muted" id="mw-rain-n">${rain.length ? msMany(rain.length, "period") : "none"}</span></summary><div id="mw-rain">${table("rain", ["From", "To", "Low", "Typical", "High"], rain, "Add a period")}</div><div id="mw-rain-src" class="small muted">${msRainNote(info, p.region)}</div></details>
      <div class="decoder-actions"><button class="btn solid" type="submit">Work it out</button><span id="mw-status" role="status" class="small"></span></div>`;
    const ownRate = () => {
      const v = $("mw-stone").value, kind = v.startsWith("class:") ? v.slice(6) : usable.find((m) => m.id === v)?.wear.kind;
      $("mw-rate-box").hidden = v !== "own";
      $("mw-record").textContent = info.classes.find((c) => c.id === kind)?.record || "With your own rate, the app has nothing to test it against.";
    };
    $("mw-stone").addEventListener("change", ownRate);
    ownRate();
    $("mw-region").addEventListener("change", (e) => {
      const slices = info.climates.find((c) => c.id === e.target.value)?.slices || [];
      $("mw-rain").querySelector("tbody").innerHTML = slices.map(ROWS.rain).join("");
      $("mw-rain-n").textContent = slices.length ? msMany(slices.length, "period") : "none";
      $("mw-rain-src").innerHTML = msRainNote(info, e.target.value);
    });
  }
  const num = (id, what, { blank = null, min = -Infinity } = {}) => {
    const t = $(id).value.trim().replace(/,/g, "").replace(/%$/, "");
    if (!t) return blank;
    if (!Number.isFinite(Number(t)) || Number(t) < min) throw Object.assign(new Error(`${what} should be a number${min >= 0 ? ", 0 or more" : ""}.`), { field: id });
    return Number(t);
  };
  const year = (el, what) => { const y = msParseYear(el.value); if (/^\D*0+\D*$/.test(el.value)) throw Object.assign(new Error(`There is no year 0: 1 BC comes right before AD 1.`), { el }); if (y == null) throw Object.assign(new Error(`${what} should look like 2500 BC or AD 1925.`), { el }); return y; };
  const inOrder = (a, b, what, at) => { if (a != null && b != null && a > b) throw Object.assign(new Error(`${what}: put the lower number first.`), typeof at === "string" ? { field: at } : { el: at }); };
  function read() {
    const rows = (k) => [...$("ms-form").querySelectorAll(`[data-rows="${k}"] tbody tr`)].map((tr) => Object.fromEntries([...tr.querySelectorAll("[data-f]")].map((x) => [x.dataset.f, x])));
    const cellNum = (el, what) => { const t = el.value.trim().replace(/,/g, "").replace(/%$/, ""); if (!t || !Number.isFinite(Number(t))) throw Object.assign(new Error(`${what} should be a number.`), { el }); return Number(t); };
    const stoneV = $("mw-stone").value, q = { process: $("mw-process").value, runoff: num("mw-runoff", "Gathered rain", { blank: 1, min: 0 }), buried_share: num("mw-buried", "Wear while buried", { blank: 0, min: 0 }) / 100, end_year: year($("mw-end"), "The end date") };
    if (stoneV === "own") { q.rate = [num("mw-rate-lo", "Your lowest rate", { min: 0 }), num("mw-rate-hi", "Your highest rate", { min: 0 })]; if (q.rate.includes(null)) throw Object.assign(new Error("Give your own rate as two numbers."), { field: "mw-rate-lo" }); inOrder(q.rate[0], q.rate[1], "Your own rate", "mw-rate-lo"); }
    else if (stoneV.startsWith("class:")) q.rate_class = stoneV.slice(6); else q.stone = stoneV;
    q.starts = rows("starts").map((r) => ({ year: year(r.year, "Each date"), label: r.label.value.trim() || null, side: r.side.value || null }));
    q.exposure = rows("exposure").map((r) => ({ from: year(r.from, "Each period"), to: year(r.to, "Each period"), low: cellNum(r.low, "The share in the open") / 100, high: cellNum(r.high, "The share in the open") / 100 }));
    rows("exposure").forEach((r) => inOrder(cellNum(r.low, "The share"), cellNum(r.high, "The share"), "The share in the open", r.low));
    q.rain = rows("rain").map((r) => ({ from: year(r.from, "Each period"), to: year(r.to, "Each period"), low: cellNum(r.low, "Rain"), typical: cellNum(r.typical, "Rain"), high: cellNum(r.high, "Rain") }));
    rows("rain").forEach((r) => { inOrder(cellNum(r.low, "Rain"), cellNum(r.typical, "Rain"), "Rain", r.low); inOrder(cellNum(r.typical, "Rain"), cellNum(r.high, "Rain"), "Rain", r.typical); });
    if (!q.starts.length) throw Object.assign(new Error("Add at least one starting date."), { el: $("ms-form").querySelector('[data-ms-add="starts"]') });
    const lo = num("mw-lo", "The measured loss", { min: 0 }), hi = num("mw-hi", "The measured loss", { min: 0 });
    inOrder(lo, hi, "The measured loss", "mw-lo");
    if (lo === 0 || hi === 0) throw Object.assign(new Error("The measured loss needs to be more than 0."), { field: "mw-lo" });
    if (lo != null || hi != null) q.measured_mm = [lo ?? hi, hi ?? lo];
    else if (preset.trial_losses_mm) q.trial_mm = preset.trial_losses_mm;
    return q;
  }
  async function work(show = true) {
    const st = $("mw-status"), current = latest("wear");
    let q;
    st.textContent = "Working it out.";
    try { q = read(); } catch (err) {
      const el = err.el || $(err.field);
      if (!el) throw err;
      el.id ||= `mw-x${Math.round(performance.now())}`;
      el.closest("details")?.setAttribute("open", "");
      return fieldError(el.id, "mw-status", err.message);
    }
    try {
      const r = await api("/api/erosion", { method: "POST", body: JSON.stringify(q) });
      if (!current()) return;
      st.textContent = "Done. The result is below.";
      $("mw-record").textContent = r.validation.text;
      $("ms-out").innerHTML = msWearResult(r, preset);
      if (show) { $("ms-out").scrollIntoView({ block: "start", behavior: reduced() ? "auto" : "smooth" }); $("ms-out").focus({ preventScroll: true }); }
    } catch (err) { if (current()) st.innerHTML = `<span class="error">${esc(err.message)}</span>`; }
  }
  $("ms-form").addEventListener("submit", (e) => { e.preventDefault(); work(); });
  $("ms-form").addEventListener("click", (e) => {
    const add = e.target.closest("[data-ms-add]"), rm = e.target.closest("[data-ms-drop]");
    if (add) { const body = $("ms-form").querySelector(`[data-rows="${add.dataset.msAdd}"] tbody`); body.insertAdjacentHTML("beforeend", ROWS[add.dataset.msAdd]()); body.lastElementChild.querySelector("input").focus(); }
    if (rm) { const next = rm.closest("table"); rm.closest("tr").remove(); (next.querySelector("[data-ms-drop]") || next.parentElement.nextElementSibling).focus(); }
  });
  document.querySelectorAll("[data-preset]").forEach((b) => b.addEventListener("click", () => { form(b.dataset.preset === "sphinx" ? sphinx : blank); $("ms-out").innerHTML = ""; if (b.dataset.preset === "sphinx") work(false); $("mw-stone").focus({ preventScroll: true }); }));
  form(stone ? blank : sphinx);
  if (blank.rate) $("mw-status").textContent = "Give your own rate, then work it out.";
  else await work(false);
}
const msRainNote = (info, id) => { const c = info.climates.find((x) => x.id === id); if (!c) return ""; const src = [...new Set(c.slices.map((s) => s.source).filter(Boolean))]; return `${c.note ? `<p>${esc(c.note)}</p>` : ""}${c.evidence?.length ? `<p>Other evidence:</p><ul>${c.evidence.map((e) => `<li>${esc(e.text)} (${esc(e.source.replace(/,? ?https?:\S+/, ""))})</li>`).join("")}</ul>` : ""}<p>${src.length ? `Sources: ${esc(src.join("; "))}. ` : ""}Climate model: ${msLink(info.about.climate_source)}.</p>`; };
const msRecord = (v) => `<div class="table-scroll" tabindex="0" role="group" aria-label="Table; scrolls sideways if it doesn't fit"><table class="matches"><thead><tr><th>Structure</th><th>Age, years</th><th>Measured loss</th><th>What the sums foresaw</th><th>Inside the range?</th></tr></thead><tbody>${v.results.map((r) => `<tr><td>${esc(r.structure)}</td><td>${fmtCount(r.years)}</td><td>${r.measured_mm.low == null ? `up to ${msNum(r.measured_mm.high)}` : msSpan(r.measured_mm.low, r.measured_mm.high)} mm</td><td>${msSpan(r.foreseen_mm.p5, r.foreseen_mm.p95)} mm</td><td>${r.inside ? "Yes" : `<strong>No</strong>, ${msNum(r.times_off, 2)} times ${esc(r.direction)}`}</td></tr>`).join("")}</tbody></table></div><p class="small muted">Each one was foreseen from the other places only. The Great Pyramid isn't in the list: nobody measured a depth there, and its core has stood bare for only about 1,000 years, since the casing came off.</p>`;
const msRates = (rows) => `<div class="table-scroll" tabindex="0" role="group" aria-label="Table; scrolls sideways if it doesn't fit"><table class="matches"><thead><tr><th>Where</th><th>Stone</th><th>mm in 1,000 years</th><th>Years</th><th>Source</th><th>Used</th></tr></thead><tbody>${rows.map((r) => `<tr><td>${esc(r.structure)}<br><span class="small muted">${esc(r.location)}</span></td><td>${esc(r.stone)}</td><td>${r.high == null ? esc(r.statistic || "") : r.low == null ? `up to ${msNum(r.high)}` : msSpan(r.low, r.high)}</td><td>${r.years ? fmtCount(r.years) : ""}</td><td class="small">${msLink(r.source)}<br><span class="muted">${r.basis === "secondhand" ? "Quoted from another work. " : ""}${esc(MS_CHECK[r.check])}.</span>${r.note ? `<br>${esc(r.note)}` : ""}</td><td>${r.fit ? "Yes" : "No"}</td></tr>`).join("")}</tbody></table></div>`;

const msList = (xs) => (xs.length > 1 ? `${xs.slice(0, -1).join(", ")} and ${xs[xs.length - 1]}` : xs.join(""));
const msFit = (f) => (f >= 0.995 ? "100%" : f < 0.01 ? "under 1%" : `${Math.round(f * 100)}%`);
const msAges = (a) => `${msYear(msRound(a.from))}${a.reaches_oldest ? " or earlier" : ""} to ${msYear(msRound(a.to))}`;
const MS_DEEP = "A loss deeper than the middle of every range always leans to the oldest date offered, at any site.";
const MS_SHALLOW = "A loss smaller than the middle of every range always leans to the youngest date offered, at any site.";
/* No loss is known: the same dates against several trial losses, side by side. */
function msTrials(r, most, least) {
  const ts = r.trials, mm = (t) => `${fmtCount(t.loss_mm)} mm`, pick = (test) => msList(ts.filter(test).map(mm));
  const who = (y) => { const s = r.starts.find((x) => x.year === y); return `<strong>${esc(msYear(y))}</strong>${s?.label ? `<br><span class="small muted">${esc(s.label)}</span>` : ""}`; };
  const deep = pick((t) => t.loss_mm > most), shallow = pick((t) => t.loss_mm < least);
  return `<h3>Which date would each loss favour?</h3><p><strong>No loss has been measured here.</strong> These are trial figures, side by side, because the answer turns on the loss you pick. Each share says how well a date fits against the best date of all for that loss.</p>
    <table class="matches ms-trials"><thead><tr><th>Starting date</th>${ts.map((t) => `<th>${mm(t)}</th>`).join("")}</tr></thead><tbody>
      ${r.starts.map((s, i) => `<tr><th scope="row"><span class="ms-swatch" style="--c:${MS_SIDE[s.side]?.[1] || "var(--ink-soft)"}"></span> ${esc(msYear(s.year))}<br><span class="small muted">${esc(s.label || "")}</span></th>${ts.map((t) => `<td>${t.age ? `${msFit(t.starts[i].fit)}<br><span class="small muted">${t.starts[i].inside ? "in range" : "outside"}</span>` : "No fit"}</td>`).join("")}</tr>`).join("")}
      <tr class="ms-favours"><th scope="row">Fits best of these</th>${ts.map((t) => `<td>${t.age ? who(t.favours) : "None"}</td>`).join("")}</tr>
      <tr><th scope="row">All dates in range</th>${ts.map((t) => `<td>${t.age ? esc(msAges(t.age)) : esc(t.age_note)}</td>`).join("")}</tr></tbody></table>
    <p>${esc(r.range_rule)}</p>
    ${shallow || deep ? `<p class="small">Two leans come from the sums and not from the site.${shallow ? ` ${esc(MS_SHALLOW)} Here that is ${shallow}.` : ""}${deep ? ` ${esc(MS_DEEP)} Here that is ${deep}.` : ""}</p>` : ""}`;
}

function msWearResult(r, preset) {
  const m = r.measured_mm, tries = r.trials.map((t) => t.loss_mm), all = r.starts.flatMap((s) => [s.loss_mm.p5, s.loss_mm.p95]).concat(m || tries).filter((x) => x > 0);
  const lo = Math.floor(Math.log10(Math.min(...all)) + 1e-9), hi = Math.max(lo + 1, Math.log10(Math.max(...all) * 1.15)), X = (v) => ((Math.log10(Math.max(v, 10 ** lo)) - lo) / (hi - lo)) * 100;
  const ticks = []; for (let e = Math.ceil(lo); e <= hi; e++) ticks.push(10 ** e);
  const mm = msMm;
  const most = Math.max(...r.starts.map((s) => s.loss_mm.median)), least = Math.min(...r.starts.map((s) => s.loss_mm.median));
  const color = (s) => MS_SIDE[s.side]?.[1] || "var(--ink-soft)";
  const best = m && [...r.starts].sort((a, b) => b.fit - a.fit)[0], worst = m && [...r.starts].sort((a, b) => a.fit - b.fit)[0];
  return `<section class="ms-wear-out"><h2>What the sums say</h2>
    <p>${r.rate.stone && r.rate.kind ? `${esc(r.rate.stone.name)}, reckoned as ${esc(r.rate.name.toLowerCase())}` : esc(r.rate.name)}${r.region ? `, ${esc(r.region.name)}` : ""}: weather takes ${msLossSpan(r.rate.here_per_1000_years || r.rate.mm_per_1000_years)} in 1,000 years in the open${r.rate.records ? `, from ${msMany(r.rate.records, "field record")}` : ""}. Every range here is a 90% range.${r.rate.note ? ` ${esc(r.rate.note)}` : ""}</p>
    <h3>Loss to expect by ${esc(msYear(r.end_year))}</h3>
    <div class="ms-ranges" role="img" aria-label="${esc(`Range of loss for each starting date. ${r.starts.map((s) => `${s.label || msYear(s.year)}: ${mm(s.loss_mm.p5)} to ${mm(s.loss_mm.p95)}`).join(". ")}`)}">
      ${r.starts.map((s) => `<div class="ms-range"><span class="ms-range-l">${esc(msYear(s.year))}<span class="small muted">${esc(s.label || "")}</span></span><span class="ms-range-t">${m ? `<i class="ms-band" style="left:${X(m[0])}%;width:max(2px, ${X(m[1]) - X(m[0])}%)"></i>` : tries.map((t) => `<i class="ms-band ms-try" style="left:${X(t)}%"></i>`).join("")}<i class="ms-bar" style="--c:${color(s)};left:${X(s.loss_mm.p5)}%;width:${X(s.loss_mm.p95) - X(s.loss_mm.p5)}%"></i><i class="ms-dot" style="--c:${color(s)};left:${X(s.loss_mm.median)}%"></i></span></div>`).join("")}
      <div class="ms-range ms-axis"><span></span><span class="ms-range-t">${ticks.map((t) => `<b style="left:${X(t)}%${X(t) < 4 ? ";transform:none" : ""}">${mm(t)}</b>`).join("")}</span></div></div>
    <p class="small muted"><span class="ms-swatch" style="--c:var(--gold)"></span> Alternative date <span class="ms-swatch" style="--c:var(--focus)"></span> Mainstream date. The dot is the middle of the range.${m ? " The upright line is the loss you gave." : tries.length ? ` The upright lines are the trial losses: ${msList(tries.map((t) => `${fmtCount(t)} mm`))}.` : ""} Each step on the scale is ten times the last.</p>
    <div class="table-scroll" tabindex="0" role="group" aria-label="Table; scrolls sideways if it doesn't fit"><table class="matches"><thead><tr><th>Start</th><th>Years in the open</th><th>Loss, 90% range</th><th>Middle</th>${r.starts.some((s) => s.rain_only_mm) ? "<th>Clean rain alone</th>" : ""}${m ? "<th>Rate it would take</th><th>Chance of this much</th><th>Fit, against the best date of all</th><th>In the range?</th>" : ""}</tr></thead>
      <tbody>${r.starts.map((s) => `<tr><td>${esc(msYear(s.year))}${s.label ? `<br><span class="small muted">${esc(s.label)}</span>` : ""}</td><td>${fmtCount(s.open_years.p5)} to ${fmtCount(s.open_years.p95)}</td><td>${msLossSpan(s.loss_mm)}</td><td>${mm(s.loss_mm.median)}</td>${r.starts.some((x) => x.rain_only_mm) ? `<td>${s.rain_only_mm ? mm(s.rain_only_mm.median) : ""}</td>` : ""}${m ? `<td>${s.rate_needed ? `${msNum(s.rate_needed)} mm` : ""}</td><td>${s.reach < 0.001 ? "under 0.1%" : `${msNum(s.reach * 100, 2)}%`}</td><td>${msFit(s.fit)}</td><td>${s.inside ? "Yes" : "No"}</td>` : ""}</tr>`).join("")}</tbody></table></div>
    ${m ? `<h3>Dates that suit a loss of ${esc(msSpan(m[0], m[1]))} mm</h3><p>${r.age ? `<strong>About ${esc(msAges(r.age))}</strong>. ${esc(r.range_rule)}` : ""} ${esc(r.age_note || "")}</p>
      ${r.age && r.starts.length > 1 ? `<p>Of the dates compared, ${esc(best.label || msYear(best.year))} fits best and ${esc(worst.label || msYear(worst.year))} least, by a factor of ${worst.fit > 0 && best.fit / worst.fit < 1000 ? msNum(best.fit / worst.fit, 2) : "over 1,000"}.${r.starts.every((s) => s.inside) ? " Every date compared is in the range, so this leans one way without settling it." : ""}${m[0] > most ? ` ${MS_DEEP}` : m[1] < least ? ` ${MS_SHALLOW}` : ""}</p>` : ""}` : tries.length ? msTrials(r, most, least) : `<p class="small muted">Add a measured loss to see which dates suit it.</p>`}
    ${r.notes.length ? `<ul class="small">${r.notes.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
    <div class="ms-settle"><section><h3>What it can't settle</h3><ul>${r.cannot_settle.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></section>
      ${preset?.would_help ? `<section><h3>What would help at the Sphinx</h3><ul>${preset.would_help.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></section>` : ""}</div>
    ${preset?.can_settle ? `<details class="ms-adv"><summary>What the Sphinx runs showed</summary><ul>${preset.can_settle.map((x) => `<li>${esc(x)}</li>`).join("")}${preset.cannot_settle.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
      <p><strong>The 1991 soundings.</strong> ${esc(preset.seismic.steady_rate)}. ${esc(preset.seismic.slowing_rate)}. ${esc(preset.seismic.hinge)}. <span class="small muted">${esc(preset.seismic.source)}. Worked out by this app. <a href="#/measurements/place/great-sphinx-of-giza">See the depths on a plan</a></span></p></details>` : ""}
    <p class="small muted">${esc(r.validation.text)}</p></section>`;
}

/* ---------- On a site's own page ---------- */
async function sitePhysical(d) {
  const box = $("site-physical");
  let p;
  try { p = await api(`/api/sites/${encodeURIComponent(d.site_id)}/physical`); } catch (_) { return; }  // extra reading: the page stands without it
  if (!box?.isConnected) return;
  const known = p.stones.length || p.measured || p.scans.length;
  if (!known && d.origin !== "curated" && !d.curated) return;
  const mm = msLossSpan;
  const guessed = p.stones.filter((s) => (s.density?.estimate || s.crush?.estimate) && !s.own_tests).map((s) => s.name);
  const since = p.stones.find((s) => s.wear?.since?.length)?.wear.since || [];
  box.innerHTML = `<h2>${d.category === "object" ? "What it is made of" : "Stone, wear and sound"}</h2>
    ${p.stones.length ? `<div class="table-scroll" tabindex="0" role="group" aria-label="Table; scrolls sideways if it doesn't fit"><table class="matches"><thead><tr><th>Material</th><th>Density</th><th>Crushing strength</th>${d.category === "object" ? "" : `<th>Weather takes in 1,000 years</th>${since.map((s) => `<th>Since ${esc(s.label)}<br><span class="small">${esc(MS_SIDE[s.side][0].toLowerCase())} date</span></th>`).join("")}`}<th>Source</th></tr></thead><tbody>
      ${p.stones.map((s) => `<tr><td><a href="#/measurements/stone/${encodeURIComponent(s.id)}">${esc(s.name)}</a>${s.role ? `<br><span class="small muted">${esc(s.role)}${s.note ? `; ${esc(s.note)}` : ""}</span>` : ""}</td><td>${msFigure(s.density)}</td><td>${msFigure(s.crush)}</td>
        ${d.category === "object" ? "" : s.wear?.per_1000_years ? `<td>${mm(s.wear.per_1000_years)}${msEstimate(s.wear)}<br><span class="small muted">as ${esc(MS_WEAR_KIND[s.wear.kind].toLowerCase())}</span></td>${since.map((_, i) => `<td>${s.wear.since[i] ? mm(s.wear.since[i].loss_mm) : ""}</td>`).join("")}` : `<td colspan="${1 + since.length}" class="small muted">${esc(s.wear?.note || "")}</td>`}
        <td class="small">${msLink(s.source)}</td></tr>`).join("")}</tbody></table></div>
      ${guessed.length ? `<p class="small muted">No test was found of ${esc(guessed.join("; "))}. Figures marked "estimate" come from similar stone.</p>` : ""}${p.stones.some((s) => [s.density, s.crush].some((v) => v && (v.quoted || !v.checked))) ? `<p class="small muted">"Quoted" means the figure was read in another work, not in the original; "not re-checked" means no second reader has confirmed it yet.</p>` : ""}
      ${d.category === "object" || !p.test_record ? "" : `<p class="small muted">Wear is a 90% range for stone that stood in the open the whole time; sand, soil or a casing would cut it.${p.rain_history ? ` Rain history: ${esc(p.rain_history.name)}.` : " No rain history is on file for here."} ${esc(p.test_record.text)} <a href="#/measurements/wear">Try your own dates</a></p>`}` : `<p class="empty">${esc(p.stones_note)}</p>`}
    ${p.measured ? `<p>${p.measured.results.measured ? `${msMany(p.measured.results.measured, "measured result")}` : "Measurements"}${p.measured.maps ? `, ${msMany(p.measured.maps, "map")}` : ""}${p.measured.differences ? `, ${msMany(p.measured.differences, "difference")} with possible reasons` : ""}${p.measured.untested ? `, ${msMany(p.measured.untested, "part")} nobody has tested` : ""}. <a href="#/measurements/place/${encodeURIComponent(p.measured.id)}">See them part by part</a></p>` : ""}
    ${p.scans.length ? `<details class="ms-scans"><summary>Scans you can open or download <span class="small muted">${p.scans.length}</span></summary><ul class="ms-scan-list">${p.scans.map((s) => `<li>${msLink(s)}<br><span class="small">${esc([msCap(s.type), s.resolution, s.format, s.size].filter(Boolean).join(". "))}</span><br><span class="small muted">${esc(s.licence ? `Licence: ${s.licence}` : "No licence stated: ask before reusing it")}. ${s.form ? "Needs a form or an account." : "No form or account needed."}${s.note ? ` ${esc(msCap(s.note))}.` : ""}</span></li>`).join("")}</ul>
      <p class="small muted">${esc(p.scans_about.airborne)} ${esc(p.scans_about.sketchfab)}</p></details>` : ""}`;
  box.hidden = false;
}
