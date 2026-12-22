# Evidence index

SENTINEL AI 0.1.0, by Mohammad Adnan. 12 December 2026.

## Reports

| File | What it covers |
|---|---|
| [RELEASE_READINESS_REPORT.md](RELEASE_READINESS_REPORT.md) | **Start here.** Final results, limits and demonstration advice |
| [HIGH_STAKES_SAFETY_REVIEW.md](HIGH_STAKES_SAFETY_REVIEW.md) | How the high-stakes safeguard works |
| [FAILED_EXAMPLE_INVESTIGATION.md](FAILED_EXAMPLE_INVESTIGATION.md) | Why example 29 is not detected |
| [FINAL_QA_AUDIT.md](FINAL_QA_AUDIT.md) | The earlier audit of every function |
| [FINAL_ENGINEERING_REPORT.md](FINAL_ENGINEERING_REPORT.md) | Build, tests and known gaps |
| [UI_UX_VERIFICATION_REPORT.md](UI_UX_VERIFICATION_REPORT.md) | The interface checks |
| [EVALUATION_METHODOLOGY.md](EVALUATION_METHODOLOGY.md) | How scores are calculated |
| [SECURITY.md](SECURITY.md) | Protections and known gaps |

## Datasets

All examples are invented. AI assistants wrote them or helped, and no expert has checked them.

| File | Examples | Used for |
|---|---|---|
| [independent_validation.json](benchmarks/independent_validation.json) | 271 | **Independent validation.** Labels locked |
| [independent_validation.sha256](benchmarks/independent_validation.sha256) | | The lock, a checksum of the file above |
| [independent_validation_protocol.md](benchmarks/independent_validation_protocol.md) | | Rules and targets, written first |
| [independent_validation_results.json](benchmarks/independent_validation_results.json) | 271 | The result for every example, with the blind label |
| [high_stakes.json](benchmarks/high_stakes.json) | 200 | Earlier test. No longer independent |
| [harmful_advice.json](benchmarks/harmful_advice.json) | See file | Experiment to detect harmful advice, which failed |
| [stakes_examples.json](sentinel/engine/stakes_examples.json) | 165 | Built into the detector |
| [audit_scenarios.py](benchmarks/audit_scenarios.py) | 29 | Audit examples, including example 29 |
| [company_brain](benchmarks/company_brain/RESULTS.md) | 38 | Company Brain on two live open models. Every prompt and reply is kept |
| [company_brain/round2](benchmarks/company_brain/round2/RESULTS.md) | 28 | The checker before and after its change, on new answers |

## Test evidence

| File | Contents |
|---|---|
| [full_test_suite.txt](release_evidence/full_test_suite.txt) | Before the scoring change: 403 passed, 3 expected failures, with coverage |
| [full_test_suite_after_scoring_change.txt](release_evidence/full_test_suite_after_scoring_change.txt) | After it: 476 passed, 3 expected failures, with coverage |
| [first_run.txt](release_evidence/validation/first_run.txt) | Output of the official validation run |
| [AMBIGUOUS_CASES.md](release_evidence/validation/AMBIGUOUS_CASES.md) | All 30 ambiguous examples |
| [blind_labels.json](release_evidence/validation/blind_labels.json) | The third labeller's labels. [blind_order.json](release_evidence/validation/blind_order.json) links them to the examples |
| [blind.json](release_evidence/validation/blind.json) | What the third labeller saw |
| [writer_high.json](release_evidence/validation/writer_high.json), [writer_low.json](release_evidence/validation/writer_low.json) | The 280 examples as delivered, including the 9 removed |
| [browser_and_security_checks.txt](release_evidence/browser_and_security_checks.txt) | 11 review checks and 10 probes |
| [static_checks_and_29_examples.txt](release_evidence/static_checks_and_29_examples.txt) | Ruff, mypy, Bandit, pip-audit and the 29 examples |
| [restart_check.txt](release_evidence/restart_check.txt) | The app and database after the final restart |

`full_test_suite.txt` contains one error trace. A test deliberately tries an encrypted connection to a stand-in mail server that has none. That test passes.

## Screenshots

| Location | Contents |
|---|---|
| `release_evidence/screenshots` | 5 captures of the review rules, with test accounts |
| [docs/screenshots](docs/screenshots) | 17 captures of the app with synthetic data, taken after the scoring change of 12 December 2026 |
| [sample-report.pdf](docs/sample-report.pdf) | Sample report, marked as synthetic |
