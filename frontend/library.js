/* The library: published work by the people behind the claims, by those who work with them, and by those who answer them.
   Read-only, from /api/library. It uses app.js's helpers (api, paint, esc) and shows its pages through viewLibrary(). */
const LIB_SIDES = { alternative: ["Alternative", "var(--gold)", "From the alternative side"], mainstream: ["Mainstream", "var(--focus)", "From the mainstream side"], neutral: ["Takes no side", "var(--ink-soft)", "Takes no side"] };
const LIB_KINDS = { paper: ["Paper", "Papers"], preprint: ["Preprint", "Preprints"], book: ["Book", "Books"], chapter: ["Book chapter", "Book chapters"], report: ["Report", "Reports"],
  dataset: ["Dataset", "Datasets"], article: ["Article", "Articles"], video: ["Video", "Videos"], podcast: ["Podcast episode", "Podcast episodes"], talk: ["Talk", "Talks"] };
const LIB_STATUS = { retracted: ["Retracted by the journal", "var(--g-contradicted)"], withdrawn: ["Withdrawn by its author, at least in part", "var(--g-contradicted)"],
  corrected: ["Corrected since", "var(--g-speculative)"] };
const LIB_REVIEW = { peer_reviewed: "Peer reviewed", self_published: "Self-published" };
const LIB_PAGE = 30;
const LIB_NO_GRADE = "Nothing here changes a grade. Only evidence filed on a claim does.";

const libChip = (text, color) => `<span class="site-status" style="--c:${color}">${esc(text)}</span>`;
const libTag = (text) => `<span class="site-tag">${esc(text)}</span>`;
const libPerson = (p) => (p.id || p.person ? `<a href="#/library/person/${encodeURIComponent(p.id || p.person)}">${esc(p.name)}</a>` : esc(p.name));
const libPlural = (n, one, many = `${one}s`) => `${fmtCount(n)} ${n === 1 ? one : many}`;
const libOut = (url, text) => { const u = safeUrl(url); return u ? `<a href="${esc(u)}" target="_blank" rel="noopener noreferrer">${esc(text)}</a>` : esc(text); };
const libQuery = (o) => new URLSearchParams(Object.entries(o).filter(([, v]) => v !== "" && v != null)).toString();
const libLede = `<p class="lede">What the people behind these claims have published, what others answered, and what they said back. ${LIB_NO_GRADE}</p>`;

function libBadges(w) {
  const s = LIB_STATUS[w.status];
  return `<p class="sl-tags">${libChip(LIB_SIDES[w.side][0], LIB_SIDES[w.side][1])}${s ? libChip(...s) : ""}${w.confirmed ? "" : libChip("Details not confirmed", "var(--g-speculative)")}${LIB_REVIEW[w.review] ? libTag(LIB_REVIEW[w.review]) : ""}</p>`;
}
function libMeta(w) {
  const who = w.authors.map(libPerson).join(", ") + (w.more_authors ? " and others" : "");
  return `<p class="small muted lib-meta">${[who, w.year ?? "year not known", esc(LIB_KINDS[w.kind][0]), esc(w.venue || "")].filter(Boolean).join(". ")}.</p>`;
}
function libWork(w, full = false) {
  const more = [w.note, w.journal_note].filter(Boolean).map(esc).join(" ");
  return `<li class="lib-work" style="--c:${LIB_SIDES[w.side][1]}"><h3>${w.link_dead ? esc(w.title) : libOut(w.url, w.title)}</h3>${libMeta(w)}${libBadges(w)}
    ${w.claim ? `<p><strong>What it says:</strong> ${esc(w.claim)}</p>` : ""}
    ${w.basis === "read" ? (w.evidence ? `<p class="small"><strong>What it offers (${esc(EVIDENCE_TYPES[w.evidence_type][0].toLowerCase())}):</strong> ${esc(w.evidence)}</p>` : "")
      : `<p class="small muted">${w.claim ? "Summary based on the title and record. Not read yet." : "Only the title and record were seen. Not read yet."}</p>`}
    ${more ? `<p class="small muted">${more}</p>` : ""}${w.link_dead ? `<p class="small muted">The page this was found on no longer opens.</p>` : ""}
    ${full && w.also_by.length ? `<p class="small">Also by ${w.also_by.map(libPerson).join(", ")}.</p>` : ""}${full && w.places?.length ? `<p class="small muted">Places: ${esc(w.places.join(", "))}.</p>` : ""}</li>`;
}

/* A claim, the best reply to it, and the answer to that reply, in the order they were made. */
function libClaim(c, { heading = "h3", works = true } = {}) {
  const step = (label, r, none) => `<div><dt>${label}</dt><dd>${r ? `${esc(r.text)}${r.url ? ` ${libOut(r.url, linkHost(r.url).replace(/^www\./, ""))}` : ""}` : `<span class="muted">${none}</span>`}</dd></div>`;
  const own = c.app_claim ? `<a class="btn ghost small" href="#/claim/${encodeURIComponent(c.app_claim)}">See the closest graded claim</a>`
    : isPreview() ? "" : `<button class="btn ghost small" data-lib-decode="${esc(c.text)}">Take it to Decode</button>`;
  return `<li class="frame lib-claim"><${heading} class="lib-claim-text"${heading === "h1" ? ` tabindex="-1"` : ""}>${esc(c.text)}</${heading}>
    <p class="small muted lib-meta">Argued by ${c.proponents.map(libPerson).join(", ")}</p>
    <dl class="lib-thread">${step("Best reply", c.reply, "No published reply is on record yet. There may be one.")}${c.reply ? step("The answer to it", c.answer, "No answer is on record yet. There may be one.") : ""}</dl>
    <div class="decoder-actions">${own}${works && c.works ? `<a class="small" href="#/library/claims/${encodeURIComponent(c.id)}">${libPlural(c.works, "work")} on this</a>` : ""}</div></li>`;
}
const libPersonRow = (p) => `<li class="frame"><a href="#/library/person/${encodeURIComponent(p.id)}"><span class="sl-name">${esc(p.name)}</span>
  <span class="sl-meta small"><span>${esc(p.role)}</span></span>${p.view ? `<span class="small">${esc(p.view)}</span>` : ""}
  <span class="sl-meta small"><span>${libPlural(p.works, "work")}</span>${p.claims ? `<span>${libPlural(p.claims, "claim")}</span>` : ""}</span></a></li>`;

document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-lib-decode]");
  if (b) { state.decodeText = b.dataset.libDecode; location.hash = "#/decode"; }
});

const LIB_TABS = { works: ["Works", "#/library", "", "work"], claims: ["Claims", "#/library/claims", "/claims", "claim"], people: ["People", "#/library/people", "/people", "person"] };

/* Addresses: #/library, .../claims, .../people, .../find/<words>, .../about/<app claims, with commas>[/<side>], and one .../person/<id>, .../work/<id> or .../claims/<id>. */
async function viewLibrary(id) {
  const [what, ...rest] = String(id || "").split("/"), arg = rest.join("/");
  if (what === "person" && arg) return viewLibraryPerson(arg);
  if (what === "work" && arg) return viewLibraryOne(arg);
  if (what === "claims" && arg) return viewLibraryClaim(arg);
  const empty = { q: "", person: "", side: "", kind: "", claim: "" };
  const fl = state.lib ||= { ...empty };
  if (what === "find" || what === "about") {
    const [claim, side] = arg.split("/");
    Object.assign(fl, empty, what === "find" ? { q: arg } : { claim, side: LIB_SIDES[side] ? side : "" });
  } else if (fl.claim) Object.assign(fl, empty);  // leaving one question behind: none of its filters stay on
  return viewLibraryList(LIB_TABS[what] ? what : "works");
}

async function viewLibraryList(tab) {
  const fl = state.lib;
  const [names, about] = await Promise.all([tab === "people" ? null : api("/api/library/people?limit=500"), fl.claim ? Promise.all(fl.claim.split(",").map((c) => api(`/api/claims/${encodeURIComponent(c)}`))) : null]);
  const opts = (rows, sel) => rows.map(([v, n]) => `<option value="${esc(v)}" ${v === sel ? "selected" : ""}>${esc(n)}</option>`).join("");
  const byName = (names?.items || []).map((p) => [p.id, p.name]).sort((a, b) => a[1].localeCompare(b[1]));
  paint(`<div class="page lib">
    <h1 class="title" tabindex="-1" style="margin-top:26px">${about ? "The library on one question" : { works: "The library", claims: "Claims in the library", people: "People in the library" }[tab]}</h1>${libLede}
    ${about ? `<p class="lib-about">Works on ${about.length > 1 ? "two rival claims:" : "the claim"} ${about.sort((a, b) => (a.claim.stance === "orthodox") - (b.claim.stance === "orthodox")).map((d) => `<a href="#/claim/${encodeURIComponent(d.claim.claim_id)}">${esc(d.claim.text.replace(/\.$/, ""))}</a>`).join(", and ")}. <a class="small" href="#/library">Show the whole library</a></p>` : ""}
    <nav class="seg" aria-label="Show">${Object.entries(LIB_TABS).map(([k, [n, href]]) => `<a class="seg-btn" href="${href}" ${k === tab ? `aria-current="page"` : ""}>${n}</a>`).join("")}</nav>
    <section class="frame site-filters"><div class="form-grid lib-filters ${tab}">
      <label class="wide">Search ${LIB_TABS[tab][0].toLowerCase()}<input id="lib-q" type="search" autocomplete="off" value="${esc(fl.q)}" placeholder="${{ works: "Sphinx, Younger Dryas, Schoch ...", claims: "Azores, vases, precession ...", people: "Name, field or view" }[tab]}"></label>
      ${tab === "people" ? "" : `<label class="wide">Person<select id="lib-person"><option value="">Everyone</option>${opts(byName, fl.person)}</select></label>`}
      ${tab === "works" ? `<label>Side<select id="lib-side"><option value="">Every side</option>${opts(Object.entries(LIB_SIDES).map(([k, v]) => [k, v[0]]), fl.side)}</select></label>
      <label>Kind<select id="lib-kind"><option value="">Every kind</option>${opts(Object.entries(LIB_KINDS).map(([k, v]) => [k, v[1]]), fl.kind)}</select></label>` : ""}</div></section>
    <p class="small muted" id="lib-count" role="status"></p>
    <h2 class="visually-hidden">${LIB_TABS[tab][0]}</h2>
    <ul class="${{ works: "lib-works", claims: "lib-claims", people: "site-list lib-people" }[tab]}" id="lib-list"></ul>
    <div class="decoder-actions"><button class="btn ghost" id="lib-more" hidden>Show more</button></div></div>`);
  const ids = ["q", "person", "side", "kind"].filter((k) => $(`lib-${k}`));
  let t = 0;
  const read = () => { clearTimeout(t); ids.forEach((k) => { fl[k] = $(`lib-${k}`).value.trim(); }); loadLibrary(tab); };  // a filter picked right after typing covers both
  $("lib-q").addEventListener("input", () => { clearTimeout(t); t = setTimeout(() => { if ($("lib-q")) read(); }, 300); });
  ids.slice(1).forEach((k) => $(`lib-${k}`).addEventListener("change", read));
  $("lib-more").addEventListener("click", () => loadLibrary(tab, true));
  await loadLibrary(tab);
}

const LIB_ROW = { works: libWork, claims: libClaim, people: libPersonRow };
async function loadLibrary(tab, more = false) {
  const fl = state.lib, list = $("lib-list"), count = $("lib-count"), btn = $("lib-more"), current = latest("library");
  const offset = more ? list.children.length : 0;
  const ask = tab === "works" ? { q: fl.q, person: fl.person, side: fl.side, kind: fl.kind, claim: fl.claim } : tab === "claims" ? { q: fl.q, person: fl.person } : { q: fl.q };
  btn.disabled = true;
  const arrived = whenSlow(() => { if (current()) count.textContent = "Loading."; });
  try {
    const r = await api(`/api/library${LIB_TABS[tab][2]}?${libQuery({ ...ask, limit: LIB_PAGE, offset })}`);
    if (!current()) return;
    const rows = r.items.map((x) => LIB_ROW[tab](x)).join("");
    if (more) list.insertAdjacentHTML("beforeend", rows); else list.innerHTML = rows;
    const one = LIB_TABS[tab][3], many = one === "person" ? "people" : `${one}s`;
    count.textContent = !r.total ? `Nothing in the library matches. Try fewer words${tab === "people" ? "" : " or another filter"}.`
      : `${libPlural(r.total, one, many)}${tab === "works" ? `, ${fl.q ? "best match first" : fl.claim ? "strongest kind of evidence first" : "newest first"}` : tab === "people" && !fl.q ? ", most works first" : ""}.`;
    btn.hidden = list.children.length >= r.total;
    if (more) list.children[offset]?.querySelector("a")?.focus({ preventScroll: true });  // carry on reading where the new ones start
  } catch (err) {
    if (!current()) return;
    count.innerHTML = `<span class="error">${esc(err.message)}</span>`;
    btn.hidden = !more;
    if (!more) list.innerHTML = "";  // the rows on screen were for the filters before
  }
  arrived();
  btn.disabled = false;
}

async function viewLibraryPerson(id) {
  const path = `/api/library/people/${encodeURIComponent(id)}`;
  const [p, w] = await Promise.all([api(path), api(`/api/library?${libQuery({ person: id, limit: 10 })}`)]);
  paint(`<div class="page lib">
    <p class="small" style="margin:22px 0 0"><a href="#/library/people">Everyone in the library</a></p>
    <h1 class="title" tabindex="-1" style="margin-top:6px">${esc(p.name)}</h1>
    <p class="lede">${esc(p.role)}</p>${p.also.length ? `<p class="small muted">Also listed as ${esc(p.also.join(", "))}.</p>` : ""}
    <div class="lib-cols"><section class="block"><h2>Their view</h2>${p.views.length ? p.views.map((v) => `<p>${esc(v)}</p>`).join("") : `<p class="empty">Not on record here yet.</p>`}</section>
      <section class="block"><h2>Who they work with</h2>${p.relation.map((v) => `<p>${esc(v)}</p>`).join("")}
        ${p.publishes_with.length ? `<p class="small">Shares works here with ${p.publishes_with.map((x) => `${libPerson(x)} (${x.works})`).join(", ")}.</p>` : p.relation.length ? "" : `<p class="empty">Nobody else in the library, as far as is known.</p>`}</section></div>
    ${p.claims.length ? `<section class="block wide-block"><h2>What they argue</h2><ul class="lib-claims">${p.claims.map((c) => libClaim(c)).join("")}</ul></section>` : ""}
    <section class="block wide-block"><h2>Their works <span class="muted small">${fmtCount(w.total)}</span></h2>
      ${w.total ? `<ul class="lib-works">${w.items.map((x) => libWork(x)).join("")}</ul>` : `<p class="empty">None on record here yet.</p>`}
      ${w.total > w.items.length ? `<div class="decoder-actions"><button class="btn ghost" id="lib-all">Show all ${fmtCount(w.total)}</button></div>` : ""}</section>
    <p class="small muted">${p.links.length ? `About this person: ${p.links.map((u) => libOut(u, linkHost(u).replace(/^www\./, ""))).join(", ")}. ` : ""}${LIB_NO_GRADE}</p></div>`);
  $("lib-all")?.addEventListener("click", () => { state.lib = { q: "", person: id, side: "", kind: "", claim: "" }; location.hash = "#/library"; });
}

async function viewLibraryOne(id) {
  const { items } = await api(`/api/library?${libQuery({ q: id, limit: 1 })}`);
  if (!items[0] || items[0].id !== id) throw new Error("This work isn't in the library.");
  if (!state.claims.length && items[0].app_claims) state.claims = await api("/api/claims");
  const on = state.claims.filter((c) => items[0].app_claims?.includes(c.claim_id));
  paint(`<div class="page lib"><p class="small" style="margin:22px 0 0"><a href="#/library">The whole library</a></p>
    <h1 class="title" tabindex="-1" style="margin-top:6px">A work in the library</h1>
    <h2 class="visually-hidden">Details</h2><ul class="lib-works">${libWork(items[0], true)}</ul>
    ${on.length ? `<section class="block" style="margin-top:26px"><h2>Claims it bears on</h2><ul>${on.map((c) => `<li><a href="#/claim/${encodeURIComponent(c.claim_id)}">${esc(c.text)}</a></li>`).join("")}</ul></section>` : ""}
    <p class="small muted">${LIB_NO_GRADE}</p></div>`);
}

async function viewLibraryClaim(id) {
  const [c, w] = await Promise.all([api(`/api/library/claims?${libQuery({ q: id, limit: 1 })}`), api(`/api/library?${libQuery({ claim: id, limit: 100 })}`)]);
  if (c.items[0]?.id !== id) throw new Error("This claim isn't in the library.");
  paint(`<div class="page lib"><p class="small" style="margin:22px 0 14px"><a href="#/library/claims">Every claim in the library</a></p>
    <ul class="lib-claims">${libClaim(c.items[0], { heading: "h1", works: false })}</ul>
    <section class="block wide-block" style="margin-top:26px"><h2>Works on this</h2>${w.total ? `<ul class="lib-works">${w.items.map((x) => libWork(x)).join("")}</ul>` : `<p class="empty">None on record here yet.</p>`}</section>
    <p class="small muted">${LIB_NO_GRADE}</p></div>`);
}

/* On a claim page: up to five works from each side, the alternative side first. A claim and its rival ask the same question,
   so both pages show the same works, whichever of the two a work was listed under. */
async function moreInLibrary(claimIds) {
  const claim = [...claimIds].sort().join(",");
  const box = $("in-library");
  if (!box) return;
  const sides = Object.keys(LIB_SIDES);
  let found;
  try { found = await Promise.all(sides.map((side) => api(`/api/library?${libQuery({ claim, side, limit: 5 })}`))); } catch (_) { return; }  // extra reading only: the claim stands without it
  if (!found.some((r) => r.total)) return;
  const at = encodeURIComponent(claim);
  box.innerHTML = `<h2>More in the library</h2><p class="small muted">Published work on this question. ${LIB_NO_GRADE}</p>
    <div class="lib-sides">${sides.map((side, i) => !found[i].total ? "" : `<section><h3>${LIB_SIDES[side][2]}</h3><ul class="lib-short">${found[i].items.map((w) => `<li style="--c:${LIB_SIDES[side][1]}">${w.link_dead ? esc(w.title) : libOut(w.url, w.title)}
      <span class="small muted">${esc([w.authors.slice(0, 2).map((a) => a.name).join(", ") + (w.authors.length > 2 || w.more_authors ? " and others" : ""), w.year, LIB_KINDS[w.kind][0].toLowerCase()].filter(Boolean).join(", "))}</span>
      ${LIB_STATUS[w.status] ? libChip(...LIB_STATUS[w.status]) : ""}${w.confirmed ? "" : libChip("Details not confirmed", "var(--g-speculative)")}${w.basis === "read" ? "" : libTag("Not read yet")}</li>`).join("")}</ul>
      <p class="small"><a href="#/library/about/${at}/${side}">${found[i].total > 5 ? `See all ${fmtCount(found[i].total)}` : "See the details"}</a></p></section>`).join("")}</div>`;
  box.hidden = false;
}
