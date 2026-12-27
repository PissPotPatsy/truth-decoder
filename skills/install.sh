#!/usr/bin/env bash
# Copy the eleven skills into Claude Code's and Gemini CLI's user skill folders.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
skills=(esoteric-truth-decoder archaeoastronomy-verifier memetic-epidemiologist webgl-state-machine-architect
        archaeological-intelligence-orchestrator geological-weathering-evaluator megalithic-engineering-calculator
        anomalous-archaeometry-analyzer universal-symbol-tracer
        fair-test-planner suppression-claim-investigator)
for dest in "$HOME/.claude/skills" "$HOME/.gemini/skills"; do
  mkdir -p "$dest"
  for s in "${skills[@]}"; do
    rm -rf "${dest:?}/$s"; cp -R "$here/$s" "$dest/$s"
  done
  echo "Installed into $dest"
done
