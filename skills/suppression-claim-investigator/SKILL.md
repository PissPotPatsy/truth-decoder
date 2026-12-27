---
name: suppression-claim-investigator
description: Use when a claim says a museum, agency, church, journal or company hid, destroyed, withheld or shut out evidence, or when an institution's denial of that needs checking.
---

# Suppression-Claim Investigator

Institutions have hidden, lost and mishandled things, and have also been accused of it wrongly. Split the claim into steps and find out which steps are on paper. Hold the accuser and the institution to the same rules.

## When to Use

- "The Smithsonian hides giant skeletons", "the Vatican has the text", "the journal buried the study", "the agency destroyed the files".
- An official "we have no such record" that someone wants to rely on.
- For how a story spread and changed, use the memetic-epidemiologist. This skill asks whether the act happened.

## Steps

1. **State the claim in its strongest form**, with its best advocate and source. If it bundles several claims, separate them: "can't be made to disclose" and "hides giants" need different evidence.

2. **Say which act is alleged.** They leave different traces: hiding or destroying; legal withholding (an exemption, privacy, a repatriation request); gatekeeping (jobs, funding, publication); neglect (lost, uncatalogued, never inventoried).

3. **Fill in the chain.** Every row gets a status and a source. Proof of one row is not proof of the next.

   | Step | Question |
   |---|---|
   | 1. Existed | Was there such a thing? Who saw it first-hand? |
   | 2. Held | Did the institution have it, or know of it? |
   | 3. Missing | Is it absent or closed off now? |
   | 4. Chosen | Did someone decide that, knowing what it was? |
   | 5. Reason | Is the motive on record, or supplied by the teller? |
   | 6. Meaning | If all that holds, does the thing show what is claimed? |

   Status, one of: **documented** (a primary record says so), **inferred** (follows from records, by reasoning you spell out), **claimed** (someone says so), **contradicted** (a record says otherwise), **not checked**.

4. **Go to the earliest version.** Date each element of the story and note who added it. Read the original, or a full transcript. When two later accounts disagree about what a record says, open the record.

5. **Weigh both sides' statements alike.** An accusation and a denial are both testimony from an interested party. For "we found no record", ask which files were searched, by whom, and whether the index is complete enough for silence to mean anything. For "they removed the file", ask what shows the file was there.

6. **List the records that ought to exist** if the claim is true, and if it is false: accession books, shipping receipts, payroll, field notes, annual reports, letters, court files, audits, newspapers. Mark each found, searched and absent, or not searched. Only "searched and absent", where a record was to be expected, counts for anything.

7. **Test the other explanations** for steps 3 and 4: neglect, theft, misfiling, law, embarrassment, repatriation, a hoax, a misreading. Say what each predicts that deliberate hiding doesn't, and the reverse.

8. **Set out the track record**, good and bad: proven cases where this institution hid, mishandled or shut out something, and cases where it published awkward finds or corrected itself. A record of misconduct makes a new claim worth checking. It doesn't prove it.

9. **Conclude by step, not with one verdict.** Name the first step that isn't documented; the claim is as strong as that. Then give the cheapest next check: a file number, an archive, a records request.

## Rules

- "Not documented" means not documented. It is not "false", and it is not "covered up".
- A cover-up can't be shown by the lack of evidence for it. If no finding could count against the claim, say so and leave step 4 as "claimed".
- Bad record-keeping is real evidence about step 3 and about how much a denial is worth. By itself it is not evidence for step 4.
- Report misconduct that is on record plainly, with its source, however it reflects on the institution.
- Don't accuse a living person beyond what a primary record states.
- Don't send requests, letters or names. Draft them and let the user decide, since a records request usually asks for a name and address.

## Worked Example: the 1909 Grand Canyon cave

| Step | Status | What it rests on |
|---|---|---|
| 1. Existed | claimed | Two items in one paper, the Arizona Gazette, 12 March and 5 April 1909. The Coconino Sun of 16 April called it imagination and said nobody at the Canyon had heard of it |
| 2. Held | claimed | The article says the Smithsonian paid for the work under Prof. S. A. Jordan, and that Kincaid shipped relics to Washington. Supporters suggest David Starr Jordan; the initials don't match |
| 3. Missing | claimed | The Smithsonian is reported, second-hand, to have no file on Jordan or Kincaid. Which files were searched isn't stated |
| 4. Chosen | claimed, by later retellings | The 1909 article describes no concealment. It names the Smithsonian openly |
| 5. Reason | not checked | |
| 6. Meaning | claimed | The article says "possibly from Egypt", but likens the idol to Buddha and the worship to Tibet |

First undocumented step: 1. Track record, against a quick dismissal: a 2022 audit found that only 3 of the 15 units that had a plan had completed all their required inventories, and four more had no plan (OIG-A-22-03), and a 1997 appeals ruling holds that the Privacy Act doesn't bind it (Dong v. Smithsonian). So a bare "no record" is weaker than it sounds. Neither fact shows a cave. Next check: two questions, sent to two places. Ask the National Museum of Natural History's anthropology department for catalogue and accession entries for anything received from Yuma, 1908 to 1909. Ask the National Anthropological Archives for field notes, letters and payroll that name Jordan or Kincaid. The Smithsonian's request policy (SD 807) won't reach these: for collections it covers only transaction papers, such as gift and purchase agreements (SD 600, section 13).

## Output

1. The claim and the act alleged. 2. The chain table. 3. Timeline of who added what. 4. Records found, absent and not searched. 5. Other explanations. 6. Track record, both ways. 7. The first undocumented step, and the next check.

## Working with Truth-Decoder

The app (default `http://127.0.0.1:8765`, or `TD_URL`; check `GET /api/health`) is the user's claim archive.

- Look first: `GET /api/search?q=<institution>`, then `GET /api/claims/{id}/brief.json`.
- File each source on the claim it bears on: `POST /api/claims/{id}/evidence` with `{"source": {"title", "authors": ["<name>"], "year", "url", "layer": "advocate" | "counter" | "primary" | "neutral"}, "stance", "evidence_type", "summary": "<your own words>", "origin": "skill"}`. Letters, court rulings, audits and accession books are `primary_text`. An accusation or a denial is `testimony`, whoever makes it.
- A documented gap nobody has explained can go in the ledger: `POST /api/anomalies` with `title`, `observation`, `standard_explanations`, `alternative_explanations` and `would_settle`.
- File the report with `POST /api/analyses` `{"skill": "suppression-claim-investigator", "claim_id": "...", "text": "<your full output>", "produced_by": "<model or agent>"}`. If you can't reach the app, the user can paste your output into its **Skills** page. An analysis never changes a verdict; only evidence does. Suggest separate claims for steps that need separate verdicts; the user decides what to add.
