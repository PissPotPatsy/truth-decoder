"""Run the pipeline over every gold claim and compare with the hand-graded verdicts.

Usage (from backend/):  python -m scripts.eval_gold [--preset mixed|claude|gpt|gemini|local] [--claims ID ...] [--out report.json]

Without --preset it uses the line-up saved from the Models screen.

Runs on a fresh in-memory copy of the gold set, so your working database is never touched.
Reports exact-grade accuracy, near misses (one step away on the scale), and the Brier score of
the reported confidence. Track these across model or prompt changes.
"""
import argparse
import json
import time

from app.config import Settings
from app.db import init_db, make_engine, make_session_factory
from app.grades import SUPPORT_RANK
from app.main import GOLD_PATH, build_embedder, build_llm
from app.providers import PRESETS, apply_preset
from app.pipeline.adjudicate import adjudicate
from app.seed import load_gold, seed


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--preset", choices=sorted(PRESETS))
    ap.add_argument("--claims", nargs="*")
    ap.add_argument("--out")
    args = ap.parse_args()

    settings = Settings.from_env(overrides={"database_url": "sqlite://"})
    llm = build_llm(settings)
    if args.preset:
        if not hasattr(llm, "config"):
            raise SystemExit("--preset needs TD_LLM_MODE=live.")
        llm.config = apply_preset(llm.config, args.preset)
    embedder = build_embedder(settings, llm)
    gold = load_gold(GOLD_PATH)
    engine = make_engine("sqlite://")
    init_db(engine)
    session = make_session_factory(engine)()
    seed(session, gold, embedder=embedder)

    rows, brier = [], []
    for c in gold["claims"]:
        if args.claims and c["claim_id"] not in args.claims:
            continue
        t0 = time.time()
        v = adjudicate(session, c["claim_id"], llm, embedder, settings)
        expected, got = c["gold"]["grade"], v["grade"]
        exact = got == expected
        near = (not exact and got in SUPPORT_RANK and expected in SUPPORT_RANK
                and abs(SUPPORT_RANK[got] - SUPPORT_RANK[expected]) == 1)
        if v["confidence"] is not None:
            brier.append((v["confidence"] - (1.0 if exact else 0.0)) ** 2)
        rows.append({"claim_id": c["claim_id"], "gold": expected, "got": got, "confidence": v["confidence"],
                     "exact": exact, "near": near, "needs_review": v["needs_review"], "seconds": round(time.time() - t0, 1),
                     "notes": v["notes"]})
        mark = "ok  " if exact else ("near" if near else "MISS")
        print(f"{mark} {c['claim_id']:<20} gold={expected:<22} got={str(got):<22} conf={v['confidence']}")

    n = len(rows)
    summary = {"judge": llm.name_for("judge"), "claims": n,
               "exact": round(sum(r["exact"] for r in rows) / n, 3) if n else None,
               "exact_or_near": round(sum(r["exact"] or r["near"] for r in rows) / n, 3) if n else None,
               "brier": round(sum(brier) / len(brier), 3) if brier else None}
    print("\n" + json.dumps(summary, indent=2))
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump({"summary": summary, "rows": rows}, f, indent=2)


if __name__ == "__main__":
    main()
