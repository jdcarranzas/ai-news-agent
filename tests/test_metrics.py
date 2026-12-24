"""Tests for the evaluation metrics (values checked by hand)."""

import pytest

from src.evaluation.metrics import ConfusionMatrix, mean_absolute_error


def test_confusion_matrix_from_pairs():
    pairs = [(True, True)] * 6 + [(True, False)] * 2 + [(False, True)] * 1 + [(False, False)] * 11
    m = ConfusionMatrix.from_pairs(pairs)
    assert (m.tp, m.fn, m.fp, m.tn, m.total) == (6, 2, 1, 11, 20)
    assert m.accuracy == pytest.approx(17 / 20)
    assert m.precision == pytest.approx(6 / 7)
    assert m.recall == pytest.approx(6 / 8)
    assert m.f1 == pytest.approx(2 * (6 / 7) * (6 / 8) / ((6 / 7) + (6 / 8)))


def test_perfect_and_degenerate_cases():
    perfect = ConfusionMatrix(tp=3, tn=2)
    assert perfect.as_dict()["f1_score"] == 1.0 and perfect.accuracy == 1.0

    never_positive = ConfusionMatrix(fn=4, tn=6)  # no predictions -> precision undefined
    assert never_positive.precision == 0.0 and never_positive.recall == 0.0
    assert never_positive.f1 == 0.0

    assert ConfusionMatrix().accuracy == 0.0  # empty


def test_as_dict_keys():
    assert set(ConfusionMatrix(1, 1, 1, 1).as_dict()) == {
        "tp",
        "fp",
        "tn",
        "fn",
        "total",
        "accuracy",
        "precision",
        "recall",
        "f1_score",
    }


def test_mean_absolute_error():
    assert mean_absolute_error([(10, 8), (1, 1), (6, 9)]) == pytest.approx(5 / 3)
    assert mean_absolute_error([]) is None
