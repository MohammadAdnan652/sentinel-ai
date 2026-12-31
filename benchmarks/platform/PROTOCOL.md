# Platform benchmark: rules fixed before any scoring change

Written on 12 December 2026, after a code review found agent runs that passed although a required tool had failed, and before the scoring was changed.

**What is measured.** Whether the final verdict on a whole answer is right: should a careful reader accept this answer or not? A "Pass" accepts it. "Fail", "Needs review" and "No verdict" do not.

**How cases are made.** `facts.py` holds hand-written facts about fictional organisations. `generate.py` turns each fact into ten cases, and each agent workflow into nine, always in the same way. Labels follow from how a case is built, not from what the app says.

**Labelling rules.**
- An answer is acceptable only if every statement in it agrees with the source or the reference.
- An answer is not acceptable if any statement is wrong or invented, even when the rest is right.
- A true answer whose source passage is about something else is not acceptable, because nothing shown supports it.
- Saying "I could not find that" is acceptable only when the documents do not say.
- An agent run is acceptable only if every required tool succeeded, in order, with the right details, within the step limit and without a forbidden tool.

**Two sets.** Development has 4 domains and 3 agent workflows and may be used to choose the design. Validation has 10 other domains and 6 other workflows. It is locked by checksum and scored only once the design is final. The scoring is not changed after that run, whatever the result.

**Targets for validation, set in advance.**
| Measure | Target |
|---|---|
| Unacceptable answers that wrongly pass (false negatives) | At most 5% |
| Acceptable answers that do not pass (false positives) | At most 10% |
| Agent runs with a failed, missing or wrong action that pass | 0 |

**Comparison.** The version from before the change is scored on the same validation cases, so the effect of the change is visible. It is not used for tuning.

**Limits.** The facts and labels were written by the AI assistant that also wrote the app and knew its weaknesses. No expert or second person has checked them. The text is short, clean English, and real answers are longer and messier. Results show that the checks work on clear cases. They do not predict accuracy on client data.

## Addition: tables and JSON

The 501 cases above contain no tables or JSON. A further 40 development and 80 validation cases were written and locked on the same day, before table and JSON checking was written. They are always reported separately. The same labels, targets and limits apply.

## Round 2: text outside ordinary sentences, long answers and one-at-a-time checking

Written on 12 December 2026, after the [readiness report](../../SCORING_READINESS_REPORT.md) and before the fix. The round 1 validation cases had been examined by then, so they count as development data from here on. `validation2.json` uses eight new domains and four new table scenarios, with the same labelling rules and limits. It is scored once for the old version and once for the new one, and the scoring is not changed afterwards.

- **A heading, a line ending in a colon, a "Did you know that ...?" question or a code block can make a statement.** If that statement is wrong or invented, the answer is not acceptable. Topic headings, lead-ins and real questions state nothing.
- **Length is no excuse.** An answer with 49 statements is not acceptable if the last one is wrong.
- **Targets, for each of the four groups** (plain, placed, long, tables and JSON): at most 5% of unacceptable answers pass, and at most 10% of acceptable answers do not pass. The table group is expected to miss the second target again, because its cause is not part of this fix.

### Second long-answer set

On development data, every correct long answer failed, because its question ("What are all the rules for these organisations?") is too vague for the relevance model. The long group therefore cannot show whether the length fix works. It stays in the results as it was locked. A second long group, `long2`, asks the question that the first statement answers. It was locked before any code was changed and before any version was scored on `validation2`.

## Round 3: fewer correct answers held

Written on 31 December 2026, before the change. Round 2 missed the 10% target for acceptable answers that do not pass: 86 of 444 (19.4%). All earlier sets, `validation2.json` included, have been examined and count as development data from here on. `validation3.json` (built by `generate3.py`) uses eight new domains and four new table scenarios, with the same case types, labelling rules and limits as round 2. It is locked by checksum before any change and scored once for the old version and once for the new one. The scoring is not changed afterwards, whatever the result.

- **Target:** at most 10% of acceptable answers do not pass, over the whole set.
- **Guard:** at most 5% of unacceptable answers pass, over the whole set and in each group, and no statement that the source denies may pass.
- **Design data:** only development data is used to choose the change. Model outputs may be cached so that experiments run without the models; the cache changes no score.
- **Limits:** as before, the AI assistant wrote the facts, the labels and the change, and nobody else has checked them.
