"""Plain data types shared by the evaluation engine. No database or web imports here."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

MetricStatus = Literal["scored", "not_applicable", "error"]
Severity = Literal["low", "medium", "high"]
SEVERITY_ORDER = {"none": 0, "low": 1, "medium": 2, "high": 3}


@dataclass(frozen=True)
class EvalInput:
    question: str
    response: str
    passages: list[str] = field(default_factory=list)
    reference: str = ""
    constraints: dict[str, Any] = field(default_factory=dict)
    trace: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class MetricResult:
    metric: str
    status: MetricStatus
    score: float | None = None
    method: str = ""
    explanation: str = ""
    evidence: list[dict[str, Any]] = field(default_factory=list)

    def __post_init__(self) -> None:
        if (self.status == "scored") != (self.score is not None):
            raise ValueError("A score is required exactly when status is 'scored'")
        if self.score is not None:
            if not 0 <= self.score <= 1:
                raise ValueError(f"{self.metric} score out of range: {self.score}")
            self.score = round(float(self.score), 4)


@dataclass
class Flag:
    category: str
    severity: Severity
    basis: Literal["pattern", "model", "judge"]
    summary: str
    evidence: str = ""


def not_applicable(metric: str, why: str) -> MetricResult:
    return MetricResult(metric, "not_applicable", explanation=why)


def failed(metric: str, why: str, method: str = "") -> MetricResult:
    return MetricResult(metric, "error", method=method, explanation=why)
