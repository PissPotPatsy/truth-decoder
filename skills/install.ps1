# Copy the eleven skills into Claude Code's and Gemini CLI's user skill folders.
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$skills = "esoteric-truth-decoder", "archaeoastronomy-verifier", "memetic-epidemiologist", "webgl-state-machine-architect",
  "archaeological-intelligence-orchestrator", "geological-weathering-evaluator", "megalithic-engineering-calculator",
  "anomalous-archaeometry-analyzer", "universal-symbol-tracer",
  "fair-test-planner", "suppression-claim-investigator"
foreach ($dest in "$HOME\.claude\skills", "$HOME\.gemini\skills") {
  New-Item -ItemType Directory -Force -Path $dest | Out-Null
  foreach ($s in $skills) {
    if (Test-Path "$dest\$s") { Remove-Item -Recurse -Force "$dest\$s" }
    Copy-Item -Recurse "$here\$s" "$dest\$s"
  }
  Write-Host "Installed into $dest"
}
