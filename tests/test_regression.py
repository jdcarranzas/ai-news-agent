"""Tests for the deterministic evaluation regression (no LLM)."""

import json
from pathlib import Path

import pytest

from src.evaluation import regression
from src.evaluation.evaluator import DATASET_PATH

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / regression.JUDGMENTS_PATH


def test_recorded_run_matches_and_writes_extra(tmp_path):
    out = tmp_path / "metrics.extra.json"
    assert regression.main(REPORT, ROOT / DATASET_PATH, out) == 0

    extra = json.loads(out.read_text(encoding="utf-8"))
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    evals = {e["name"]: e for e in extra["evals"]}
    assert evals["filter_f1"]["value"] == round(report["metrics"]["f1_score"], 4)
    assert evals["filter_score_mae"]["higher_is_better"] is False
    assert extra["extra"]["recorded_eval"]["cases"] == len(report["results"])


def _flip_label(report):
    report["results"][0]["expected"] = not report["results"][0]["expected"]


def _drop_case(report):
    report["results"].pop()


def _change_metric(report):
    report["metrics"]["f1_score"] = 0.99


@pytest.mark.parametrize(
    "alter, message",
    [(_flip_label, "case 1:"), (_drop_case, "case 30:"), (_change_metric, "metric f1_score:")],
)
def test_altered_report_fails(tmp_path, capsys, alter, message):
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    alter(report)
    altered = tmp_path / "report.json"
    altered.write_text(json.dumps(report), encoding="utf-8")
    out = tmp_path / "metrics.extra.json"

    assert regression.main(altered, ROOT / DATASET_PATH, out) == 1
    assert message in capsys.readouterr().out
    assert not out.exists()
