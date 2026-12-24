"""Tests for the golden dataset and FilterEvaluator (LLM mocked)."""

import json
from pathlib import Path

import pytest

from src.agents.news_filter_agent import NewsFilterAgent
from src.evaluation import evaluator as evaluator_module
from src.evaluation.evaluator import DATASET_PATH, FilterEvaluator, load_dataset

REPO_DATASET = Path(__file__).resolve().parents[1] / DATASET_PATH


# ------------------------------------------------------------------ the real dataset
def test_golden_dataset_is_valid_and_consistent():
    data = load_dataset(REPO_DATASET)
    cases = data["test_cases"]
    assert len(cases) >= 20
    relevant = sum(c["expected_relevant"] for c in cases)
    assert 0.4 <= relevant / len(cases) <= 0.6  # roughly balanced
    for case in cases:
        # labels follow the agent's own rule: relevant <=> score >= 6
        assert (case["expected_score"] >= 6) == case["expected_relevant"], case["id"]
        assert case["difficulty"] in {"easy", "medium", "hard"}
    assert {c["difficulty"] for c in cases} == {"easy", "medium", "hard"}


@pytest.mark.parametrize(
    "content, message",
    [
        ({"test_cases": []}, "no test_cases"),
        (
            {"test_cases": [{"id": 1, "title": "a", "summary": "", "expected_relevant": True}] * 2},
            "duplicate",
        ),
        ({"test_cases": [{"id": 1, "title": "a"}]}, "missing"),
    ],
)
def test_load_dataset_rejects_bad_files(tmp_path, content, message):
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(content), encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        load_dataset(path)


# ------------------------------------------------------------------ evaluator
DATASET = {
    "version": "test",
    "test_cases": [
        {
            "id": 1,
            "title": "GPT news",
            "summary": "",
            "expected_relevant": True,
            "expected_score": 9,
            "difficulty": "easy",
        },
        {
            "id": 2,
            "title": "Pizza",
            "summary": "",
            "expected_relevant": False,
            "expected_score": 1,
            "difficulty": "easy",
        },
        {
            "id": 3,
            "title": "Subtle AI story",
            "summary": "",
            "expected_relevant": True,
            "expected_score": 6,
            "difficulty": "hard",
        },
        {
            "id": 4,
            "title": "Buzzword startup",
            "summary": "",
            "expected_relevant": False,
            "expected_score": 4,
            "difficulty": "hard",
        },
        {
            "id": 5,
            "title": "Crash",
            "summary": "",
            "expected_relevant": False,
            "difficulty": "hard",
        },
    ],
}

REPLIES = {
    "GPT news": (True, 9),  # TP
    "Pizza": (False, 1),  # TN
    "Subtle AI story": (False, 3),  # FN
    "Buzzword startup": (True, 7),  # FP
}


def _fake_reply(kwargs):
    prompt = kwargs["messages"][-1]["content"]
    for title, (relevant, score) in REPLIES.items():
        if f"Title: {title}" in prompt:
            return json.dumps(
                {
                    "relevant": relevant,
                    "relevance_score": score,
                    "reasoning": f"because {title}",
                    "key_topics": [],
                }
            )
    return RuntimeError("provider down")  # "Crash"


@pytest.fixture
def dataset_path(tmp_path):
    path = tmp_path / "golden.json"
    path.write_text(json.dumps(DATASET), encoding="utf-8")
    return path


async def test_evaluate_computes_metrics(fake_llm, dataset_path):
    fake_llm(_fake_reply)
    evaluation = await FilterEvaluator(dataset_path, NewsFilterAgent()).evaluate()

    m = evaluation["metrics"]
    assert (m["tp"], m["tn"], m["fn"], m["fp"]) == (1, 2, 1, 1)  # error counts as TN here
    assert m["accuracy"] == pytest.approx(3 / 5)
    assert m["precision"] == pytest.approx(0.5) and m["recall"] == pytest.approx(0.5)
    assert m["errors"] == 1
    assert m["score_mae"] == pytest.approx((0 + 0 + 3 + 3) / 4)  # error case excluded
    assert m["accuracy_by_difficulty"] == {"easy": 1.0, "hard": pytest.approx(1 / 3)}
    assert evaluation["model"] == "fake/test-model" and evaluation["threshold"] == 6
    assert evaluation["usage"]["llm_calls"] == 4


async def test_threshold_changes_predictions(fake_llm, dataset_path):
    fake_llm(_fake_reply)
    agent = NewsFilterAgent(relevance_threshold=8)
    evaluation = await FilterEvaluator(dataset_path, agent).evaluate()
    assert evaluation["metrics"]["fp"] == 0  # score 7 no longer passes


async def test_report_lists_failures(fake_llm, dataset_path, tmp_path):
    fake_llm(_fake_reply)
    evaluator = FilterEvaluator(dataset_path, NewsFilterAgent())
    evaluation = await evaluator.evaluate()
    path = await evaluator.save_report(evaluation, tmp_path / "out" / "report.md")

    report = path.read_text(encoding="utf-8")
    assert "| Accuracy | 60.0% (3/5) |" in report
    assert "## Misclassified (2)" in report
    assert "[3] Subtle AI story" in report and "False negative" in report
    assert "[4] Buzzword startup" in report and "False positive" in report
    assert "| **Actually relevant** | 1 (TP) | 1 (FN) |" in report
    saved = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
    assert len(saved["results"]) == 5


def test_report_when_everything_passes():
    evaluation = {
        "model": "m",
        "threshold": 6,
        "dataset": "d",
        "dataset_version": "1",
        "evaluated_at": "now",
        "usage": {"llm_calls": 1, "prompt_tokens": 1, "completion_tokens": 1},
        "results": [
            {
                "test_case_id": 1,
                "title": "a | b",
                "expected": True,
                "predicted": True,
                "correct": True,
                "score": 9,
                "expected_score": None,
                "error": False,
                "reasoning": "",
                "difficulty": "easy",
            }
        ],
    }
    evaluation["metrics"] = FilterEvaluator.calculate_metrics(evaluation["results"])
    report = evaluator_module.render_report(evaluation)
    assert "None 🎉" in report and "Score MAE (0-10) | n/a" in report
    assert "a / b" in report  # pipe escaped for the markdown table


def test_main_cli(fake_llm, dataset_path, tmp_path, capsys):
    fake_llm(_fake_reply)
    output = tmp_path / "r.md"
    code = evaluator_module.main(
        [
            "--dataset",
            str(dataset_path),
            "--output",
            str(output),
            "--model",
            "fake/other",
            "--threshold",
            "6",
        ]
    )
    assert code == 0 and output.exists()
    out = capsys.readouterr().out
    assert "Evaluation of fake/other" in out and "Accuracy:  60.0%" in out and "LLM errors" in out


def test_main_missing_dataset(tmp_path):
    assert evaluator_module.main(["--dataset", str(tmp_path / "nope.json")]) == 1


def test_main_fails_when_every_call_errors(fake_llm, dataset_path, tmp_path):
    fake_llm([RuntimeError("401")])
    assert (
        evaluator_module.main(["--dataset", str(dataset_path), "--output", str(tmp_path / "r.md")])
        == 1
    )
