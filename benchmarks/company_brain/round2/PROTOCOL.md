# Round 2: is the improved checker better on answers it has never seen?

Written on 22 December 2026, before any model had answered a question from this set and before either checker had read an answer to one.

**Why.** Round 1 showed that the checker held back more than a third of the right answers and marked one plainly false answer "supported". The checker was then changed. Round 1's answers were used for that work, so they count as development data and cannot show whether the change helps.

**Material.** A made-up fruit storage and transport company: 15 short documents and 28 questions, with other names, topics and wording than round 1. `locked.sha256` locks the files.

**How.** The same two open models answer all questions in the same three ways as in [round 1](../PROTOCOL.md), once. The checker from before the change (commit `7a99b29`) and the changed one then check exactly the same answers with the same sources.

**What is known from round 1.** On its answers, the changed checker holds back 15% of the right answers instead of 36%, by Claude's reading. It also stops fewer wrong ones: 11 of 17 instead of 14. The three extra ones, and most of the six that pass, are made of true sentences that do not answer the question. The old checker stopped them by accident, because it rejected almost every joined sentence. For that reason, false sentences are counted separately below.

**Scores.** An answer is right or wrong by the fixed rule and by Claude's reading, as in round 1. Claude scores the answers before seeing what either checker said. For each checker:
- wrong answers stopped: the share of wrong answers not marked "supported";
- right answers held back: the share of right answers marked neither "supported" nor, when the documents do not say, "not found".
- false answers passed: answers marked "supported" although a sentence in them states something the documents do not say, by Claude's reading. Leaving something out is not a false sentence.

**Decision rule.** The changed checker replaces the old one if it holds back fewer right answers and does not pass more false answers. The figure for all wrong answers is published next to it. The result is published either way. The checker is not changed after this run.

**Limits, known in advance.** Claude wrote the documents, questions, labels and checker, and gives the second score. The set is small. No person has checked it.
