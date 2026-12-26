// Small pure helpers the pages share. Run with: node --test frontend/tests/*.test.js
const test = require("node:test");
const assert = require("node:assert/strict");
const H = require("../helpers.js");
const C = require("../coincidence.js");

test("addresses become routes, and odd ones never throw", () => {
  assert.deepEqual(H.parseRoute(""), { view: "home" });
  assert.deepEqual(H.parseRoute("#/claim/CLM-SPHINX-001"), { view: "claims", id: "CLM-SPHINX-001" });
  assert.deepEqual(H.parseRoute("#CLM-SPHINX-001"), { view: "claims", id: "CLM-SPHINX-001" });
  assert.deepEqual(H.parseRoute("#/search/a%2Fb"), { view: "search", id: "a/b" });
  assert.deepEqual(H.parseRoute("#/search/50%25"), { view: "search", id: "50%" });
  assert.deepEqual(H.parseRoute("#/search/50%"), { view: "search", id: "50%" });
  assert.deepEqual(H.parseRoute("#/lexicon"), { view: "lexicon", id: null });
  assert.deepEqual(H.parseRoute("#/library/person/randall-carlson"), { view: "library", id: "person/randall-carlson" });
  assert.deepEqual(H.parseRoute("#/nowhere"), { view: "home" });
});

test("page titles name the page and stay short", () => {
  assert.equal(H.pageTitle(""), "Truth-Decoder");
  assert.equal(H.pageTitle(" The anomaly ledger "), "The anomaly ledger | Truth-Decoder");
  const long = H.pageTitle("x".repeat(200));
  assert.ok(long.length < 90 && long.includes("…"));
});

test("server errors read as sentences", () => {
  assert.equal(H.errorText("No claim with id X.", "404 Not Found"), "No claim with id X.");
  assert.equal(H.errorText(undefined, "500 Internal Server Error"), "500 Internal Server Error");
  assert.equal(H.errorText([{ loc: ["body", "lat"], msg: "Input should be less than or equal to 90" }], "422"), "Lat: should be less than or equal to 90.");
  assert.equal(H.errorText([{}], "422"), "Entry: not accepted.");
});

test("a refusal reads as a sentence, in the words on the form", () => {
  assert.equal(H.errorText([{ loc: ["body", "source", "url"], msg: "Value error, Links must start with http:// or https://" }]), "Link: Links must start with http:// or https://.");
  assert.equal(H.errorText([{ loc: ["body"], msg: "Value error, Give a name or a position." }]), "Give a name or a position.");
  assert.equal(H.errorText([{ loc: ["body", "doi"], msg: "Value error, A DOI looks like 10.1234/abc.5" }]), "DOI: A DOI looks like 10.1234/abc.5.");
});

test("a typed measurement is read, or turned down when it could mean two things", () => {
  for (const [typed, n] of [["49.9", 49.9], ["49,9", 49.9], [" 49.9° ", 49.9], ["-1,5 °", -1.5], ["−2", -2], ["0", 0], [".5", 0.5], ["0,125", 0.125]]) assert.equal(H.readNumber(typed), n, typed);
  for (const typed of ["", "NE", "49.9.1", "49 9", "1,234", "49,9,1", "49.9 deg", "1e3", "Infinity", "49°30"]) assert.ok(Number.isNaN(H.readNumber(typed)), typed);
});

test("a source link with no host still gets a label", () => {
  assert.equal(H.linkHost("https://"), "https://");
  assert.equal(H.linkHost("https://www.example.org/a/b?c"), "www.example.org");
});

test("a Wikipedia photo leads to its file page, where the author and licence are", () => {
  assert.equal(H.wikiFilePage("https://upload.wikimedia.org/wikipedia/commons/thumb/6/66/NAMA_Machine_d%27Anticyth%C3%A8re_1.jpg/330px-NAMA_Machine_d%27Anticyth%C3%A8re_1.jpg"),
    "https://commons.wikimedia.org/wiki/File:NAMA_Machine_d%27Anticyth%C3%A8re_1.jpg");
  assert.equal(H.wikiFilePage("https://upload.wikimedia.org/wikipedia/commons/6/66/Plain.jpg"), "https://commons.wikimedia.org/wiki/File:Plain.jpg");
  assert.equal(H.wikiFilePage("https://upload.wikimedia.org/wikipedia/en/thumb/a/ab/Local.png/200px-Local.png"), "https://en.wikipedia.org/wiki/File:Local.png");
  assert.equal(H.wikiFilePage("https://example.org/x.jpg"), null);
  assert.equal(H.wikiFilePage(""), null);
});

test("lines the coincidence test can't read are named", () => {
  assert.deepEqual(H.unreadLines("Base = 230.33\n\n# a note\nHeight = tall\n14", C.parseLines), ["Height = tall"]);
  assert.deepEqual(H.unreadLines("", C.parseLines), []);
});

test("the Earth's share of a deep-time error bar names both limits", () => {
  assert.equal(H.earthErrText({ flattening_deg: 0.2, spread_deg: 0.4 }), "±0.40°");
  assert.equal(H.earthErrText({ flattening_deg: null, tides_deg: 0.05, flattening_if_trend_continued_deg: 42.4 }), "±0.050° to 42°");
  assert.equal(H.earthErrText({ flattening_deg: null, tides_deg: 3, flattening_if_trend_continued_deg: 180 }), "±3.0° up to any direction");
});

test("the last verdict that counts stands when a newer run gave none", () => {
  const good = { grade: "speculative", version: 1, status: "graded" }, bad = { grade: null, version: 2, status: "needs_review" };
  const empty = { grade: null, version: 2, status: "needs_evidence" };
  assert.deepEqual(H.standingVerdict(good, good), { verdict: good, passed: null });
  assert.deepEqual(H.standingVerdict(bad, good), { verdict: good, passed: bad });
  assert.deepEqual(H.standingVerdict(empty, good), { verdict: good, passed: empty });
  assert.deepEqual(H.standingVerdict(bad, undefined), { verdict: bad, passed: null });
  assert.deepEqual(H.standingVerdict(null, null), { verdict: {}, passed: null });
});

test("a card without a grade takes the one that still counts", () => {
  assert.deepEqual(H.withStanding({ claim_id: "A", grade: null, confidence: null, last_graded: { grade: "unsupported", confidence: 0.6 } }).grade, "unsupported");
  assert.deepEqual(H.withStanding({ claim_id: "A", grade: null, last_graded: null }), { claim_id: "A", grade: null, last_graded: null });
  assert.equal(H.withStanding({ grade: "speculative", last_graded: { grade: "speculative" } }).grade, "speculative");
});
