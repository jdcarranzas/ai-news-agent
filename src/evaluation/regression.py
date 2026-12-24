"""Deterministic regression of the filter evaluation: no network, no LLM.

Recomputes the metrics from the judgments recorded in ``evaluation_report.json`` and
compares them with the saved ones and with the golden dataset. It catches a change in
the metrics code or in the golden set; it does NOT detect that a new prompt or model
makes the filter worse (that needs a real run of ``src.evaluation.evaluator``).

Run with:  python -m src.evaluation.regression   (writes ``metrics.extra.json``)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from src.evaluation.evaluator import DATASET_PATH, REPORT_PATH, FilterEvaluator, load_dataset

JUDGMENTS_PATH = REPORT_PATH.with_suffix(".json")
EXTRA_PATH = Path("metrics.extra.json")


def find_differences(report: dict[str, Any], dataset: dict[str, Any]) -> list[str]:
    """Every mismatch between the recorded run, the golden set and the recomputed metrics."""
    golden = {
        case["id"]: (case["title"], case["expected_relevant"], case.get("expected_score"))
        for case in dataset["test_cases"]
    }
    recorded = {
        r["test_case_id"]: (r["title"], r["expected"], r["expected_score"])
        for r in report["results"]
    }
    differences = [
        f"case {case_id}: golden set {golden.get(case_id)}, report {recorded.get(case_id)}"
        for case_id in sorted(golden.keys() | recorded.keys())
        if golden.get(case_id) != recorded.get(case_id)
    ]
    saved = report["metrics"]
    recomputed = FilterEvaluator.calculate_metrics(report["results"])
    differences += [
        f"metric {name}: saved {saved.get(name)}, recomputed {recomputed.get(name)}"
        for name in sorted(saved.keys() | recomputed.keys())
        if saved.get(name) != recomputed.get(name)
    ]
    return differences


def build_extra(report: dict[str, Any]) -> dict[str, Any]:
    """``metrics.extra.json`` for the portfolio contract (STANDARD.md §9)."""
    metrics, date = report["metrics"], report["evaluated_at"][:10]
    dataset = (
        f"golden_dataset.json v{report['dataset_version']}, "
        f"recorded run of {report['model']} on {date}"
    )
    evals: list[dict[str, Any]] = [
        {"name": f"filter_{name}", "value": round(metrics[key], 4), "dataset": dataset}
        for name, key in (
            ("f1", "f1_score"),
            ("precision", "precision"),
            ("recall", "recall"),
            ("accuracy", "accuracy"),
            ("score_mae", "score_mae"),
        )
    ]
    evals[-1]["higher_is_better"] = False
    return {
        "evals": evals,
        "extra": {
            "recorded_eval": {
                "model": report["model"],
                "date": date,
                "cases": metrics["total"],
                "threshold": report["threshold"],
            }
        },
    }


def main(
    report_path: Path = JUDGMENTS_PATH,
    dataset_path: Path = DATASET_PATH,
    extra_path: Path = EXTRA_PATH,
) -> int:
    report = json.loads(report_path.read_text(encoding="utf-8"))
    differences = find_differences(report, load_dataset(dataset_path))
    if differences:
        print(f"Regression FAILED: {len(differences)} difference(s)")
        for difference in differences:
            print(f"  - {difference}")
        return 1
    extra_path.write_text(json.dumps(build_extra(report), indent=2) + "\n", encoding="utf-8")
    print(f"Regression OK: {len(report['results'])} recorded cases, metrics identical")
    return 0


if __name__ == "__main__":
    sys.exit(main())
