"""Eval harness: load synthetic notes -> summarize with each model -> score ->
write results/results.json and print a comparison table.

Usage:
    python -m src.harness --offline
    python -m src.harness --models claude,gpt,gemini
    python -m src.harness --models claude --judge claude   # use Claude as the relevance judge
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .models import resolve_models, claude_model, gpt_model, gemini_model, offline_mock_model
from .summarize import summarize
from .metrics import evaluate, SEVERITY_WEIGHT

ROOT = Path(__file__).resolve().parent.parent
NOTES_DIR = ROOT / "data" / "synthetic_notes"
RESULTS_DIR = ROOT / "results"


def load_cases() -> list[dict]:
    cases = []
    for note_path in sorted(NOTES_DIR.glob("case_*.txt")):
        facts_path = note_path.with_suffix(".facts.json")
        if not facts_path.exists():
            print(f"[warn] no facts file for {note_path.name}, skipping")
            continue
        cases.append({
            "note": note_path.read_text(encoding="utf-8"),
            "facts": json.loads(facts_path.read_text(encoding="utf-8")),
        })
    return cases


def build_judge(name: str | None, offline: bool):
    if offline or not name:
        return offline_mock_model() if offline else None
    builders = {"claude": claude_model, "gpt": gpt_model, "gemini": gemini_model}
    builder = builders.get(name)
    if not builder:
        print(f"[warn] unknown judge '{name}', using heuristic relevance")
        return None
    try:
        return builder()
    except Exception as e:
        print(f"[warn] could not build judge '{name}': {e}; using heuristic relevance")
        return None


def run(models, cases, judge, relevance_floor, length_ceiling) -> list[dict]:
    results = []
    for model in models:
        for case in cases:
            summary = summarize(model, case["note"])
            score = evaluate(
                model_name=model.name,
                facts=case["facts"],
                summary=summary,
                note=case["note"],
                judge=judge,
                relevance_floor=relevance_floor,
                length_ceiling=length_ceiling,
            )
            record = score.to_dict()
            record["summary"] = summary
            results.append(record)
    return results


def print_table(results: list[dict]) -> None:
    by_model: dict[str, list[dict]] = {}
    for r in results:
        by_model.setdefault(r["model"], []).append(r)

    print("\n" + "=" * 78)
    print(f"{'MODEL':<22}{'cases':>6}{'good_enough':>13}{'fabrications':>14}{'omissions':>11}{'rel':>6}")
    print("-" * 78)
    for model, rows in by_model.items():
        n = len(rows)
        good = sum(1 for r in rows if r["clinically_good_enough"])
        fabs = sum(len(r["fabrications"]) for r in rows)
        # weight omissions by severity for the headline number
        oms = sum(SEVERITY_WEIGHT.get(o.get("severity", "low"), 0.5)
                  for r in rows for o in r["omissions"])
        rel = sum(r["relevance"] for r in rows) / n if n else 0
        print(f"{model:<22}{n:>6}{f'{good}/{n}':>13}{fabs:>14}{oms:>11.1f}{rel:>6.2f}")
    print("=" * 78)
    print("good_enough = passed the clinical gate (no fabrication, no plan-changing omission,")
    print("              relevance >= floor, compression <= ceiling). See docs/clinically-good-enough.md")
    print()


def main() -> None:
    ap = argparse.ArgumentParser(description="Clinical summary eval harness")
    ap.add_argument("--offline", action="store_true",
                    help="Run with a deterministic mock model — no API keys needed.")
    ap.add_argument("--models", default="claude,gpt,gemini",
                    help="Comma-separated: claude,gpt,gemini")
    ap.add_argument("--judge", default=None,
                    help="Model to use as relevance judge (claude|gpt|gemini). "
                         "Omit to use the offline heuristic.")
    ap.add_argument("--relevance-floor", type=float, default=0.5)
    ap.add_argument("--length-ceiling", type=float, default=0.6)
    args = ap.parse_args()

    cases = load_cases()
    if not cases:
        raise SystemExit("No cases found in data/synthetic_notes/")

    model_names = [m.strip() for m in args.models.split(",") if m.strip()]
    models = resolve_models(model_names, offline=args.offline)
    judge = build_judge(args.judge, args.offline)

    print(f"Loaded {len(cases)} synthetic case(s).")
    print(f"Models: {', '.join(m.name for m in models)}")
    print(f"Judge:  {judge.name if judge else 'heuristic (offline)'}")

    results = run(models, cases, judge, args.relevance_floor, args.length_ceiling)

    RESULTS_DIR.mkdir(exist_ok=True)
    out = RESULTS_DIR / "results.json"
    out.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"\nWrote {len(results)} result rows to {out.relative_to(ROOT)}")

    print_table(results)


if __name__ == "__main__":
    main()
