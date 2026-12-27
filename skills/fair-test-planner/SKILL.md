---
name: fair-test-planner
description: Use before testing any contested claim (alignments, codes, hidden rooms, psi, dating, patterns) or judging someone else's test, so a yes can be believed and a no is fair.
---

# Fair-Test Planner

Write the test down, with its pass mark, before anyone looks at the answer. Then a pass can't be waved away as luck, and a miss can't be used to dismiss a claim the test was too weak to see.

## When to Use

- Before running numbers on a claim: star alignments, sites on a line, numbers in monuments, images of hidden rooms, psi scores, erosion ages, vase precision.
- When judging a published test, for or against a claim: fill in the plan from what they did and see which lines are blank.
- Not for looking up a fact, or for exploring data to get ideas. Exploring is fine; label it "exploring" and test the idea on data that didn't suggest it.

## The Plan

Fill in every line. Write "none" or "unknown" rather than leaving one out.

1. **Claim**: in its supporters' strongest form, with their own source and settings. Use their method first; your variations come second.
2. **Rival**: the account it competes with, put through the same test with the same pass mark.
3. **Already seen**: results, pictures or data that anyone involved has looked at.
4. **Data**: which records, and what is left out and why. Drop the cases that suggested the pattern; they can't also confirm it.
5. **Score**: one number, and which direction counts as a pass. Other scores are extras that never decide.
6. **Decoys**: cases that should not pass, made the same way as the target (same size, depth, region, number of free choices). Random points on a map are not like-for-like if the target was chosen through famous places.
7. **Pass mark**: a number, set now. Default: beats 99 in 100 decoys. There must be enough decoys to reach it: 200 decoys can't give better than 1 in 201.
8. **Tries**: how many settings, sites, dates or versions will be run. Every run is logged and counted, none dropped. Correct for the count (Holm), or name one main run in advance.
9. **Planted target**: put a known effect into the real data and find the smallest one the test catches. Also run data with any effect scrambled out; it must fail.
10. **Outcomes**: say in advance what each result will be called.

| Result | Planted target caught at the size claimed? | Call it |
|---|---|---|
| Passes, scrambled data fails | either | Shown by this test; repeat on fresh data |
| Passes, scrambled data also passes | either | Test broken; no verdict |
| Misses | yes | Not shown, and an effect that size is ruled out here |
| Misses | no, or never tried | Can't tell. Never "disproved" |

## Steps

1. Write the plan to a file. Record its date and `sha256sum` before computing any score.
2. If you can, hide which case is the target until every score is written.
3. Run it. If something must change, add a dated note saying what, why, and what had been seen by then. Changes made after seeing the target's score make that run exploratory.
4. Report in this order: the call from the table, target against decoys, number of tries, smallest effect the test could have caught, what it can't settle, and changes to the plan.
5. Read the report once as a supporter and once as a sceptic. Fix whatever either would fairly call rigged.

## Worked Example

Claim: famous ancient sites lie on one great circle (Jim Alison). 134 researched sites; the 9 at places that define the circle were dropped. Score: other sites within 100 km. Decoys: 10,000 circles, each through two sites from the same list. Pass mark: 1 in 100. Planted: extra sites moved onto the circle.

Result: 0 of 125 other sites within 100 km; a typical decoy had 5. But 18 planted sites were needed to pass, more than the 8 the plan allowed. The call is **can't tell**, not "disproved": this list is too small and too European to judge the circle. Next step: a larger list with even coverage. Leaving in the 9 defining sites would have looked like near-support (p = 0.05), which is the pattern confirming itself.

## Common Mistakes

- Setting the pass mark after seeing the score, or moving it for one side.
- Reporting the best of many tries without the count.
- Asking for a mechanism as part of the test. How it works is a separate question from whether it happens.
- Calling a miss a disproof with no planted target.
- Testing a weakened version of the claim, or settings its authors never used.

## Working with Truth-Decoder

The app (default `http://127.0.0.1:8765`, or `TD_URL`; check `GET /api/health`) is the user's claim archive.

- Start from `GET /api/claims/{id}/brief.json`. The rival account and the evidence on both sides fill lines 1 to 3. For an anomaly, `would_settle` in `GET /api/anomalies/{id}` is often the test to plan.
- Ready-made chance figures: `POST /api/sky/alignment` (`joint_baseline`, `joint_baseline_full`), `GET /api/sites/{id}/orientation` (`chance_sun_moon`), and `node tools/coincidence-cli.js` for numbers.
- File the plan, its hash and the report with `POST /api/analyses` `{"skill": "fair-test-planner", "claim_id": "...", "text": "<your full output>", "produced_by": "<model or agent>"}` (or `anomaly_id`, or `site_id` for a place in the atlas). If you can't reach the app, the user can paste your output into its **Skills** page.
- An analysis never changes a verdict. Published tests you find go in as evidence, whichever way they point: `POST /api/claims/{id}/evidence`, with `authors` as a list. Don't file your own run as if it were a published source.
