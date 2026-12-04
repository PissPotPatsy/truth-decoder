const test = require("node:test");
const assert = require("node:assert");
const { execFileSync } = require("node:child_process");
const path = require("node:path");
const { run, targetSet } = require("../../tools/coincidence-cli.js");

const CLI = path.join(__dirname, "..", "..", "tools", "coincidence-cli.js");

test("target sets", () => {
  assert.strictEqual(targetSet("precession").length, 5);
  assert.strictEqual(targetSet("both").length, targetSet("constants").length + 5);
});

test("run finds the pyramid's pi and phi", () => {
  const r = run({ numbers: "Base side = 230.33, Height = 146.6, Slant height = 186.42", simulations: 500 });
  const names = r.observed.matches.map((m) => m.target);
  assert.ok(names.includes("pi") && names.some((n) => n.startsWith("phi")));
});

test("json over stdin", () => {
  const out = execFileSync("node", [CLI, "--stdin"], { input: JSON.stringify({ measurements: [{ name: "Rise", value: 14 }, { name: "Run", value: 11 }], targets: "constants", simulations: 300 }) });
  const r = JSON.parse(out.toString());
  assert.ok(r.pValue > 0 && r.pValue <= 1 && Array.isArray(r.histogram));
});
