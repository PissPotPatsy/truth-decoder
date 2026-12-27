/* The view-only copy's own parts that need no built files. tools/web_view_check.js compares its answers with the app's. */
const { test } = require("node:test"), assert = require("node:assert/strict");
const { slugOf, routeOf, fold, round, ask, use } = require("../webview.js");
const { parseRoute } = require("../helpers.js");

test("every address has a plain form that leads back to the same page", () => {
  const same = { "#/": "home", "#/claim/CLM-KYB-001": "claim-CLM-KYB-001", "#/library/person/graham-hancock": "library-person-graham-hancock", "#/library": "library", "#/library/people": "library-people",
    "#/dashboard/rivals": "dashboard-rivals", "#/search/great%20pyramid": "search-great--20-pyramid", "#/sites/OBJ-Q182324": "sites-OBJ-Q182324" };
  for (const [hash, slug] of Object.entries(same)) assert.equal(slugOf(hash), slug);
  for (const words of ["Göbekli Tepe", "a--b", "a- b", "--20-", "100% & more?", "x/y", "墓", "-", "😀-"]) {
    for (const view of ["search", "subject", "library/find"]) {
      const hash = `#/${view}/${encodeURIComponent(words)}`, slug = slugOf(hash);
      assert.match(slug, /^[A-Za-z0-9-]+$/);
      assert.deepEqual(parseRoute(routeOf(`#${slug}`)), parseRoute(hash), words);
    }
  }
  assert.deepEqual(parseRoute(routeOf("#CLM-KYB-001")), { view: "claims", id: "CLM-KYB-001" });
  assert.deepEqual(parseRoute(routeOf("#home")), { view: "home" });
  assert.deepEqual(parseRoute(routeOf("")), { view: "home" });
});

test("words fold and numbers round as the app does it", () => {
  assert.equal(fold("Großsteingrab Ġgantija, Hjørring_ΣΟΦΟΣ"), "grossteingrab ggantija hjorring σοφοσ");
  assert.equal(fold(null), "");
  assert.equal(round(51.03125, 4), 51.0312);
  assert.equal(round(-2.00015, 4), -2.0002);
  assert.equal(round(40.661871, 4), 40.6619);
});

test("what needs the app is refused in words, never thrown", async () => {
  use({ kept: { claims: 2 }, shelves: 48 }, async () => ({}));
  for (const [path, options] of [["/api/decode", { method: "POST", body: "{}" }], ["/api/sites/leads"], ["/api/subject/outside?q=sphinx"]]) {
    const r = await ask(path, options);
    assert.equal(r.ok, false);
    assert.match((await r.json()).detail, /needs the app/);
  }
  assert.equal((await ask("/api/claims/CLM-NONE")).status, 404);
});
