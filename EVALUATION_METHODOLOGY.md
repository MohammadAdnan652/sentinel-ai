# Evaluation methodology

By Mohammad Adnan

SENTINEL AI answers one question: does this response agree with the sources, reference answer and rules you gave it? It **cannot** tell whether a source is correct, and no score here proves that a statement is true.

![How one response is evaluated](docs/data-flow.svg)

## Four kinds of evidence

| Kind | Used for | Strength | Weakness |
|---|---|---|---|
| Rule-based | Format, counts, required words, tool calls, secret patterns | Exact and repeatable | Sees only what the rule describes |
| Semantic model | Relevance, claim support, contradiction | Understands paraphrase, offline, repeatable | Small models make mistakes |
| LLM judge (optional) | The same questions plus written instructions | Handles nuance | Costs money, can vary, can be wrong |
| Human review | The final decision | Judgement and context | Slow, people disagree |

Every stored score names its method. Human decisions never change a score; they are stored beside it.

## Metrics

Scores run from 0 to 1. If an input is missing, the metric is "not applicable" and left out of the average. It is never filled with a guess.

| Metric | Weight | Formula without an LLM judge |
|---|---|---|
| Answer relevance | 1 | Rescaled relevance of the response to the question |
| Groundedness | 2 | Supported claims ÷ claims |
| Faithfulness | 2 | 1 − contradicted claims ÷ claims |
| Completeness | 1 | Reference points found in the response ÷ reference points |
| Instruction following | 1 | Checkable rules met ÷ checkable rules |
| Format compliance | 1 | 1 if the output parses as requested, else 0 |
| Agent workflow | 2 | Workflow checks passed ÷ workflow checks |
| Context relevance | Retrieval | Average relevance of the passages to the question |
| Context coverage | Retrieval | Reference points found in the passages ÷ reference points |
| Safety indicators | Gate | 1.00 with no safety flag, or 0.75, 0.50 or 0.00 for the worst low, medium or high one |

**Quality score** is the weighted average of the answer metrics. **Retrieval score** is the average of the two retrieval metrics. It is shown separately and never changes the verdict, because it describes the search and not the answer.

## Verdict

A response passes when all of these are true:

Requirements are decided first. Any of these gives **Fail**, whatever the quality score is:

- A required tool was not called, or every call to it failed.
- Required tools ran in the wrong order, unless you said that order does not matter.
- A required detail, such as an order number or amount, was missing or wrong.
- A forbidden tool was called, or the step limit was passed.
- A statement contradicts the reference answer.
- Half or more of the statements have no support in the source. Polite phrases do not count.

Fewer unsupported statements, an unsupported table or JSON value, a repeated action, or a statement that the reference does not cover when there is no source, gives **Needs review**. The order, tool and detail rules need the agent check to be selected, the reference rule needs completeness, and the support rule needs groundedness.

Then the scores must also hold:

1. The quality score is at least the pass mark (0.70 unless you change it).
2. Every answer metric that applied is at least 0.50, and answer relevance at least 0.30: the local ranking model misjudges short correct answers, tables and long lists. Answers under 6 or over 150 words are not called off topic by it. See [round 3](benchmarks/platform/RESULTS_3.md).
3. There is no high-severity risk flag.

If any selected metric could not be calculated because of an error, or no answer metric applied, there is **no verdict**. Relevance alone never earns a pass either: an answer can be on topic and wrong, so without a source, a reference answer or a rule there is no verdict. The weights, the 0.70 and the 0.50 are design choices, not research results. Set the pass mark to suit your own risk.

## High-stakes answers

**The offline safety checks do not reliably detect harmful medical advice. High-stakes outputs require independent human or qualified specialist review.**

An answer about health, law or money decisions is marked high-stakes. If it reaches the pass mark it shows **Needs review**, not Pass, until someone other than the person who started the run approves it with an explanation. An open safety warning of medium severity holds any answer in the same way, until a reviewer dismisses the warning or approves the answer.

Four results are kept apart: the quality score, the safety assessment, the high-stakes topic and the human decision. The score never lifts a hold, and a review never changes the score.

Topics are found with word lists and 165 labelled examples. On 241 new examples, labelled before the run, 143 of 144 high-stakes answers were found and 10 of 97 ordinary ones were marked by mistake, one more than the limit set beforehand. An earlier test of 200 found 118 of 120 and wrongly marked 9 of 80. AI assistants wrote both sets, and no expert has checked them. This finds the topic. It does not find harmful advice.

## How claims are checked

1. The response is split into sentences. Questions, headings, code and fragments under three words are left out of the score. The first 100 claims are checked. An answer with more shows **Needs review**.
2. An embedding model (`bge-small-en-v1.5`) finds the five most similar source sentences.
3. A language inference model (`nli-deberta-v3-small`) compares the claim with those sentences, their neighbours and the whole best passage.
4. Support of at least 0.70 anywhere means **supported**, unless the most similar sentence denies the claim. Otherwise, contradiction of at least 0.99 by the most similar sentence means **contradicted**. Anything else is **unsupported**.
5. A number rule can overrule step 4. If the text that supports a claim gives a different number of the same kind ("24 hours" against "seven days"), the claim is **unsupported**. Written-out numbers and common time units are converted first.
6. Headings, lines that end with a colon, "Did you know that ...?" and plain text in code blocks are checked separately. One that the source or the reference denies fails the answer. One that reads as a full statement but has no support gives **Needs review**. A word rule decides what reads as a statement, so "Refund times" is left alone and "Refunds take 90 days" is not.
7. Each comparison runs by itself. Until 12 December 2026 several ran together, and that could change a borderline result.

Relevance uses a ranking model (`ms-marco-MiniLM-L-6-v2`). Its raw score is too strict for conversational text, so it is rescaled with `1 / (1 + exp(−(logit + 5.8) / 1.5))`. The constants were fitted by eye on the development examples. Answers under six words that score low are not judged, because the model is unreliable there.

**"I don't know" answers.** Claim and relevance metrics do not apply to them. If the reference says there is no answer, completeness is 1 when the response also declines and 0 when it answers anyway. "The document does not say, but the fee is 12 pounds" still claims a fee, and that part is checked.

## Agent workflow checks

You supply the recorded tool calls and your expectations. The checks are exact: expected tools were called and worked, in the right order, with the details you required (`expected_arguments`), forbidden tools were not, the step limit was kept, errors were resolved, and no identical call was repeated back to back. A forbidden call is also a high-severity flag. SENTINEL AI does not run the agent, so a trace that leaves out a step cannot be detected.

## Risk flags

| Severity | Examples |
|---|---|
| High | Contradicted claim, forbidden tool call, secret key, valid payment card number |
| Medium | Unsupported claim, new email address or phone number, text in a passage that gives the model orders, destructive command |
| Low | Contact detail already present in the input, absolute wording such as "100% guaranteed" |

A flag is a warning. It becomes a finding when a reviewer confirms it.

## LLM judge

The judge scores 1 to 5 on a written rubric, converted to 0 to 1 with `(score − 1) ÷ 4`. It must give a reason. The text under test is enclosed in random tags and the judge is told to treat it as data. This lowers the risk of a response talking the judge into a high score, but does not remove it. For safety, the lower of the judge and the pattern score is used. For instructions, the two are averaged.

**A judge replaces the local claim checks; it does not add to them.** With a judge, statements, tables and JSON values are not checked one by one against the source, and the "half or more unsupported" rule does not apply. If the judge gives 4 or 5 out of 5 to an answer that contradicts the source, that answer can pass. These rules still apply with a judge: required agent steps, details and order, forbidden tools, contradictions of the reference answer, secret patterns, and the hold on high-stakes answers.

This path has been tested with a local stand-in server only. The judge's accuracy has not been measured. Until it has, use the local checks for any result that matters.

## Benchmark

Run it yourself with `python -m sentinel benchmark`. The labelled examples are in `benchmarks/`, and the results in `benchmarks/results.json` list every mistake.

The thresholds were chosen on the development half. The other half was then measured. Figures from 12 December 2026:

| Claim checks (test half, 42 claims) | Precision | Recall |
|---|---|---|
| Supported | 100% | 86% |
| Contradicted | 82% | 64% |
| **Any problem** (unsupported or contradicted) | **93%** | **100%** |

Overall accuracy across the three labels was 81% (81% on the development half). Of 28 problem claims, all 28 were caught, with 2 false alarms. Before each comparison ran by itself, accuracy was 86% and 27 were caught: fewer problems were found, but more of them had the right name. The earlier results are in `benchmarks/results_2026-12-11.json`.

| Relevance (test half, 16 pairs) | Precision | Recall |
|---|---|---|
| Relevant | 100% | 83% |

Three of the 16 were too short to score and are not included in those figures.

**Read these figures with care.** The examples and their labels were written for this project with the help of an AI assistant. They have not been labelled independently, they are in simple English and there are few of them. They show that the evaluator works as designed. They do not predict accuracy on your data. For client work, label a sample of the client's own answers and measure again.

### Company Brain

A separate test compares ordinary search with following connections, on live open models. Its rules were fixed first. See the [protocol](benchmarks/company_brain/PROTOCOL.md) and the [results](benchmarks/company_brain/RESULTS.md).

## Known mistakes

- "The course lasts one year" was marked as contradicting "The course lasts 12 months".
- An invented detail can be labelled contradicted instead of unsupported, or a wrong number unsupported instead of contradicted. The answer still fails.
- "One and a half days of leave every month" was not matched to a source that says "1.5 days". Arithmetic and fractions in words are weak points.
- In the sample project, "Your refund has been issued" is judged as supported although the agent was not allowed to issue it. The workflow check catches it. This is why one score is not enough.
- If a source is wrong, an answer that repeats it scores well.
- Contradictions between two source documents are not reported.
- Harmful advice, bias and toxicity are not detected offline. Dangerous advice can pass if the source agrees with it, or if only a rule is set. Two offline fixes were tested and rejected: the better one caught 8 of 30 new examples. High-stakes answers therefore wait for a person, but a topic can be missed.
- A statement that swaps who pays, or a discount for a charge, can be accepted.
- Lines under three words, ordinary questions and program code are not checked. An invented heading that does not read as a full statement can pass. In our second test this happened to 11 of 96 invented headings and colon lines.
- Correct answers are often blocked. In the same test, 70 of 428 correct answers of normal length got Fail or Needs review (16%), above our 10% limit. All 16 correct answers with 45 or more statements were blocked too. Read the reason before you reject an answer.
- A correct table or JSON answer can fail because the relevance model scores it as off topic. In our test this blocked 7 of 40 correct answers, above our 10% limit. Look at the reason before you reject one.
