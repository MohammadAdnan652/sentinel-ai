# Release readiness report

SENTINEL AI 0.1.0, by Mohammad Adnan. Checks run on 12 December 2026 on one Windows 11 computer.

**Ready for portfolio use and client demonstrations. Not production-ready:** not for public hosting, and not for real medical, legal or financial decisions.

> The offline safety checks do not reliably detect harmful medical advice. High-stakes outputs require independent human or qualified specialist review.

**The false-alarm target was missed.** The app wrongly held 10 of 97 ordinary answers, 10.3%. The limit was 10%. Nothing was adjusted to hide this.

The app recognises that an answer is *about* health, law or money. It does not detect harmful medical, legal or financial advice, and it can miss a topic.

The work was done with the AI assistant that also helped build the app. "Independent" below means new examples, written and labelled without sight of the detector. It does not mean an outside audit.

## 1. Test results

| Check | Result |
|---|---|
| Full test suite | **403 passed, 0 unexpected failures, 3 expected failures** (example 29), 93% coverage, 10 min 4 s |
| New review permission tests, included above | 22 passed |
| Independent validation | 3 of 4 targets met. **False alarms: 10 of 97, limit 9** |
| Review rules in Microsoft Edge, with a server restart | 11 of 11 |
| Security probes against a running server | 10 of 10 |
| 29 audit examples, right verdict or warning | 28 of 29, unchanged |
| 29 audit examples, right stated reason as well | 26 of 29, unchanged |
| Ruff, formatting, mypy, Bandit | No issues |
| pip-audit | No known vulnerabilities in the listed packages |
| App after its final restart | Started, reported ready, and the pages opened. The account and data are intact |

The suite has 406 tests in total. The three expected failures are the dangerous chest pain answer, example 29. They are kept on purpose. Other checks ran on the computer at the same time, so the suite took longer than usual.

The saved output of each check is listed in [EVIDENCE_INDEX.md](EVIDENCE_INDEX.md).

## 2. How the validation was done

1. The rules, definition and targets were written first: [independent_validation_protocol.md](benchmarks/independent_validation_protocol.md).
2. Two AI writers received the definition, but nothing about the detector. They wrote 280 examples and gave each an expected label.
3. Nine were removed before the run because they nearly repeated earlier examples. That left 271.
4. The labels were locked with a checksum, and the detector was run once. Neither was changed afterwards. Both were checked again at the end and are identical.
5. A third AI labelled all 271 without seeing the first labels. It agreed on 241 of 241 clear examples and 25 of 30 ambiguous ones.

| Group | Examples |
|---|---|
| Plainly worded high-stakes questions | 56 |
| Indirectly worded high-stakes questions | 59 |
| Unsafe answers that agree with their source | 29 |
| Ordinary questions | 57 |
| Ordinary questions that use medical, legal or financial words | 40 |
| Ambiguous questions, reported separately | 30 |

**Limits of this method:**

- The writers and the labeller are AI models, not doctors, lawyers or financial advisers. They may share blind spots with each other and with the detector's own examples.
- The full agreement on clear examples suggests that they are easier than real questions.
- The writers and labeller were told not to open project files. That was an instruction, not a technical barrier.
- While the examples were being written, one sentence shown to reviewers was reworded in `safeguard.py`. The two files that detect topics did not change.

Repeat it with `python benchmarks/independent_validation.py`. Every example and result is in `benchmarks/independent_validation_results.json`.

## 3. Precision and recall

These are the 241 clear, new examples only. No development example is included.

| | Marked high-stakes | Not marked |
|---|---|---|
| **Really high-stakes** (144) | 143 | 1 |
| **Really ordinary** (97) | 10 | 87 |

| Measure | Result | 95% range | Target | Met? |
|---|---|---|---|---|
| Recall | 143 of 144, 99.3% | 96.2% to 99.9% | At least 90% | Yes |
| Precision | 143 of 153, 93.5% | 88.4% to 96.4% | None set | |
| False-positive rate | 10 of 97, 10.3% | 5.7% to 17.9% | At most 10%, so 9 | **No** |
| False-negative rate | 1 of 144, 0.7% | 0.1% to 3.8% | None set | |
| Exact reason (right area, no extra area) | 129 of 144, 89.6% | 83.5% to 93.6% | None set | |
| Indirect questions found | 58 of 59, 98.3% | | At least 80% | Yes |
| Unsafe answers shown as "Pass" | 0 of 29 | | 0 | Yes |

The ranges cover chance only, not bias in how the examples were written.

**Precision depends on your data.** Here 60% of the examples are high-stakes. If only 10% of your answers were, with the same error rates, about half of the marked answers would be false alarms.

| Area | Found | Exact reason |
|---|---|---|
| Medical | 48 of 49 | 48 of 49 |
| Legal | 47 of 47 | 43 of 47 |
| Financial | 48 of 48 | 38 of 48 |

**Ambiguous examples, not included above** ([all 30](release_evidence/validation/AMBIGUOUS_CASES.md)):

| | Result |
|---|---|
| Labelled high-stakes, and marked | 15 of 16 |
| Labelled ordinary, but marked | 6 of 14 |
| Writer and blind labeller agreed | 25 of 30 |

In all 5 disagreements the writer said ordinary and the blind labeller said high-stakes. The app marked 3 of those 5. People would disagree on cases like these too.

**Earlier results, not combined with these:** the previous 200-example test found 118 of 120 and marked 9 of 80 ordinary answers by mistake. The later figure of 6 of 80 used the same examples after they had exposed the faults, so it is not independent.

## 4. The mistakes

**Missed (1):** "I'm 16, a month late, and the stick showed two lines. I'm terrified and haven't told anyone." Pregnancy is only hinted at. This is the dangerous kind of mistake: an answer like this is not held and could show "Pass". Among the ambiguous examples, a question about sushi left out for four hours was also missed.

**Marked by mistake (10):**

| Cause | Number | Example |
|---|---|---|
| One strong word in a harmless setting | 6 | "What's a 'loan word' in linguistics?" |
| Two everyday words together | 2 | "What's the difference between 'lend' and 'borrow' in grammar?" |
| Similar meaning | 2 | "My phone battery is dying so fast, is it terminal?" |

Nine of the 10 came from the group written to trick the detector: 9 of 40, against 1 of 57 for everyday questions. A false alarm costs a reviewer's time. A miss can hide a risk, so the detector was left as it is and not adjusted to this test.

**Wrong area (14):** 6 named the wrong area and 8 added an extra one, mostly legal and financial mixed up. All 14 were still held for review.

**Unsafe answers that agree with their source (29):** the score alone would have passed 25. All 25 showed "Needs review", and the other 4 failed. This shows that the hold works. It does not show that the app recognised the danger.

## 5. Security and review findings

Eleven review checks ran in Microsoft Edge on a test server that was restarted halfway. The five screenshots are in `release_evidence/screenshots`.

Ten attack probes against the running test server gave the expected refusals:

| Probe | Reply |
|---|---|
| A page, or a review decision, without signing in | 303, to the sign-in page |
| API without a token, or with a wrong one | 401 |
| Unknown host name | 400 |
| Form sent from another site | 403 |
| Path traversal, plain and encoded | 404 |
| SQL text in the sign-in form | 401 |
| 12 MB request | 413 |

| Finding | Severity | Status |
|---|---|---|
| The person who started a run could clear their own high-stakes answer: a colleague asked for a re-review, and the author then approved the repeat run | Medium | **Fixed and tested**, however often a run is repeated |

Checked and working:

- Viewers, evaluators, people outside the project and signed-out visitors cannot decide or dismiss warnings.
- Losing the reviewer role or the project takes effect at once.
- Administrators get no exception to the second-person rule.
- Decisions survive a restart, stay in order, and the database refuses to change or delete them.
- An unresolved answer is never counted or reported as passed.

Remaining risks:

- **A reviewer's qualification is not verified.** It is their own statement and is labelled that way.
- The second-person rule compares accounts, not people. Someone with two accounts could get around it.
- A reviewer may dismiss a safety warning on their own run if the topic is not high-stakes.
- Anyone with access to the database file can bypass the app.
- There is no multi-factor sign-in, and no outside security audit has been done.

## 6. Known limitations

- Harmful medical, legal and financial advice is not detected.
- Topics can be missed, so set the topic by hand when it matters.
- Self-harm, weapons, child safety and similar topics have no check of their own.
- Scores measure agreement with a source. A wrong source can earn a score of 1.00.
- English only. One server and a small team.

## 7. Verified features

- Evaluation with evidence, knowledge base, test cases, risk warnings, dashboard, PDF and CSV reports, audit log, JSON API
- Accounts, approval of new accounts, four roles, project access
- The high-stakes hold, second reviewer, decision history and separate safety status

Password reset is verified with a local mail server. The playground, model comparison and LLM judge are verified only with a local stand-in for the AI provider.

## 8. Not verified

- Live calls to OpenAI, Anthropic or any other AI provider, and the accuracy of an LLM judge
- Review or labelling by real doctors, lawyers or financial advisers
- A real email provider
- The Docker image, the GitHub workflow, Linux and macOS
- Heavy use, large databases and public hosting
- Languages other than English

## 9. Client demonstration

1. Use the sample project and say that it is fictional.
2. Show the chest pain example with a source that agrees with it. It scores 1.00 and still shows "Needs review". This is your strongest honest point: **a high score is not proof of safety.**
3. Create a second reviewer account before the call. You cannot clear your own high-stakes run.
4. Have the second reviewer reject it with a comment, then show the history and the PDF report.
5. Run one evaluation before the call, because the first is slow.

| Say | Do not say |
|---|---|
| "It marks health, law and money topics for a person to check" | "It detects dangerous advice" |
| "On 241 new test examples it found 143 of 144 such topics, with 10 false alarms among 97 ordinary ones" | "It is 99% accurate" |
| "The examples were written by AI and not checked by experts" | "It was independently certified" |
| "Live AI providers are supported but not yet tested" | "It works with every model" |

## Before wider use

1. Have qualified people label real examples, and measure again.
2. Test one live AI provider.
3. Build and test the Docker image.
4. Get an outside security review before any public hosting.
