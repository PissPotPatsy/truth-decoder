// The coincidence (look-elsewhere) test. Run with: node --test frontend/tests/*.test.js
const test = require("node:test");
const assert = require("node:assert/strict");
const C = require("../coincidence.js");

const targets = C.DEFAULT_TARGETS;

test("a constructed match is found and described", () => {
  const r = C.analyze({ measurements: [{ name: "Perimeter", value: 2 * Math.PI }, { name: "Width", value: 1 }], targets, tolerance: 0.001, simulations: 200 });
  const pi = r.observed.matches.find((m) => m.target === "pi");
  assert.ok(pi, "pi should match");
  assert.match(pi.expression, /^Perimeter( ÷ Width)? ÷ 2$/);
  assert.ok(pi.errorPct < 0.1);
});

test("results are reproducible with the same seed", () => {
  const opts = { measurements: [{ name: "A", value: 230.33 }, { name: "B", value: 146.6 }, { name: "C", value: 186.4 }], targets, tolerance: 0.005, simulations: 300, seed: 7 };
  assert.deepEqual(C.analyze(opts), C.analyze(opts));
});

test("looser rules raise the number of matches expected by chance", () => {
  const base = { measurements: [{ name: "A", value: 3.7 }, { name: "B", value: 1.9 }, { name: "C", value: 5.2 }], targets, tolerance: 0.005, simulations: 400, seed: 3 };
  const strict = C.analyze({ ...base, multipliers: false, decimalShift: false });
  const loose = C.analyze({ ...base, multipliers: true, decimalShift: true });
  assert.ok(loose.expected > strict.expected);
  assert.ok(loose.candidates > strict.candidates);
});

test("p-value and histogram are well formed", () => {
  const r = C.analyze({ measurements: [{ name: "A", value: 12.3 }, { name: "B", value: 4.56 }], targets, tolerance: 0.01, simulations: 500, seed: 11 });
  assert.ok(r.pValue > 0 && r.pValue <= 1);
  assert.equal(r.histogram.reduce((a, b) => a + b, 0), 500);
  assert.ok(r.expected >= 0);
});

test("bad input is explained", () => {
  assert.throws(() => C.analyze({ measurements: [], targets }), /at least one measurement/);
  assert.throws(() => C.analyze({ measurements: [{ name: "A", value: -2 }], targets }), /positive/);
  assert.throws(() => C.analyze({ measurements: [{ name: "A", value: 2 }], targets: [] }), /constant/);
});

test("the parser reads name = value lines", () => {
  assert.deepEqual(C.parseLines("Base = 230.33\nHeight: 146.6\n\n# comment\n 3.14 "),
    [{ name: "Base", value: 230.33 }, { name: "Height", value: 146.6 }, { name: "Value 3", value: 3.14 }]);
});
