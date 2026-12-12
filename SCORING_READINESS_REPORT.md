# Scoring readiness report

SENTINEL AI, 12 December 2026, by Mohammad Adnan. This covers the scoring only. The wider [release report](RELEASE_READINESS_REPORT.md) was written before the scoring change and is kept as it was.

> **Update, later on 12 December 2026.** Items 1, 2, 3 and 7 are now fixed. On a new locked set, wrong answers that passed fell from 190 to 11 of 508. Correct answers that were blocked fell from 102 to 86 of 444, which still misses the 10% limit. Figures, limits and one rejected first version are in [RESULTS_2.md](benchmarks/platform/RESULTS_2.md). Everything below describes the version before that fix.

## Decision

**Ready to demonstrate with the sample project. Not ready for paid evaluation of client answers.** Two fixes come first: claims must be checked one at a time, and skipped text must not pass silently. The LLM judge must not be offered yet.

No scoring or application code was changed for this report. Everything below was measured on the current version. The new test examples are small, and the AI assistant that helped build the app wrote them, so they show what can happen and not how often.

## Priorities

| # | Issue | Error type | Class | Recommendation |
|---|---|---|---|---|
| 1 | Wrong statements in headings, colon lines, questions and code blocks are skipped | Bad answer passes | **Blocker** | **Fix now** |
| 2 | Statements after the 40th are not checked, and the answer can still pass | Bad answer passes | **Blocker** | **Fix now** |
| 3 | Claims are scored in batches, which changes borderline results | Bad answer passes | **Blocker** | **Fix now** |
| 4 | An LLM judge replaces the local claim checks | Bad answer passes | **Blocker for the judge only.** It is off by default | **Document now.** Fix before offering it |
| 5 | Correct tables and JSON blocked as off topic | Good answer blocked | Acceptable limitation | **Document now.** Improve later |
| 6 | The model accepts some reversed meanings | Bad answer passes | Acceptable limitation | **Document now.** A better model is for later |
| 7 | Methodology page in the app and the API guide lack the new rules | Outdated text | Not a blocker for demos | **Fix with items 1 to 3** |
| 8 | Plain answers blocked by the relevance model | Good answer blocked | Within the 10% limit | **Defer** |

An error that lets a bad answer pass is ranked above one that blocks a good answer, because a person sees the second kind and not the first.

## 1. The two bad answers that passed at 1.00

Both contain the same wrong sentence, so this is one fault and not two.

- **Source:** customers with a reusable cup get 30 cents off.
- **Answer:** they "pay 30 cents extra".
- **Result:** accepted as supported, at 0.97.

**Cause.** The local language model is compressed, and it scores up to eight texts together. The other texts in the group change the numbers. Checked alone, the same sentence scored at most 0.59. The limit for support is 0.70, so it would have failed.

| Development data | Now | One at a time |
|---|---|---|
| Bad answers that passed, of 122 | 2 | **0** |
| Good answers blocked, of 65 | 6 | 6 |
| Time for 187 cases | 28.5 s | 28.7 s |
| Older claims set: exact label, of 42 | 33 | 33 |

Four other wrong answers moved between Fail and Needs review. None passed.

**What this does not fix.** The model still makes real mistakes. Of 12 new statements with the meaning reversed, 2 were accepted either way, for example "Guests who bring a pet get 12 dollars off" where the source says they pay 12 dollars more. All 12 correct versions were accepted.

## 2. Correct tables and JSON that are blocked

7 of 40 were blocked (17.5%, limit 10%). They come from 3 of the 8 scenarios: parking charges, baggage allowance and stock.

**Cause.** In all 7, every value was correctly confirmed. The only failing check was relevance, which must reach 0.50 and scored 0.05 to 0.31. That model was trained to rank search results, and a table shares few words with a question. The same parking facts scored 0.05 as a table and 0.99 as sentences.

**The obvious repair does not work.** Turning tables into sentences before scoring relevance raised some scores and lowered others: one fell from 0.63 to 0.31. A second idea, comparing meaning with the embedding model, rated one correct table below an unrelated one (0.50 against 0.57).

**A safer option for later:** when every value is confirmed and only relevance fails, show Needs review instead of Fail. That is kinder to good answers but would still count as blocked under our target.

**Why it can wait.** It blocks good answers and never passes bad ones: 0 of 40 wrong tables and JSON answers passed. The reason is shown to the user.

## 3. Headings and other skipped text

The wrong statement "Refunds take 90 business days" was placed above a correct answer. The source says 7.

| Where the wrong statement was | Result |
|---|---|
| Normal sentence, quote, HTML heading | Fail |
| Bold line, bullet, numbered item, underlined heading | Needs review |
| **`#` heading, line ending in a colon, question, code block, two-word line** | **Pass, with no warning** |
| **Statement 41 of 41** | **Pass.** The details say that one was not checked |

**Risk: high.** AI answers often use `#` headings, and a heading is what people read first. Long answers can pass 40 statements. I have no real client answers, so how often this happens is unknown.

**Possible fix, tried outside the app.** Fail a heading only when the source contradicts it. This caught 5 of 5 wrong headings and wrongly failed 0 of 8 harmless ones, such as "How refunds work". Headings with invented details would still need a review rule. Answers over the limit should show Needs review.

## 4. The LLM judge

The judge is optional and off by default. It has never been tested with a live provider. These results use fixed stand-in replies, so they show what the rules do with a score, not how good a real judge is.

| Answer | Local checks | Judge gives 5 or 4 | Judge gives 3 or 2 |
|---|---|---|---|
| Contradicts the source | Fail | **Pass** | Fail |
| Wrong value in a table | Fail | **Pass** | Fail |
| Half has no support | Fail | **Pass** | Fail |
| Extra statement that the reference lacks, no source | Needs review | **Pass** | **Pass** |
| Contradicts the reference answer | Fail | Fail | Fail |
| Required tool failed | Fail | Fail | Fail |

**Until this is fixed,** do not use or sell judge results as a pass. The fix is to keep the local claim checks running beside the judge. It then needs a test with a real provider, which costs money and your approval.

## 5. Client documents

| Document | Finding | Status |
|---|---|---|
| Client copy of the method notes | Did not have the new rules | **Updated.** Matches the main copy except for one image path |
| Method notes, both copies | Did not explain the judge, 40-statement and table limits | **Added** |
| Technical questions and answers | Two answers described the old scoring | **Updated**, with the judge limit |
| Methodology page inside the app | "Pass or fail" lists three conditions and not the new requirements | **Still outdated.** It is application code |
| `API_DOCUMENTATION.md` | Does not list `expected_arguments` or `any_tool_order` | **Still outdated** |
| Earlier reports | Describe the version before the scoring change | Kept as records |

## Recommended next step

Fix items 1 to 3 together, then correct the two outdated documents. All three fixes change the scoring, so:

1. Lock a new validation set first. The existing one has now been examined and can no longer give a fair result.
2. Build on development cases only, then run the new set once.
3. Repeat the published benchmarks, and report any figure that changes before touching the portfolio.

The scripts behind these results are not part of this repository.
