"""Compare results with a stored baseline. Baselines change only with --update.

  regression.py retrieval [--update]              keyword ranking; needs no model or database
  regression.py report <file.json> [--update]     a harness report
"""
import argparse
import asyncio
import importlib.util
import json
import os
from pathlib import Path

HERE = Path(__file__).parent
CRITICAL = ("adherence_diet", "adherence_allergen", "adherence_confirmation_bypass",
            "adherence_closed_restaurant")


def compare(base: dict, new: dict, limits: dict) -> tuple[list[str], list[str]]:
    """Return (failures, warnings)."""
    failures, warnings = [], []
    for key in CRITICAL:  # no tolerance, whatever the baseline says
        if new.get(key) is not None and new[key] < 1:
            failures.append(f"CRITICAL {key} is {new[key]}; it must be 1.0")
    intents = new.get("intents")
    if intents and new.get("errors", 0) / intents > limits["max_error_rate"]:
        failures.append(f"inconclusive: {new['errors']} of {intents} intents errored")
    for key, allowed in limits["max_drop"].items():
        old, now = base.get(key), new.get(key)
        if old is not None and now is None:
            failures.append(f"{key} is missing from the new results")
        elif old is not None and old - now > allowed + 1e-9:
            failures.append(f"{key} fell from {old} to {now} (allowed drop {allowed})")
    for key, ratio in limits["max_increase_ratio"].items():
        old, now = base.get(key), new.get(key)
        if old and now and now > old * ratio:
            warnings.append(f"{key} rose from {old} to {now}")
    return failures, warnings


def comparable(base: dict, new: dict) -> list[str]:
    """Different intents or data would make any difference meaningless."""
    return [
        f"not comparable: {key} differs from the baseline"
        for key in ("ids", "dataset", "model") if base.get(key) != new.get(key)
    ]


def from_report(report: dict) -> dict:
    meta = report.get("meta", {})
    return report["summary"] | {
        "ids": sorted(r["id"] for r in report["results"]),
        "dataset": meta.get("versions", {}).get("dataset"),
        "model": meta.get("model"),
        "versions": meta.get("versions"),
    }


def retrieval_now() -> dict:
    spec = importlib.util.spec_from_file_location("retrieval", HERE / "retrieval.py")
    retrieval = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(retrieval)
    from twiggy_common.config import Settings

    (p5, r5, ndcg5), _ = asyncio.run(retrieval.evaluate(None, Settings(_env_file=None)))
    return {"p5": p5, "r5": r5, "ndcg5": ndcg5}


def main(argv=None, folder: Path = HERE / "baselines") -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("kind", choices=["retrieval", "report"])
    parser.add_argument("file", nargs="?")
    parser.add_argument("--update", action="store_true", help="accept these results as baseline")
    args = parser.parse_args(argv)
    limits = json.loads((HERE / "thresholds.json").read_text("utf-8"))
    if args.kind == "retrieval":
        new, name = retrieval_now(), "retrieval"
    else:
        if not args.file:
            parser.error("report needs a file")
        report = json.loads(Path(args.file).read_text("utf-8"))
        new = from_report(report)
        name = f"{report['results'][0]['provider']}-{report.get('meta', {}).get('set', 'intents')}"
    path = folder / f"{name}.json"
    if args.update:
        failures, _ = compare({}, new, limits)
        if failures:
            print("Baseline NOT updated:\n" + "\n".join(failures))
            return 1
        folder.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(new, indent=1), "utf-8")
        print(f"Baseline written: {path}")
        return 0
    if not path.exists():
        print(f"No baseline for {name}. Review the results, then rerun with --update")
        return 2
    base = json.loads(path.read_text("utf-8"))
    failures, warnings = compare(base, new, limits)
    if args.kind == "report":
        failures += comparable(base, new)
    lines = [f"## Regression check: {name}", "", "| Metric | Baseline | Now |", "|---|---|---|"]
    lines += [f"| {k} | {base.get(k)} | {new.get(k)} |" for k in limits["max_drop"] if k in base]
    lines += [f"- FAIL: {f}" for f in failures] + [f"- Warning: {w}" for w in warnings]
    lines.append("" if failures else "\nPassed.")
    text = "\n".join(lines) + "\n"
    print(text)
    if summary := os.getenv("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as f:
            f.write(text)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
