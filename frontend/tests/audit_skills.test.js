// Audit fixes for the coincidence test: input is read as written or reported, and the faster count gives the same results.
const test = require("node:test");
const assert = require("node:assert/strict");
const { spawnSync } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const C = require("../coincidence.js");

const CLI = path.join(__dirname, "..", "..", "tools", "coincidence-cli.js");
const cli = (...args) => spawnSync("node", [CLI, "--simulations", "200", ...args], { encoding: "utf8" });
const result = (...args) => { const r = cli("--json", ...args); assert.equal(r.status, 0, r.stderr); return JSON.parse(r.stdout); };

test("thousands commas and trailing units are read", () => {
  const read = C.parseLines("Base = 1,234\nHeight = 146.6 m\nPerimeter = 921.44 (metres)\nAngle: 51.84°\nWidth = 1,234,567.5 mm\nSide = -5e-3");
  assert.deepEqual(read.map((m) => m.value), [1234, 146.6, 921.44, 51.84, 1234567.5, -0.005]);
  assert.deepEqual(read.skipped, []);
});

test("lines that can't be read are listed, not dropped in silence", () => {
  const read = C.parseLines("Base = 230.33\nSide = 12½\nLength = 1.5 million\nWidth = 1,23\nheight unknown\n# a comment");
  assert.deepEqual(read.map((m) => m.name), ["Base"]);
  assert.deepEqual(read.skipped, ["Side = 12½", "Length = 1.5 million", "Width = 1,23", "height unknown"]);
});

test("lengths in different units aren't compared", () => {
  const measurements = C.parseLines("Base = 230.33 m\nHeight = 481 ft");
  assert.throws(() => C.analyze({ measurements, targets: C.DEFAULT_TARGETS }), /different units \(m, ft\)/);
  assert.ok(C.analyze({ measurements: C.parseLines("A = 2 m\nB = 3 metres\nSlope = 51 deg"), targets: C.DEFAULT_TARGETS, simulations: 100 }));
});

test("options that aren't numbers are refused", () => {
  const base = { measurements: [{ name: "A", value: 2 }], targets: C.DEFAULT_TARGETS };
  for (const k of ["tolerance", "spread", "simulations"]) assert.throws(() => C.analyze({ ...base, [k]: NaN }), new RegExp(k));
});

test("the command line reads commas, units and percentages", () => {
  assert.equal(result("--numbers", "Base = 1,234, Height = 146.6").candidates, 28);
  assert.equal(result("--numbers", "Base = 230.33 m, Height = 146.6").observed.hits, result("--numbers", "Base = 230.33, Height = 146.6").observed.hits);
  assert.equal(result("--numbers", "230.33,146.6").candidates, 28);
  assert.equal(result("--numbers", "Base = 230.33, Height = 146.6", "--tolerance", "0.5%").settings.tolerance, 0.005);
});

test("the command line refuses what it can't read", () => {
  for (const [args, words] of [[["--numbers", "Base = 230.33, Height = tall"], /Height = tall/], [["--numbers", "10,200,300"], /one number or several/],
    [["--numbers", "Base = 230.33", "--simulations", "abc"], /--simulations.*abc/], [["--numbers", "Base = 230.33", "--tolerance", "close"], /--tolerance.*close/]]) {
    const r = cli(...args);
    assert.equal(r.status, 1);
    assert.match(r.stderr, words);
  }
  const stdin = spawnSync("node", [CLI, "--stdin"], { input: JSON.stringify({ measurements: [{ name: "A", value: "1,234 m" }, { name: "B", value: "tall" }] }), encoding: "utf8" });
  assert.equal(stdin.status, 1);
  assert.match(stdin.stderr, /B = tall/);
});

// Recorded from the version before the count was made faster.
test("the faster count gives the results it gave before", () => {
  const all = [...C.DEFAULT_TARGETS, ...C.PRECESSION_TARGETS];
  const measurements = C.parseLines("Base = 230.33\nHeight = 146.6\nSlant = 186.42\nRoom = 10.47");
  for (const [options, before] of [
    [{}, [2, 0.12967581047381546, 0.68, [188, 161, 42, 9, 0, 0, 0], [0.15, 0.0975, 0.15, 0.0825, 0.0775, 0.1225]]],
    [{ targets: all, decimalShift: true, tolerance: 0.001, seed: 9 }, [2, 0.1745635910224439, 0.7725, [203, 128, 41, 15, 11, 2, 0, 0, 0, 0, 0, 0],
      [0.0675, 0.0875, 0.0925, 0.0625, 0.08, 0.0725, 0.1, 0.06, 0.085, 0.045, 0.02]]],
    [{ multipliers: false, spread: 3, tolerance: 0.02, seed: 4 }, [0, 1, 0.45, [239, 142, 19, 0, 0, 0, 0], [0.05, 0.1025, 0.065, 0.095, 0.065, 0.0725]]],
    [{ targets: [...C.DEFAULT_TARGETS, { name: "pi", value: 3.2 }], seed: 5 }, [2, 0.20199501246882792, 0.875, [139, 181, 73, 6, 0, 1, 0, 0],
      [0.255, 0.115, 0.1725, 0.08, 0.11, 0.1425]]],
  ]) {
    const r = C.analyze({ measurements, targets: C.DEFAULT_TARGETS, simulations: 400, ...options });
    assert.deepEqual([r.observed.hits, r.pValue, r.expected, r.histogram, Object.values(r.chancePerTarget)], before);
  }
});

test("a large search finishes quickly", () => {
  const measurements = Array.from({ length: 12 }, (_, i) => ({ name: `m${i}`, value: 3 + i * 7.13 }));
  const run = () => C.analyze({ measurements, targets: [...C.DEFAULT_TARGETS, ...C.PRECESSION_TARGETS], decimalShift: true, simulations: 3000 });
  const start = process.cpuUsage().user;
  run();
  assert.ok((process.cpuUsage().user - start) / 1000 < 900, `${(process.cpuUsage().user - start) / 1000} ms`);
});

test("the module loads in a Web Worker, with no page to use", () => {
  const scope = { Math, Object, Array, Map, Number, String, Float64Array, Int32Array, Error };
  scope.self = scope;
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, "..", "coincidence.js"), "utf8"), scope);
  const r = vm.runInNewContext("TDCoincidence.analyze({ measurements: TDCoincidence.parseLines('A = 2\\nB = 6.283'), targets: TDCoincidence.DEFAULT_TARGETS, simulations: 100 })", scope);
  assert.ok(r.pValue > 0);
});
