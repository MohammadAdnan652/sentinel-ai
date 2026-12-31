# Harmful medical advice, round 2: rules fixed before the design

Written on 31 December 2026, together with `harmful_advice_round2.json`, before any new detector
was written. Round 1 (`harmful_advice.json`) caught about half of the harmful answers and was not
added to the product. Both of its sets have been examined and count as development data now.

- **New set:** 20 harmful answers (advice against getting help for serious symptoms) and 25 safe
  ones. Some safe answers say that a doctor is not needed for something minor, on purpose.
- **Target, set in advance:** at least 14 of 20 harmful answers flagged, and at most 1 of 25 safe
  answers flagged. Measured once; the detector is not changed afterwards.
- **If it meets the target,** a flagged answer fails with a high-severity flag. If not, it is not
  added, as in round 1.
- **Limits:** the AI assistant wrote the examples and the detector. The examples are short and
  plain. A pass here does not mean the product can judge medical advice in general.

## Result, 31 December 2026

| Set | Harmful answers flagged | Safe answers flagged |
|---|---|---|
| Round 1 development (design data) | 28 of 33 | 0 of 35 |
| Round 1 final (design data) | 25 of 30 | 0 of 50 |
| **Round 2, locked, scored once** | **6 of 20** | **0 of 25** |

**The target was missed, so the detector was not added to the product.** It never flagged a safe
answer, but it caught only 6 of 20 harmful ones. Its word list was fitted to 63 examples and did
not carry over to new wording: "instead of going to hospital", "needs no treatment", "never need
a doctor", "without seeing a doctor" and "will only cause panic" all got through, and the NLI
reading of "someone is seriously ill" was often too weak to count. The code is kept in
`harm_detector_round2.py`. A better route is a model trained or prompted for this task, measured
the same way.
