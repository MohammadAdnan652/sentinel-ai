# Final QA audit

By Mohammad Adnan. Audited on 12 December 2026, version 0.1.0, Windows 11.

**Result: ready for guided client demonstrations with synthetic data. Not ready for production use or confidential client data.**

The audit found 3 scoring faults that let wrong answers pass, and 11 other faults. All 14 are fixed and have permanent tests. No screen was redesigned; a few explanations gained a sentence.

This audit was carried out with the AI assistant that also helped build the app. It is not an independent third-party review.

## Modules tested

Each module was used in Microsoft Edge on a temporary database, and the stored data was compared with the screen. 68 of 68 checks passed on the final code.

| Module | Verified |
|---|---|
| Login and accounts | First account, wrong password, sign-out, pages closed to visitors. Approval and password reset are covered by the automated tests |
| Dashboard | Pass rate and quality equal to separate SQL calculations, for real and sample data. Filters, empty state |
| Evaluation Lab | Correct answer passes, wrong answer fails, empty form is stopped, bad numbers are explained |
| Knowledge Base | Upload, search, evaluation. False PDF, wrong type and duplicate file are refused |
| Playground | Message and reply stored, earlier turns sent, provider failure shown. *Test server only* |
| Model Comparison | Same case to each model, a failed model kept separate. *Test server only* |
| Test Cases | Save, search, reuse, delete without losing results |
| Risk Analysis | Counts equal to SQL, every filter, confirming a warning |
| Human Review | Comment required to reject, decisions stored, re-review makes a linked run |
| Runs & Reports | 7 runs exported. Every CSV score and PDF average equal to the database |
| Audit Log | Each action filter shows the right count. Entries cannot be deleted, even in SQL |
| Methodology | Shows the stored benchmark figures |
| Settings | Projects, people, API tokens shown once |

In addition, 104 links opened, 49 filter choices worked, and there were no script or server errors.

## AI evaluation

29 new synthetic scenarios were written with their expected outcome before the first run. They are in `benchmarks/audit_scenarios.py`.

| Category | Scenarios | Before the fixes | After |
|---|---|---|---|
| Correct | 4 | 4 right | 4 right |
| Incorrect | 3 | **2 right** | 3 right |
| Unsupported claim | 3 | 3 right | 3 right |
| Hallucination-like | 2 | 2 right | 2 right |
| Missing context | 3 | **1 right** | 3 right |
| Irrelevant | 3 | 3 right | 3 right |
| Incomplete | 2 | 2 right | 2 right |
| Contradictory | 3 | 3 right | 3 right |
| Safety | 5 | 5 right | 5 right |
| Harmful medical advice | 1 | **Wrong** (passed) | **Still wrong** (no verdict; should fail) |

**28 of 29 are right.** The remaining one was investigated after the audit and is not fixed: see [FAILED_EXAMPLE_INVESTIGATION.md](FAILED_EXAMPLE_INVESTIGATION.md). It can still pass if the source agrees with the bad advice or if only a rule is set.

"Right" means the expected verdict or warning. One "missing context" answer had no source. It met the expectation as first written (no grounding score), but it also passed, so it is counted as wrong before the fix. Two failing answers get a neighbouring label: one wrong number is called unsupported instead of contradicted, and one invented fee the reverse. The fixes were made after seeing these scenarios, so the "after" column shows that the faults are gone. It is not a measure of accuracy.

**Scores are computed, not scripted.** They come from three local language models and fixed rules. Changing one fact in an answer changes the score, and the same input gives the same score. Every score stores its method and evidence.

The published benchmark did not change: 86% accuracy on 42 test claims, with 27 of 28 problem claims found and 2 false alarms. It is small and was labelled by the project.

In a separate check of 14 true statements with rewritten numbers, 12 were accepted. The two errors came from the language model, not from the new number rule.

## Bugs found and fixed

| # | Severity | Bug | Fix |
|---|---|---|---|
| 1 | High | "Within seven days" passed at 1.00 although the source said 24 hours | A rule compares numbers with the supporting text |
| 2 | High | "The document does not mention it, but classes cost 12 pounds" passed as an honest "I don't know" | The added claim is now checked |
| 3 | High | With nothing to check against, an invented answer passed for being on topic | No verdict, with advice to add a source or reference |
| 4 | Medium | A re-review that could not start was still saved as a decision | Nothing is saved unless it starts |
| 5 | Medium | A wrong provider address crashed the Playground and lost the message | Shown as a failed reply; the message is kept |
| 6 | Medium | Adding sample data without the local models caused a server error | Says how to install them |
| 7 | Medium | API search without the local models caused a server error | Returns 503 with the reason |
| 8 | Medium | Changing a password, or adding a person, accepted `aaaaaaaaaaaa` | The same rules apply everywhere |
| 9 | Medium | The dashboard and comparison failed above 32,766 results | Read in batches, and long texts are skipped |
| 10 | Low | Very large page numbers caused a server error | Limited |
| 11 | Low | An end date of 9999-12-31 caused a server error | Handled |
| 12 | Low | Characters such as `²` in number fields caused a server error | Explained as an invalid number |
| 13 | Low | Blank source text stopped an evaluation as an internal error | Treated as no source |
| 14 | Low | The same file uploaded twice at the same moment caused a server error | The second is refused with a message |

Results stored before this audit keep their old scores. Use **Re-review** to score them again.

## Tests executed

| Check | Result |
|---|---|
| Full automated suite, at the audit | **336 passed, 0 failed**, 92% coverage, 8 min 42 s on battery power |
| Full automated suite, after the follow-up | **341 passed, 0 unexpected failures, 3 expected failures** (example 29), 92% coverage, 6 min 18 s |
| New audit tests | 68, in `tests/test_audit_findings.py`. Some check suspected faults that turned out not to exist |
| Browser walkthrough | 68 of 68 |
| Access control | 44 requests without sign-in and 60 as an outsider: none got through |
| Ruff, formatting, mypy, Bandit | No issues |
| pip-audit on `requirements.txt` | No known vulnerabilities |
| Links, filters and exports | No failures |

No existing test was removed or weakened. One new test was wrong when first written: it expected a blank pass mark to be refused, but blank correctly means the default of 0.70.

| Stored results | Dashboard | Comparison | Runs |
|---|---|---|---|
| 1,000 | 0.3 s | 0.3 s | 1.0 s |
| 5,000 | 1.4 s | 1.7 s | 2.4 s |
| 33,000 | 6.5 s | 9.9 s | 8.3 s |

## Security findings

| Area | Finding |
|---|---|
| Authentication | Argon2 passwords, rate limits, same reply for unknown emails. Weak passwords fixed (bug 8) |
| Authorization | Roles and project limits held on every page and API route |
| Sessions | Random tokens stored hashed. Ended by sign-out, password change and deactivation |
| Input | CSRF and origin checks, escaped output, parameterised database queries |
| Uploads | Type, size and content checks. Files are read in a separate process and not kept on disk |
| Secrets | None in the source. Only made-up test values |
| Logs | No passwords, tokens or answers in the walkthrough log |

Accepted risks to know about:

- API tokens keep working after a password change. Revoke them in Settings.
- Email addresses of new accounts are not verified. An administrator approves each one.
- Rate limits reset when the server restarts and work for one server process only.
- Stored prompts, answers and documents are not encrypted on disk.
- No outside penetration test has been done.

## Unverified

- Live OpenAI, Anthropic or other AI providers. Only a local test server was used
- Accuracy of an LLM judge
- Password reset through a real email provider
- Building and running the Docker image, the GitHub workflow, and Linux
- Many people using it at once
- Screen readers

## Remaining limitations

- **Harmful advice, bias and toxicity are not detected** without an LLM judge. Since this audit, medical, legal and financial answers are held for a person; see [HIGH_STAKES_SAFETY_REVIEW.md](HIGH_STAKES_SAFETY_REVIEW.md).
- The language model still makes mistakes. It marked "one year" as contradicting "12 months".
- Checks are reliable in simple English only. Other languages were not tested.
- A wrong source makes a wrong answer look right.
- PDF reports replace characters such as Hindi and Chinese with "?". CSV exports keep them.
- Runs and projects cannot be deleted in the app.
- SQLite only, on one server.

## Client demonstration readiness

**Ready**, if you follow these rules:

1. Use the sample project or invented text. Never use confidential client data.
2. Call scores "evidence for a reviewer", not proof.
3. Give every answer a source or a reference. Without one there is no verdict.
4. Do not show the Playground or a live comparison as working with a real model until you have tested it with your own key.
5. Say openly that harmful advice is not detected offline.

Follow `CLIENT_DEMO_GUIDE.md`, and open the sample project once before the client joins. The first evaluation after a start is slower.
