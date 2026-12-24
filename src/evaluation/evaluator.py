"""Evaluate NewsFilterAgent against the golden dataset.

Run from the repo root:
    python -m src.evaluation.evaluator
    python -m src.evaluation.evaluator --model openai/gpt-4.1-mini   # compare models
    python -m src.evaluation.evaluator --threshold 5                 # try another cut-off

Outputs ``data/evaluation/evaluation_report.md`` (+ ``.json`` with every result).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

from src.agents.news_filter_agent import NewsFilterAgent
from src.evaluation.metrics import ConfusionMatrix, mean_absolute_error

logger = logging.getLogger(__name__)

DATASET_PATH = Path("data/evaluation/golden_dataset.json")
REPORT_PATH = Path("data/evaluation/evaluation_report.md")
REQUIRED_FIELDS = {"id", "title", "summary", "expected_relevant"}


def load_dataset(path: str | Path) -> dict[str, Any]:
    """Read and validate the golden dataset."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    cases = data.get("test_cases")
    if not cases:
        raise ValueError(f"{path}: no test_cases")
    ids = [case.get("id") for case in cases]
    if len(set(ids)) != len(ids):
        raise ValueError(f"{path}: duplicate test case ids")
    for case in cases:
        missing = REQUIRED_FIELDS - case.keys()
        if missing:
            raise ValueError(f"{path}: case {case.get('id')} missing {sorted(missing)}")
    return data


class FilterEvaluator:
    """Runs the filter agent on every golden case and computes metrics.

    The agent is injectable (tests pass one wired to a fake LLM); by default a
    ``NewsFilterAgent`` with the model from ``.env`` is used. The relevance
    rule is the agent's own (``agent.is_relevant``), so the evaluation measures
    exactly what the pipeline does.
    """

    def __init__(
        self,
        golden_dataset_path: str | Path = DATASET_PATH,
        agent: NewsFilterAgent | None = None,
        *,
        max_concurrent: int = 5,
    ) -> None:
        self.golden_dataset_path = Path(golden_dataset_path)
        self.agent = agent or NewsFilterAgent()
        self.max_concurrent = max_concurrent

    async def evaluate(self) -> dict[str, Any]:
        dataset = load_dataset(self.golden_dataset_path)
        cases = dataset["test_cases"]
        logger.info(
            "📊 Evaluating %s on %d cases (threshold %d)...",
            self.agent.model,
            len(cases),
            self.agent.relevance_threshold,
        )

        semaphore = asyncio.Semaphore(self.max_concurrent)

        async def run(case: dict[str, Any]) -> dict[str, Any]:
            async with semaphore:
                judgment = await self.agent._ajudge_relevance(
                    {"title": case["title"], "summary": case.get("summary", "")}
                )
            predicted = self.agent.is_relevant(judgment)
            return {
                "test_case_id": case["id"],
                "title": case["title"],
                "difficulty": case.get("difficulty", "unspecified"),
                "expected": case["expected_relevant"],
                "predicted": predicted,
                "correct": predicted == case["expected_relevant"],
                "expected_score": case.get("expected_score"),
                "score": judgment["relevance_score"],
                "reasoning": judgment["reasoning"],
                "error": bool(judgment.get("error")),
            }

        results = await asyncio.gather(*(run(case) for case in cases))
        for result in results:
            mark = "✅" if result["correct"] else "❌"
            logger.info("   %s [%2d] %s", mark, result["test_case_id"], result["title"][:60])

        return {
            "model": self.agent.model,
            "threshold": self.agent.relevance_threshold,
            "dataset": str(self.golden_dataset_path),
            "dataset_version": dataset.get("version"),
            "evaluated_at": datetime.now().isoformat(timespec="seconds"),
            "results": results,
            "metrics": self.calculate_metrics(results),
            "usage": self.agent.usage.as_dict(),
        }

    @staticmethod
    def calculate_metrics(results: list[dict[str, Any]]) -> dict[str, Any]:
        matrix = ConfusionMatrix.from_pairs((r["expected"], r["predicted"]) for r in results)
        by_difficulty: dict[str, list] = defaultdict(list)
        for r in results:
            by_difficulty[r["difficulty"]].append(r)
        scored = [
            (r["expected_score"], r["score"])
            for r in results
            if r["expected_score"] is not None and not r["error"]
        ]
        return {
            **matrix.as_dict(),
            "correct": matrix.tp + matrix.tn,
            "errors": sum(r["error"] for r in results),
            "score_mae": mean_absolute_error(scored),
            "accuracy_by_difficulty": {
                level: sum(r["correct"] for r in items) / len(items)
                for level, items in sorted(by_difficulty.items())
            },
        }

    async def save_report(self, evaluation: dict[str, Any], output_path: str | Path) -> Path:
        """Write the markdown report and a JSON file with all results next to it."""
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(render_report(evaluation), encoding="utf-8")
        path.with_suffix(".json").write_text(
            json.dumps(evaluation, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        logger.info("💾 Evaluation report saved to %s", path)
        return path


def render_report(evaluation: dict[str, Any]) -> str:
    m = evaluation["metrics"]
    mae = "n/a" if m["score_mae"] is None else f"{m['score_mae']:.2f}"
    lines = [
        "# News Filter Agent - Evaluation Report\n",
        f"- **Model:** `{evaluation['model']}`",
        f"- **Relevance threshold:** {evaluation['threshold']}",
        f"- **Dataset:** `{evaluation['dataset']}` (v{evaluation['dataset_version']})",
        f"- **Evaluated at:** {evaluation['evaluated_at']}\n",
        "## Overall Metrics\n",
        "| Metric | Value |",
        "|--------|-------|",
        f"| Accuracy | {m['accuracy']:.1%} ({m['correct']}/{m['total']}) |",
        f"| Precision | {m['precision']:.1%} |",
        f"| Recall | {m['recall']:.1%} |",
        f"| F1 score | {m['f1_score']:.3f} |",
        f"| Score MAE (0-10) | {mae} |",
        f"| LLM errors | {m['errors']} |\n",
        "### Confusion matrix\n",
        "| | Predicted relevant | Predicted not relevant |",
        "|-|-|-|",
        f"| **Actually relevant** | {m['tp']} (TP) | {m['fn']} (FN) |",
        f"| **Actually not relevant** | {m['fp']} (FP) | {m['tn']} (TN) |\n",
        "### Accuracy by difficulty\n",
        *[f"- **{level}:** {acc:.1%}" for level, acc in m["accuracy_by_difficulty"].items()],
        "",
    ]
    failures = [r for r in evaluation["results"] if not r["correct"]]
    lines.append(f"## Misclassified ({len(failures)})\n")
    if not failures:
        lines.append("None 🎉\n")
    for r in failures:
        kind = "False negative" if r["expected"] else "False positive"
        lines += [
            f"### [{r['test_case_id']}] {r['title']}\n",
            f"- {kind} — expected score {r['expected_score']}, got {r['score']}"
            + (" (LLM error)" if r["error"] else ""),
            f"- Reasoning: {r['reasoning']}\n",
        ]
    lines += ["## All Results\n", "| # | Title | Expected | Predicted | Score | |", "|-|-|-|-|-|-|"]
    for r in evaluation["results"]:
        lines.append(
            f"| {r['test_case_id']} | {r['title'].replace('|', '/')} | "
            f"{'relevant' if r['expected'] else '—'} | {'relevant' if r['predicted'] else '—'} | "
            f"{r['score']} | {'✅' if r['correct'] else '❌'} |"
        )
    usage = evaluation["usage"]
    lines.append(
        f"\n_LLM calls: {usage['llm_calls']} · tokens: {usage['prompt_tokens']} in / "
        f"{usage['completion_tokens']} out_\n"
    )
    return "\n".join(lines)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate the news filter agent.")
    parser.add_argument("--dataset", type=Path, default=DATASET_PATH)
    parser.add_argument("--output", type=Path, default=REPORT_PATH)
    parser.add_argument("--model", default=None, help="override LITELLM_MODEL")
    parser.add_argument("--threshold", type=int, default=6)
    return parser.parse_args(argv)


async def run_evaluation(argv: list[str] | None = None) -> dict[str, Any]:
    args = parse_args(argv)
    agent = NewsFilterAgent(model=args.model, relevance_threshold=args.threshold)
    evaluator = FilterEvaluator(args.dataset, agent)
    evaluation = await evaluator.evaluate()
    await evaluator.save_report(evaluation, args.output)
    return evaluation


def main(argv: list[str] | None = None) -> int:
    try:
        evaluation = asyncio.run(run_evaluation(argv))
    except (FileNotFoundError, ValueError) as exc:
        print(f"❌ {exc}")
        return 1
    m = evaluation["metrics"]
    print("\n" + "=" * 60)
    print(f"  Evaluation of {evaluation['model']} ({m['total']} cases)")
    print("=" * 60)
    print(f"   Accuracy:  {m['accuracy']:.1%}")
    print(f"   Precision: {m['precision']:.1%}")
    print(f"   Recall:    {m['recall']:.1%}")
    print(f"   F1 Score:  {m['f1_score']:.3f}")
    if m["errors"]:
        print(f"   ⚠️  {m['errors']} LLM errors (counted as 'not relevant')")
    print(f"\n   Report: {parse_args(argv).output}")
    return 0 if m["errors"] < m["total"] else 1


if __name__ == "__main__":
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8")
    from src.main import configure_logging

    configure_logging()
    sys.exit(main())
