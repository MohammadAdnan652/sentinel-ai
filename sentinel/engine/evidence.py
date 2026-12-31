"""Claim checking: is a statement supported, contradicted or not mentioned by a source?

Thresholds were chosen on the development half of `benchmarks/claims.json`. The measured
accuracy on the held-out half is in EVALUATION_METHODOLOGY.md.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np

from sentinel.engine import local_models as lm
from sentinel.engine.numbers import mismatch
from sentinel.engine.text import sentences

SUPPORT_THRESHOLD = 0.7
CONTRADICT_THRESHOLD = 0.99
MAX_CLAIMS = 100  # about 0.2 seconds each. An answer with more waits for a person
NEAREST = 5
WITH_OPENING = True
BOTH_WAYS = True
PARAPHRASE_BACK, PARAPHRASE_FORWARD = 0.9, 0.05

Verdict = Literal["supported", "contradicted", "unsupported"]


@dataclass(frozen=True)
class ClaimCheck:
    claim: str
    verdict: Verdict
    support: float
    contradiction: float
    source: str  # the source sentence that decided the verdict
    passage: int  # index of the passage it came from
    note: str = ""  # why a rule overruled the model


def check_claims(claims: list[str], passages: list[str]) -> list[ClaimCheck]:
    """Check each claim against the passages with the NLI model.

    Support may come from any nearby sentence, pair of neighbouring sentences, or whole
    passage. A contradiction counts only against the single most similar sentence: NLI models
    label unrelated text as contradictory too often for a wider search to be trustworthy.

    That sentence also has a veto: support from elsewhere does not count when it denies the claim.
    The model now and then finds support in unrelated text, so "The clinic treats children under
    two" was once accepted from a line about prescriptions, beside a source that said it does not.

    The model can overlook a changed number, so text that gives a different number is not
    accepted as support.
    """
    units = [(i, s) for i, passage in enumerate(passages) for s in sentences(passage)]
    if not claims or not units:
        return []
    openings: dict[int, str] = {}
    for index, sentence in units:
        openings.setdefault(index, sentence)
    similarity = lm.embed(claims) @ lm.embed([s for _, s in units]).T
    checks: list[ClaimCheck] = []
    for row, claim in zip(similarity, claims, strict=True):
        order = np.argsort(-row)[:NEAREST]
        candidates: list[tuple[int, str]] = []
        for j in order:
            index, sentence = units[j]
            candidates.append((index, sentence))
            # A sentence often needs its document's subject: "The compressors come from
            # Nordhaven Cooling" in a document that opens "Frostline project plan".
            lead = openings.get(index)
            if WITH_OPENING and lead and lead != sentence:
                candidates.append((index, f"{lead} {sentence}"))
            for a, b in ((j - 1, j), (j, j + 1)):
                if 0 <= a and b < len(units) and units[a][0] == units[b][0]:
                    candidates.append((index, f"{units[a][1]} {units[b][1]}"))
        best_passage = units[order[0]][0]
        candidates.append((best_passage, passages[best_passage]))
        candidates = list(dict.fromkeys(candidates))
        probs = lm.nli([(premise, claim) for _, premise in candidates])
        ranked = [int(i) for i in np.argsort(-probs[:, lm.NLI_ENTAILMENT], kind="stable")]
        top, note = ranked[0], ""
        agreeing = [
            i
            for i in ranked
            if probs[i, lm.NLI_ENTAILMENT] >= SUPPORT_THRESHOLD
            and not mismatch(claim, candidates[i][1])
        ]
        support = float(probs[agreeing[0] if agreeing else top, lm.NLI_ENTAILMENT])
        contradiction = float(probs[0, lm.NLI_CONTRADICTION])
        denied = contradiction >= CONTRADICT_THRESHOLD
        if not agreeing and not denied and BOTH_WAYS:
            # A paraphrase that the model accepts only one way round, such as "You can check in
            # online until two hours before the flight" and "Online check-in closes two hours
            # before departure". Only the closest sentence, and only when it also leans towards
            # the claim, so that a claim that adds a new fact does not pass.
            nearest = units[order[0]][1]
            back = lm.nli([(claim, nearest)])[0]
            forward = float(probs[0, lm.NLI_ENTAILMENT])
            if (
                back[lm.NLI_ENTAILMENT] >= PARAPHRASE_BACK
                and forward >= PARAPHRASE_FORWARD
                and not mismatch(claim, nearest)
            ):
                agreeing = [0]  # no note: a note means that a number differs
        if agreeing and not denied:
            verdict: Verdict = "supported"
            passage, source = candidates[agreeing[0]]
        elif support >= SUPPORT_THRESHOLD and not agreeing:
            verdict = "unsupported"
            passage, source = candidates[top]
            note = f"The source gives a different number than “{mismatch(claim, source)}”."
        else:
            verdict = "contradicted" if denied else "unsupported"
            passage, source = candidates[0]
        checks.append(
            ClaimCheck(
                claim, verdict, round(support, 4), round(contradiction, 4), source, passage, note
            )
        )
    return checks


# Logistic rescaling of the raw ranking logit, fitted by eye on the development half of
# `benchmarks/relevance.json`. The raw sigmoid is far too strict for conversational answers.
_CENTRE, _SCALE = -5.8, 1.5


def relevance_scores(pairs: list[tuple[str, str]]) -> list[float]:
    raw = np.clip(np.array(lm.relevance(pairs), dtype=float), 1e-9, 1 - 1e-9)
    logits = np.log(raw / (1 - raw))
    return [round(float(v), 4) for v in 1 / (1 + np.exp(-(logits - _CENTRE) / _SCALE))]
