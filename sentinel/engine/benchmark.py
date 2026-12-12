"""Measures the local evaluator against hand-labelled examples."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sentinel import __version__
from sentinel.config import BASE_DIR
from sentinel.db.models import utcnow
from sentinel.engine import local_models as lm
from sentinel.engine.evaluator import evaluate
from sentinel.engine.evidence import check_claims
from sentinel.engine.types import EvalInput

FOLDER = BASE_DIR / "benchmarks"
RESULTS = FOLDER / "results.json"
NAMES = {"S": "supported", "C": "contradicted", "N": "unsupported"}


def _rates(pairs: list[tuple[bool, bool]]) -> dict[str, Any]:
    """`pairs` holds (truth, prediction) for one class."""
    tp = sum(t and p for t, p in pairs)
    fp = sum(p and not t for t, p in pairs)
    fn = sum(t and not p for t, p in pairs)
    return {
        "precision": round(tp / (tp + fp), 4) if tp + fp else None,
        "recall": round(tp / (tp + fn), 4) if tp + fn else None,
        "true_positives": tp,
        "false_positives": fp,
        "false_negatives": fn,
    }


def _claims(split: str) -> dict[str, Any]:
    data = json.loads((FOLDER / "claims.json").read_text(encoding="utf-8"))
    rows: list[tuple[str, str]] = []
    mistakes = []
    for item in data["items"]:
        if item["split"] != split:
            continue
        checks = check_claims([c for c, _ in item["claims"]], [item["context"]])
        for (claim, code), check in zip(item["claims"], checks, strict=True):
            rows.append((NAMES[code], check.verdict))
            if NAMES[code] != check.verdict:
                mistakes.append({"claim": claim, "label": NAMES[code], "predicted": check.verdict})
    return {
        "total": len(rows),
        "accuracy": round(sum(t == p for t, p in rows) / len(rows), 4),
        "supported": _rates([(t == "supported", p == "supported") for t, p in rows]),
        "contradicted": _rates([(t == "contradicted", p == "contradicted") for t, p in rows]),
        "problem": _rates([(t != "supported", p != "supported") for t, p in rows]),
        "mistakes": mistakes,
    }


def _relevance(split: str) -> dict[str, Any]:
    data = json.loads((FOLDER / "relevance.json").read_text(encoding="utf-8"))
    pairs, skipped, mistakes, total = [], 0, [], 0
    for name, question, answer, label in data["items"]:
        if name != split:
            continue
        total += 1
        metric = evaluate(EvalInput(question, answer), ["answer_relevance"]).metrics[0]
        if metric.score is None:
            skipped += 1
            continue
        predicted = metric.score >= 0.5
        pairs.append((bool(label), predicted))
        if predicted != bool(label):
            mistakes.append({"question": question, "answer": answer, "score": metric.score})
    return {
        "total": total,
        "not_scored": skipped,
        "accuracy": round(sum(t == p for t, p in pairs) / len(pairs), 4),
        "relevant": _rates(pairs),
        "mistakes": mistakes,
    }


def run(path: Path = RESULTS) -> dict[str, Any]:
    results = {
        "measured_on": utcnow().date().isoformat(),
        "version": __version__,
        "models": {key: spec.label for key, spec in lm.SPECS.items()},
        "claims": {split: _claims(split) for split in ("dev", "test")},
        "relevance": {split: _relevance(split) for split in ("dev", "test")},
    }
    path.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    return results
