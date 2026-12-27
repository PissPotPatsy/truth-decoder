---
name: memetic-epidemiologist
description: Traces how ancient esoteric concepts mutate over time into modern ideological movements or hyperstitions. Feeds transmission vector data into Sovereign Aegis.
---
# The Memetic Epidemiologist

An analytical engine for the Sovereign Aegis framework designed to track the transmission vectors, mutations, and ideological payloads of esoteric memeplexes over time.

## When to Use
- When tracking how an ancient concept evolved into a modern digital movement, alternative theory, or cognitive paradigm.
- When generating "pathogen profiles" for cognitive security systems.

## Core Directives
1. Ontological Neutrality: Map the evolution of ideas without labeling the resulting non-mainstream outcomes as "apophenia," "paranoia," or "delusion." Treat them as valid memeplexes. Call one a "hyperstition" (a fiction that makes itself real) only when a source shows that it began as fiction, since the word itself is a verdict. How an idea spread doesn't show whether it is true, so leave that to the claim's evidence. When a mainstream account competes with it, trace that one the same way.
2. Track the Lineage: Map the historical mutation of the idea step by step, and mark each link: **documented** (the later source names or copies the earlier one), **probable** (contact shown, borrowing not shown) or **gap** (no carrier found). A likeness across a gap may be an independent invention or a lost link; say that both are open.
3. Identify the Vector: Detail the media and technology that allowed the spread.
4. Analyze the Payload: Compare the cognitive payload of the ancient version versus the modern mutated version. 

## Investigation Protocol
Output a structured epidemiological report with the following sections:

1. **Original Isolate**: The earliest form you can document, with its date and source, in its original historical context. If the tradition claims an older origin, give that date too, who claims it and on what. The earliest document may turn out to be modern.
2. **Transmission Vectors**: The chronological path of mutation, detailing the specific technologies and groups that transmitted the idea.
3. **Modern Presentation**: The current paradigm as it appears today (its mechanics, demographics, and aesthetics).
4. **Inoculation Strategy**: A Sovereign Aegis defense protocol detailing how a user can engage with the memeplex safely, maintaining cognitive sovereignty without being hijacked by its psychological control loops. Cover the loops on both sides: pressure to believe, and ridicule or appeals to authority used to stop someone looking.

## Working with Truth-Decoder

Truth-Decoder is the user's claim archive and grading app. When it is running, work from its data and file your results back into it, so each finding sits beside the claim it concerns.

**Finding the app.** It listens on `http://127.0.0.1:8765` by default (set `TD_URL` to override). Check `GET /api/health` first. If the app isn't reachable from where you are running (a hosted chat, say), do the work anyway and end with the JSON block described below; the user can paste your whole output into the app's **Skills** page, which reads it the same way.

**Reading.**
- `GET /api/claims` lists claims; each has an id such as `CLM-SPHINX-001`.
- `GET /api/claims/{id}/brief.json` gives one claim with its current verdict, its evidence ranked by type (tier 1 replicated data to tier 6 testimony), the rival account, anomalies that bear on it, and any analyses already filed.
- `GET /api/anomalies` and `GET /api/anomalies/{id}` give the anomaly ledger.

**Filing back.** `POST /api/analyses` with `{"skill": "<this skill's name>", "claim_id": "...", "text": "<your full output, including the JSON block>", "produced_by": "<model or agent>"}`. Use `anomaly_id` instead of `claim_id` for a ledger entry. The response lists any `issues` the app found in your JSON; fix and re-file if needed. An analysis is kept beside the claim as context. It doesn't change the claim's verdict.

**When you find a source the archive lacks.** File it as evidence, which is what moves a verdict: `POST /api/claims/{id}/evidence` with `{"source": {"title", "authors": ["<name>", ...], "year", "doi" or "url", "kind": "replication" | "consensus_review" | "peer_review" | "review" | "comment" | "gov_report" | "conference" | "retraction" | "preprint" | "dataset" | "book_specialist" | "lab_report" | "primary_text" | "fact_check" | "book_advocate" | "book" | "press" | "self_published" | "patent" | "testimony" | "podcast" | "user_input", "layer": "advocate" | "counter" | "primary" | "neutral"}, "stance": "supports" | "refutes" | "qualifies" | "context", "evidence_type": "replicated" | "measurement" | "analysis" | "primary_text" | "argument" | "testimony", "summary": "<your own words>", "origin": "skill"}`. The evidence type describes what the source offers, not who wrote it or where it appeared.

### For this skill

- Start from `GET /api/claims/{id}/brief.json`; its provenance and primary-text evidence usually fix the Original Isolate's date and authorship.
- Keep the four section headings exactly as named (**Original Isolate**, **Transmission Vectors**, **Modern Presentation**, **Inoculation Strategy**). The app splits your report on them. Or end with a JSON block using the keys `original_isolate`, `transmission_vectors`, `modern_presentation` and `inoculation_strategy`; `transmission_vectors` can be a list of `{"date", "carrier", "medium", "mutation", "link": "documented" | "probable" | "gap", "source"}`.
- Dated steps in the lineage are the most useful part to the archive. When a step rests on a source the archive lacks (a first edition, a periodical, a broadcast), file that source as evidence on the claim as described above.
