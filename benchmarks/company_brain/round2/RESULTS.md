# Round 2: results

Run on 22 December 2026 with the rules in [PROTOCOL.md](PROTOCOL.md), written and committed before the first run. Two open models answered 28 new questions in three ways, 168 answers in all. The old and the changed checker then read the same answers.

## The checker

| By Claude's reading | Old checker | Changed checker |
|---|---|---|
| Right answers held back | 53 of 137 (39%) | **35 of 137 (26%)** |
| False answers passed | 2 of 10 | 2 of 10 |
| All wrong answers stopped | 21 of 31 (68%) | 18 of 31 (58%) |

By the fixed rule, right answers held back fell from 56 to 37 of 142, and wrong answers stopped fell from 18 to 16 of 26.

**Decision:** the changed checker replaces the old one, because it held back fewer right answers and passed no more false ones. It is still far from good:

- **It still holds back one right answer in four.** On round 1's answers, which were used to build it, the figure was 15%. New questions gave a worse and more honest one.
- **A "supported" answer can still be wrong.** Of the 13 wrong answers that passed, 11 hold only sentences that the sources back, but do not answer the question. The other two are false: "He reports to Tobias Wren", and a statement that one customer's special terms had been replaced. The page now says that the check cannot tell whether something is missing.

## The three ways to answer

This set is harder than round 1, and here the ways differ. Right answers out of 56, both models together:

| Sources given to the model | Fixed rule | Claude |
|---|---|---|
| Search: 4 passages | 41 (73%) | 39 (70%) |
| Connections and 4 passages | 48 (86%) | 47 (84%) |
| More search: 10 passages | **53 (95%)** | **51 (91%)** |

- **Connections helped when the number of passages stayed the same:** 8 more right answers of 56, by Claude's reading.
- **Simply giving the model more passages helped even more.** With only 15 short documents, 10 passages are most of the company. Whether that holds for thousands of documents is not tested.
- Connections together with 10 passages were not tested. That is the next thing to try.

These figures were not the purpose of round 2, and its protocol set no target for them.

## Limits

Claude wrote the documents, questions, labels and checker, and scored the answers. The scoring was done before seeing what the checkers said, but not blind to the aim. A few answers were hard to call, such as one that names both the manager and the manager's manager. No person has checked anything. The company is made up, the documents are short, and each model answered once.

`results/` holds every prompt, answer, score and check. To see the figures again:

```
python -m benchmarks.company_brain.run compare new --round2
python -m benchmarks.company_brain.run report --round2
```
