# Platform benchmark results, round 3, 31 December 2026

Round 3 tried to hold back fewer correct answers. The rules, the target and the locked set
(`validation3.json`, eight new domains and four new table scenarios) were committed first; see
"Round 3" in [PROTOCOL.md](PROTOCOL.md). As before, the AI assistant wrote the cases, the labels
and the change, and nobody else has checked them.

## Locked validation set, scored once per version

"Blocked wrongly" is an acceptable answer that did not get Pass. "Passed wrongly" is an
unacceptable answer that got Pass.

| Group | Blocked wrongly, old to new | Passed wrongly, old to new |
|---|---|---|
| Plain answers | 19 to 11 of 72 | 2 to 2 of 168 |
| Headings, colon lines, questions, code blocks | 98 to 59 of 336 | 7 to 11 of 288 (3.8%) |
| Long answers | 8 to 8 of 8 | 0 to 0 of 16 |
| Long answers, second set | 8 to 8 of 8 | 0 to 0 of 16 |
| Tables and JSON | 0 to 0 of 20 | 0 to 0 of 20 |
| **All** | **133 to 86 of 444 (30.0% to 19.4%)** | **9 to 13 of 508 (1.8% to 2.6%)** |

- **The target was missed.** A third fewer correct answers are held back, but 19.4% is far from
  the 10% target. The new cases turned out harder than round 2's: the old version held back 30%
  of them, against 19.4% of round 2's.
- **The guard was met.** Wrong answers that passed stay under 5% in every group, and none of them
  states something the source denies. All 13 contain an invented statement, 11 of them in a
  heading or a line ending in a colon that the word rule does not read as a statement.
- **What still holds correct answers back.** Most are paraphrases that the NLI model calls a
  contradiction, such as "Returning something late costs nothing" against "The library does not
  charge late fees". Every correct long answer is still held for the same reason: one such
  sentence among 40 is enough.
- On development data the change went from 16.3% to 9.4%. The gap to 19.4% on new data shows
  how much the design fitted the cases it was built on.

The scoring was not changed after this run.

## What changed

1. **Two-way paraphrases.** When no source sentence supports a claim, the closest sentence is
   also checked the other way round. If the claim implies it (at least 0.9) and it leans towards
   the claim (at least 0.05), the claim counts as supported. "You can check in online until two
   hours before the flight leaves" now matches "Online check-in closes two hours before departure".
2. **Reference points found the other way round.** A point of the reference answer counts as
   covered when that reference sentence confirms a statement of the response, unless a heading or
   similar line in the response is not backed by the reference.
3. **Relevance.** The ranking model misjudges short correct answers, tables and long lists. Its
   floor fell from 0.5 to 0.3, the opening of an answer and its tables in plain words are scored
   too, and answers over 150 words are not called off topic by it. A new development check, 132
   true sentences that answer a different question, showed why the floor stays: without it, 63 of
   them passed; with 0.3, 3 do, as before.
4. **Headings that state nothing,** such as "Information about the coffee shop", no longer count as
   contradicting a source sentence that shares no word with them.
5. **Sentences read with their document's opening,** such as "The compressors come from Nordhaven
   Cooling" in a document that opens "Frostline project plan". This mostly matters for the
   Company Brain.

## How it was measured

The local models cannot be downloaded in the workspace where this was built, so a GitHub workflow
ran them over every case and saved their outputs (`benchmarks/cached.py`). Replaying the cache
reproduced the published round 2 figures exactly (86 of 444 and 11 of 508) before any change.

## Company Brain

The same checker reads the recorded answers again (`run.py recheck`), with Claude's labels from
round 2. No new questions were possible, because new answers need the local chat models.

| Right answers held back | Before round 3 | After |
|---|---|---|
| Round 2 answers | 35 of 137 (26%) | 28 of 137 (20%) |
| Round 1 answers | 15% | 22 of 211 (10%) |

False answers passed stayed at 2 of 10. Wrong answers stopped fell from 18 to 17 of 31. Both sets
had been examined before, so these figures are on data the design could see.
