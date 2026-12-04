#!/usr/bin/env node
/* The coincidence test from the command line, for agents and n8n.

   node tools/coincidence-cli.js --numbers "Base side = 230.33, Height = 146.6" [--targets constants|precession|both]
        [--tolerance 0.005] [--spread 2] [--simulations 3000] [--no-multipliers] [--decimal-shift] [--json]
   echo '{"measurements":[{"name":"Height","value":146.6}],"targets":"both"}' | node tools/coincidence-cli.js --stdin

   It counts how many target constants your numbers match, then repeats the search on thousands of random sets
   of numbers of similar size. The p-value is how often chance does at least as well. Choose the targets, the
   tolerance and the rules before looking at the numbers. */
const path = require("path");
const TD = require(path.join(__dirname, "..", "frontend", "coincidence.js"));

function targetSet(name) {
  if (Array.isArray(name)) return name;
  if (name === "precession") return TD.PRECESSION_TARGETS;
  if (name === "both") return [...TD.DEFAULT_TARGETS, ...TD.PRECESSION_TARGETS];
  return TD.DEFAULT_TARGETS;
}

function parseArgs(argv) {
  const o = { targets: "constants", multipliers: true, decimalShift: false };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i], next = () => argv[++i];
    if (a === "--numbers") o.numbers = next();
    else if (a === "--targets") o.targets = next();
    else if (a === "--extra") o.extra = next();
    else if (a === "--tolerance") o.tolerance = Number(next());
    else if (a === "--spread") o.spread = Number(next());
    else if (a === "--simulations") o.simulations = Number(next());
    else if (a === "--seed") o.seed = Number(next());
    else if (a === "--no-multipliers") o.multipliers = false;
    else if (a === "--decimal-shift") o.decimalShift = true;
    else if (a === "--json") o.json = true;
    else if (a === "--stdin") o.stdin = true;
    else if (a === "--help" || a === "-h") o.help = true;
    else throw new Error(`Unknown option ${a}`);
  }
  return o;
}

function run(o) {
  const measurements = o.measurements || TD.parseLines(String(o.numbers || "").replace(/,\s*(?=[^0-9])/g, "\n"));
  const targets = targetSet(o.targets).concat(o.extra ? TD.parseLines(String(o.extra).replace(/,\s*(?=[^0-9])/g, "\n")) : []);
  return TD.analyze({ measurements, targets, tolerance: o.tolerance ?? 0.005, spread: o.spread ?? 2, simulations: o.simulations ?? 3000,
    multipliers: o.multipliers !== false, decimalShift: !!o.decimalShift, seed: o.seed ?? 1 });
}

function main() {
  let o = parseArgs(process.argv.slice(2));
  if (o.help) { console.log(require("fs").readFileSync(__filename, "utf8").split("*/")[0].replace(/^#!.*\n\/\* ?/, "")); return; }
  if (o.stdin) o = { ...o, ...JSON.parse(require("fs").readFileSync(0, "utf8")), json: true };
  const r = run(o);
  if (o.json) { console.log(JSON.stringify(r, null, 1)); return; }
  const verdict = r.pValue < 0.01 ? "Unlikely to be chance under this model" : r.pValue < 0.05 ? "Possibly more than chance" : "Easily explained by chance";
  console.log(`${verdict}. Matched ${r.observed.hits} of ${r.targets} targets; random sets match ${r.expected.toFixed(2)} on average and do at least as well ${(r.pValue * 100).toFixed(1)}% of the time (p = ${r.pValue.toFixed(3)}).`);
  for (const m of r.observed.matches) console.log(`  ${m.target}: ${m.expression} (off by ${m.errorPct.toFixed(3)}%)`);
  console.log("Not chance isn't the same as hidden knowledge: a simple design rule can produce several matches at once.");
}

if (require.main === module) {
  try { main(); } catch (e) { console.error(e.message); process.exit(1); }
}
module.exports = { run, targetSet };
