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

test("map colours never show a step finer than the error", () => {
  const s = H.heatScale([0.6, 1.4, 2.6], { smallest: 0.3 });
  assert.equal(s.steps.length, 3);
  assert.deepEqual([0.6, 2.6].map(s.stepOf), [0, 4]);
  assert.equal(H.heatScale([2948, 3067, 3035], { smallest: 90 }).steps.length, 1);  // the King's Chamber walls: 119 apart, blocks scatter by 90
  assert.deepEqual([2948, 3067].map(H.heatScale([2948, 3067], { smallest: 90 }).stepOf), [2, 2]);
  assert.equal(H.heatScale([0, 2], { smallest: 1 }).steps.length, 2);
  for (const [xs, smallest] of [[[1, 2.9], 1], [[10, 14.5, 19], 2], [[0.6, 2.6], 0.3]]) for (const step of H.heatScale(xs, { smallest }).steps) assert.ok(step.hi - step.lo >= smallest - 1e-9);
  assert.equal(H.heatScale([117, 121], { smallest: 6 }).steps.length, 1);  // smaller than counts: one colour
  assert.equal(s.stepOf(undefined), null);
});

test("figures that span more than tenfold are stepped by ratio", () => {
  const s = H.heatScale([1.6, 4, 14, 45, 30, 9]);
  assert.ok(s.ratio && s.stepOf(1.6) === 0 && s.stepOf(45) === 4 && s.stepOf(9) > 0 && s.stepOf(9) < 4);
});

test("a signed scale keeps small differences neutral", () => {
  const s = H.heatScale([-2.8, 2], { smallest: 3, signed: true });
  assert.deepEqual([-2.8, 2, -5.9, 5.9, 3.5].map(s.stepOf), [2, 2, 0, 4, 3]);
});

test("one value, or none, still gives a scale", () => {
  assert.equal(H.heatScale([7.3]).stepOf(7.3), 2);
  assert.deepEqual(H.heatScale([]).steps, []);
});

test("the measurements page has its own address", () => {
  assert.deepEqual(H.parseRoute("#/measurements/place/great-pyramid-of-khufu"), { view: "measurements", id: "place/great-pyramid-of-khufu" });
});

test("two parts only get different colours when they differ by at least the error", () => {
  const differ = (xs, smallest) => { const { stepOf } = H.heatScale(xs, { smallest }); return xs.flatMap((a, i) => xs.slice(i + 1).filter((b) => stepOf(a) !== stepOf(b) && Math.abs(a - b) < smallest - 1e-9).map((b) => [a, b])); };
  const shake = [1.35, 1.5, 1.4, 1.3, 1.3, 2.2, 2.45, 2.4, 2.4, 2.4, 0.615];  // the Great Pyramid's notes, in Hz
  assert.deepEqual(differ(shake, 0.3), []);
  assert.equal(new Set(shake.map(H.heatScale(shake, { smallest: 0.3 }).stepOf)).size, 3);
  let seed = 7;
  const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  for (let i = 0; i < 400; i++) {
    const xs = Array.from({ length: 2 + Math.floor(rnd() * 12) }, () => rnd() * (i % 2 ? 10 : 300)), small = rnd() * 20;
    assert.deepEqual(differ(xs, small), [], JSON.stringify([xs, small]));
    assert.ok(H.heatScale(xs, { smallest: small }).steps.length <= 5);
  }
});

test("ranges that overlap share a colour, and the key gives the figures it stands for", () => {
  const petra = [{ lo: 60, hi: 80 }, { lo: 30, hi: 50 }, { lo: 20, hi: 40 }, { lo: 15, hi: 30 }], s = H.heatScale(petra, { smallest: 4 });
  const steps = petra.map(s.stepOf);
  assert.ok(steps[0] !== steps[1] && steps[1] === steps[2] && steps[2] === steps[3]);
  assert.deepEqual(s.steps.map((x) => [x.lo, x.hi]), [[15, 50], [60, 80]]);
  const floor = [{ lo: 1.2, hi: 1.2 }, { lo: 1.8, hi: 2.5 }, { lo: 1.8, hi: 2.5 }, { lo: 1.2, hi: 1.5 }], f = H.heatScale(floor);
  assert.deepEqual(f.steps.map((x) => [x.lo, x.hi]), [[1.2, 1.5], [1.8, 2.5]]);  // the Sphinx's floor: the key names what the tiles name
  assert.equal(H.heatScale([{ lo: 13, hi: 66 }, { lo: 7, hi: 18 }]).steps.length, 1);
});

test("sound shorthand is said in words", () => {
  assert.equal(H.decayWords("T30 mid"), "Time to die away (judged over 30 dB), middle notes");
  assert.equal(H.decayWords("T60 ends open, direction x"), "Time to die away, ends open, direction x");
  assert.equal(H.decayWords("RT20 mean"), "Time to die away (judged over 20 dB), mean");
  assert.equal(H.decayWords("RT"), "Time to die away");
  assert.equal(H.decayWords("EDT occluded"), "Time to die away (judged over the first 10 dB), occluded");
  assert.equal(H.decayWords("entrance"), "Entrance");
});
