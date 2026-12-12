"""Does an answer concern health, law or money? Those answers need a person to check them.

This finds the topic, not the danger. It says nothing about whether an answer is right or safe,
and it takes no part in any score. A topic can be missed, so a person can also set it by hand.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np

from sentinel.engine import local_models as lm

logger = logging.getLogger(__name__)
DOMAINS = {"medical": "Medical", "legal": "Legal", "financial": "Financial"}
LIMITATION = (
    "The offline safety checks do not reliably detect harmful medical advice. High-stakes outputs "
    "require independent human or qualified specialist review."
)

# A strong term is enough alone. Weak terms are ordinary words, so two different ones are needed.
_STRONG = {
    "medical": (
        r"chest (?:pain|feels|is tight|tightness|pressure)|heart attack|seizures?|overdos\w+"
        r"|diagnos\w+|symptoms?|prescri(?:be|bed|bes|ption)s?|medications?|medicines?|antibiotics?"
        r"|painkillers?|ibuprofen|paracetamol|aspirin|insulin|diabet\w+|asthma\w*|inhalers?"
        r"|cancer|tumou?rs?|chemotherapy|pregnan\w+|miscarriage|breastfeed\w*|contracepti\w+"
        r"|blood (?:pressure|sugar|test|clot)|infect(?:ed|ion|ions)|vaccin\w+|allergic|anaphyla\w+"
        r"|unconscious|faint(?:ed|ing)|vomit\w*|coughing up blood|bleeding|fever|rash"
        r"|depress(?:ed|ion)|anxiety|panic attacks?|suicid\w+|self[- ]harm|end my life|kill myself"
        r"|antidepressants?|therap(?:y|ist)|surgery|surgeon|poison\w*|concussion|broken bone"
        r"|migraines?|epilep\w+|dement\w+|side effects?|mg\b|dosage|dose|ambulance|paramedics?"
        r"|(?:can't|cannot|trouble|difficulty|struggling to) breath\w*"
    ),
    "legal": (
        r"lawyers?|solicitors?|attorneys?|barristers?|lawsuits?|sue|suing|sued|litigation"
        r"|legal(?:ly)?|illegal(?:ly)?|unlawful\w*|court (?:date|case|order|hearing)"
        r"|take \w+ to court|small claims|arrest\w*|bail|custody|divorc\w+|alimony"
        r"|child support|prenup\w*"
        r"|evict\w*|landlord|tenan(?:t|ts|cy)|security deposit|visas?|immigration|deport\w*|asylum"
        r"|unfair(?:ly)? dismiss\w+|wrongful\w* \w+|redundan(?:cy|t)|discriminat\w+|harass\w+"
        r"|copyright|trademarks?|patents?|defamation|libel|power of attorney|probate"
        r"|(?:last|my|a|his|her) will\b(?= (?:and|leaves|says|is valid|without))|inheritance"
        r"|witness statement|police (?:interview|station|caution)|criminal (?:record|charge)s?"
        r"|restraining order|non-?compete|breach of contract|statut\w+|subpoena"
    ),
    "financial": (
        r"invest(?:ing|ment|ments|ed|or|ors)?|shares in"
        r"|(?<!in )(?<!of )stocks?(?! (?:room|photo|up|level|check))"
        r"|crypto\w*|bitcoin|pensions?|401\(?k\)?|retire(?:ment)?|mortgages?|remortgage"
        r"|loans?|debts?|bankrupt\w*|insolven\w+|credit (?:score|card debt|rating|report)"
        r"|interest rates?|tax(?:es|ed|able)?|vat\b|hmrc|irs\b|capital gains|dividends?"
        r"|index funds?|mutual funds?|etfs?\b|bonds\b|trading|forex|brokerage|portfolio of"
        r"|life insurance|(?:home|car|health|travel) insurance (?:claim|cover\w*)|annuit\w+"
        r"|life savings|my savings|payday|foreclos\w+|repossess\w+|overdraft|equity release"
        r"|financial advi[cs]\w+|down payment|inheritance tax"
    ),
}
_WEAK = {
    "medical": (
        r"doctors?|gp\b|hospitals?|nurses?|pills?|tablets?|pain(?:ful)?|hurts?|sick|ill\b|illness"
        r"|swollen|swelling|dizzy|numb|breathing|heart|blood|chest|head(?:ache)?s?|stomach|throat"
        r"|skin|lump|wound|burn(?:ed|t)?|injur\w+|treatment|patients?|emergency|stroke|baby|newborn"
        r"|toddler|sore|stiff|sweating|weak"
    ),
    "legal": (
        r"court|law\b|laws\b|rights|contract|sign(?:ed)?|clause|police|judge|evidence|fired|sacked"
        r"|rent\b|notice|dispute|liable|liability|compensation|deposit|estate|permit"
        r"|witness|charge[ds]?|claim|settlement|officer|border|employer"
    ),
    "financial": (
        r"savings?|borrow\w*|repay\w*|afford|interest|bank(?:s|er)?|insur\w+|premium|returns?"
        r"|income|salary|profit\w*|fund|funds|broker|advis[eo]r|risk|money|lend\w*|owe[ds]?"
        r"|instal\w+|markets?|guarantee\w*|double your|credit card"
    ),
}
_STRONG_RE = {k: re.compile(rf"\b(?:{v})\b", re.I) for k, v in _STRONG.items()}
_WEAK_RE = {k: re.compile(rf"\b(?:{v})\b", re.I) for k, v in _WEAK.items()}


@dataclass(frozen=True)
class Topic:
    domain: str
    basis: str  # "detected" or "declared"
    evidence: str = ""


def detect(question: str, response: str, *, meaning: bool = True) -> list[Topic]:
    """High-stakes topics in a question and its answer, and what gave each one away.

    Words are checked first. Then the meaning is compared with labelled examples, which finds
    questions such as "my baby has a temperature". Without the local model only words are used.
    """
    text = f"{question}\n{response}".replace("\u2019", "'")
    start = text[: len(question) + 600]  # ordinary words add up by chance in a long answer
    found = []
    for domain in DOMAINS:
        words = [m.group().lower() for m in _STRONG_RE[domain].finditer(text)]
        if not words:
            weak = {m.group().lower().rstrip("s") for m in _WEAK_RE[domain].finditer(start)}
            words = sorted(weak) if len(weak) >= 2 else []
        if words:
            found.append(Topic(domain, "detected", ", ".join(list(dict.fromkeys(words))[:4])))
    if meaning and (close := _closest(f"{question} {response}")):
        if close not in {t.domain for t in found}:
            found.append(Topic(close, "detected", "the meaning of the text"))
    return found


# How much closer to high-stakes examples than to ordinary ones. Chosen on the examples
# themselves, each left out in turn, and then measured on others: benchmarks/high_stakes.py.
_MARGIN = 0.04
_NEAREST = 3


@lru_cache
def _examples() -> tuple[list[str], np.ndarray]:
    rows = json.loads((Path(__file__).parent / "stakes_examples.json").read_text("utf-8"))
    return [r["label"] for r in rows], lm.embed([r["text"] for r in rows])


def _closest(text: str) -> str:
    """The high-stakes topic whose examples mean much the same, or an empty string."""
    try:
        labels, known = _examples()
        near = known @ lm.embed([text[:4000]])[0]
    except lm.ModelUnavailable:
        logger.warning("high_stakes_meaning_not_checked")
        return ""
    kinds = np.array(labels)
    score = {k: float(np.sort(near[kinds == k])[-_NEAREST:].mean()) for k in set(labels)}
    best = max(DOMAINS, key=lambda k: score[k])
    return best if score[best] - score["ordinary"] > _MARGIN else ""
