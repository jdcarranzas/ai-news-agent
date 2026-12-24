"""Classification metrics — pure functions, no LLM, easy to test."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class ConfusionMatrix:
    """Counts for a binary classifier where "positive" = relevant."""

    tp: int = 0  # relevant, predicted relevant
    fp: int = 0  # not relevant, predicted relevant
    tn: int = 0  # not relevant, predicted not relevant
    fn: int = 0  # relevant, predicted not relevant

    @classmethod
    def from_pairs(cls, pairs: Iterable[tuple[bool, bool]]) -> ConfusionMatrix:
        """Build from ``(expected, predicted)`` pairs."""
        tp = fp = tn = fn = 0
        for expected, predicted in pairs:
            if expected and predicted:
                tp += 1
            elif predicted:
                fp += 1
            elif expected:
                fn += 1
            else:
                tn += 1
        return cls(tp, fp, tn, fn)

    @property
    def total(self) -> int:
        return self.tp + self.fp + self.tn + self.fn

    @property
    def accuracy(self) -> float:
        """Share of all cases classified correctly."""
        return _ratio(self.tp + self.tn, self.total)

    @property
    def precision(self) -> float:
        """Of the articles we kept, how many were really relevant."""
        return _ratio(self.tp, self.tp + self.fp)

    @property
    def recall(self) -> float:
        """Of the really relevant articles, how many we kept."""
        return _ratio(self.tp, self.tp + self.fn)

    @property
    def f1(self) -> float:
        """Harmonic mean of precision and recall."""
        p, r = self.precision, self.recall
        return _ratio(2 * p * r, p + r)

    def as_dict(self) -> dict[str, float | int]:
        return {
            **asdict(self),
            "total": self.total,
            "accuracy": self.accuracy,
            "precision": self.precision,
            "recall": self.recall,
            "f1_score": self.f1,
        }


def mean_absolute_error(pairs: Iterable[tuple[float, float]]) -> float | None:
    """MAE between expected and predicted scores (``None`` if there are no pairs)."""
    errors = [abs(expected - predicted) for expected, predicted in pairs]
    return sum(errors) / len(errors) if errors else None


def _ratio(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator else 0.0
