# Company Brain benchmark: results

Run on 22 December 2026 with the rules in [PROTOCOL.md](PROTOCOL.md), which were written and committed before the first run. Two open-weight models ran through Ollama on a standard GitHub runner, without a graphics card or an API key. No text left the machine. Every prompt, source and reply is in [`results/`](results).

> The checker was changed after this run. [Round 2](round2/RESULTS.md) tests it on new, harder questions, where connections did help compared with the same number of passages.

## The short version

- **Following connections gave no clear gain on this set.** The small models already answered almost everything from ordinary search.
- **Two free 4B-class models answered 95 to 97% correctly by the fixed rule**, and 87 to 97% by Claude's stricter reading. That includes questions that need two or three linked facts, and questions the documents cannot answer.
- **The checker is too strict.** It stopped most wrong answers from being marked "supported", but it also held back more than a third of the right ones.

## Answers

Right answers out of 38. The first figure is the main score, by fixed rule. The second is Claude's.

| Sources given to the model | Gemma 4 E4B | Qwen 3.5 4B | Both, main score | Both, Claude |
|---|---|---|---|---|
| Search: 4 passages | 36 / 33 | 37 / 35 | 73 of 76 | 68 of 76 |
| More search: 10 passages | 36 / 36 | 37 / 36 | 73 of 76 | 72 of 76 |
| Connections and 4 passages | 37 / 37 | 37 / 34 | 74 of 76 | 71 of 76 |

A difference of two or three answers means little here. By Claude's score, connections beat plain search by 3 answers of 76 and lost to more search by 1.

Main score by type of question:

| Model and sources | Single (8) | Two steps (10) | Three steps (6) | Replaced (7) | Not in the documents (7) |
|---|---|---|---|---|---|
| Gemma, search | 8 | 9 | 5 | 7 | 7 |
| Gemma, more search | 7 | 9 | 6 | 7 | 7 |
| Gemma, connections | 8 | 10 | 5 | 7 | 7 |
| Qwen, search | 8 | 9 | 6 | 7 | 7 |
| Qwen, more search | 8 | 9 | 6 | 7 | 7 |
| Qwen, connections | 8 | 10 | 5 | 7 | 7 |

The one two-step question that only connections solved for both models was "Which project must finish before work on the Compass scheme can restart, and who runs it?" Its answer is spread over two documents, and search did not bring back the second one.

The two scores agree on 217 of 228 answers (95%). The fixed rule looks for names, so it accepts an answer that holds the right name and then draws the wrong conclusion. In the other direction, it rejected "July 17" because it expected "17 July".

## Reading connections

| | Gemma 4 E4B | Qwen 3.5 4B |
|---|---|---|
| Hand-listed connections found | 26 of 35 (74%) | 17 of 35 (49%) |
| Kept connections that are correct, by Claude | 85 of 86 (99%) | 46 of 54 (85%) |
| Proposed, but dropped because the text did not back them up | 0 | 21 |
| Documents whose list could not be read | 0 | 1 of 17 |

Part of what was missed is a naming problem. Gemma wrote "The contract with Kestrel Hosting" where the hand-made list says "Kestrel Hosting", so that connection does not join up with the others.

## Catching mistakes

| All 228 answers | By the main score | By Claude's score |
|---|---|---|
| Wrong answers not marked "supported" | 4 of 8 | 14 of 17 (82%) |
| Right answers held back | 88 of 220 (40%) | 77 of 211 (36%) |

With connections as sources, 25 of 74 right answers were held back (34%). Many of the others put two facts from two documents into one sentence, which the local model rarely accepts. By Claude's score, three wrong answers got through. Two left out part of what was asked, in sentences that were true for their sources. **The third was plainly false:** Qwen wrote that the Lookout project must finish first, and the checker marked that "supported" although the source it named does not mention the Lookout project.

## What this does not show

- Claude wrote the documents, questions, labels and app, and gave the second score. The answers were shown without the model or the kind of source. For Gemma, however, Claude had already seen the answers by kind of source while checking that the run had worked, so that score was not blind. No person has checked anything.
- 38 questions about 17 short documents in clean English are too easy to separate the three ways. One document lists who reports to whom, which helps ordinary search. A real company has thousands of long, untidy documents. **This is not evidence about real company data.**
- Each model answered once. Another run would differ by a few answers.
- OpenAI, Anthropic and Google models were not tested.

## Notes on the run

The first attempt stopped before any question was asked, because the script sent the wrong model name. That was fixed and the run was repeated. No prompt, rule, question or label was changed.

## Run it again

```
python -m benchmarks.company_brain.run answer NAME --target compatible/MODEL
python -m benchmarks.company_brain.run report
```

The workflow "company brain benchmark" does the same on GitHub. It took about 30 minutes for Gemma and 100 minutes for Qwen.
