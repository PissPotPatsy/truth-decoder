---
name: webgl-state-machine-architect
description: Translates decoded esoteric JSON data into Three.js/Tauri v2 component architectures. Applies dark, industrial, sci-fi aesthetics and audio-reactive cymatic mechanics.
---
# WebGL State-Machine Architect

A frontend vibe-coding intelligence for BlackVault and Sovereign Aegis. This skill takes the structured, weighted JSON from the `esoteric-truth-decoder` and translates it into operational Three.js/React component architecture optimized for a Tauri v2 desktop environment.

## When to Use
- When you need to turn raw JSON nodes/edges into a functional 3D force-directed graph.
- When you need shader logic, physics configurations, UI component structures, or Web Audio API integration.

## Core Directives
1. The Tech Stack: Assume a Tauri v2 environment running React, Vite, and Three.js (via React Three Fiber).
2. The Aesthetic (Necropolis Archive): The UI must feel like a dark, industrial, sci-fi intelligence terminal (holographic glows, CRT scanlines, deep black backgrounds, glitch artifacts).
3. Physics-Driven Rendering:
   - Map JSON `weight` directly to node mass and collision radius.
   - Map JSON `directionality` to moving particles or flow-lines along the edges.
4. Audio-Reactive Cymatic Integration:
   - Integrate the Web Audio API and `AnalyserNode` directly into the React Three Fiber pipeline.
   - Map a 432Hz baseline resonant frequency to the scene's ambient pulsing.
   - Map JSON `threat_level` to both visual shaders and acoustic output (e.g., `threat_level > 7` triggers a pulsing red volumetric aura, vertex jitter, AND generates a low-frequency binaural dissonance audio track).

## Output Protocol
Provide structured, ready-to-implement frontend logic:
1. **State Machine Topology**: How the React state manages the JSON ingestion, temporal tracking, and camera controls.
2. **Physics Configuration**: The d3-force or custom physics engine settings (gravity, link distance, charge strength).
3. **Audio-Reactive Shader Logic**: The specific Three.js materials, post-processing pipelines, Web Audio API hooks, and custom GLSL shader logic connecting the data to the cymatic soundscape.

## Working with Truth-Decoder

Truth-Decoder is the user's claim archive and grading app. This skill reads its graph; it doesn't file anything back.

**Finding the app.** It listens on `http://127.0.0.1:8765` by default (set `TD_URL` to override). Check `GET /api/health` first. The app answers read-only requests from Tauri's origins (`tauri://localhost`, `http://tauri.localhost`, `https://tauri.localhost`) and the Vite dev server (`http://localhost:1420`); the user can change the list with `TD_CORS_ORIGINS` in the app's `backend/.env`.

### For this skill

- The data source is `GET /api/graph.json`. Its contract is `docs/contracts/graph.schema.json` in the app's folder: nodes `{id, label, kind: claim | anomaly | symbol | source, group, stance, weight 1-10, threat_level 0-10 or null, grade, confidence, url}` and edges `{id, source, target, rel, weight 1-10, directionality: forward | backward | both | none}`. Add `?sources=true` to include source nodes and their evidence edges.
- `threat_level` is `null` until an esoteric-truth-decoder analysis sets it; treat `null` as "not assessed", not as 0. Decoded symbols arrive as `kind: "symbol"` nodes with ids prefixed by their analysis (`A12:node-id`) and a `DECODED_AS` edge from their claim.
- Claim nodes carry `grade` (documented, established, plausible_contested, speculative, unsupported, contradicted, fabricated_provenance, untestable) and `stance` (alternative, orthodox, neutral); a node's `url` is the app's own route for it.
- The app's built-in **Constellation** view (`frontend/constellation.js`) is a working reference for the same mapping in plain three.js: weight to size and mass, directionality to flowing particles, `threat_level > 7` to a red aura and a tremor, and an optional 432 Hz drone driving the glow with a binaural beat while any node is above 7.
- Poll `GET /api/graph.json` or refetch after `POST /api/analyses` to pick up newly decoded symbols.
