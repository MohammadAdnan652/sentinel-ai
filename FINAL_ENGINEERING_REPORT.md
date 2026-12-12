# Final engineering report

SENTINEL AI 0.1.0, by Mohammad Adnan. Checks run on 12 December 2026.

No earlier SENTINEL AI code was found on the computer, so this is a **new build**, not an upgrade.

**Status: ready for demos and portfolio use on one computer. Not certified for production.**

## 1. Implemented

All nine modules work: dashboard, evaluation lab, knowledge base with retrieval checks, playground, model comparison, risk analysis, human review, PDF and CSV reports, and audit log. Also included: test cases, agent workflow checks, a JSON API, roles and project access, a synthetic demo, an accuracy benchmark, account requests with approval, password reset by email, and light, dark and phone layouts. The interface was redesigned after the first build; see [UI_UX_VERIFICATION_REPORT.md](UI_UX_VERIFICATION_REPORT.md).

The playground and the model comparison need a configured AI provider. Without one, they say what to set up.

## 2. Not implemented

- Single sign-on and multi-factor authentication
- Running agents. Recorded tool calls are evaluated instead
- Offline detection of harmful advice, bias and toxicity. Medical, legal and financial answers are held for a person instead; see [HIGH_STAKES_SAFETY_REVIEW.md](HIGH_STAKES_SAFETY_REVIEW.md)
- Languages other than English, and reading text from scanned PDFs
- Scheduled evaluations and alerts
- PostgreSQL and more than one server process

## 3. Architecture

One FastAPI process, an SQLite database, and an evaluation engine that is independent of both. See [ARCHITECTURE.md](ARCHITECTURE.md).

## 4. Technologies

Python 3.11, FastAPI, Uvicorn, Jinja2, SQLAlchemy, Alembic, SQLite, Pydantic, ONNX Runtime, NumPy, ReportLab, pypdf, Argon2, and the official OpenAI and Anthropic libraries. Tools: pytest, Playwright, Ruff, mypy, Bandit and pip-audit. Exact versions are in `requirements.txt` and `requirements-dev.txt`.

## 5. Commands executed

```powershell
ruff check sentinel tests
ruff format --check sentinel tests
mypy sentinel
bandit -q -r sentinel -c pyproject.toml
pip-audit -r requirements.txt --no-deps --disable-pip
python -m pytest tests -q --cov
python -m sentinel benchmark
docker compose config
```

## 6. Results

| Check | Result |
|---|---|
| Full test suite | **403 passed, 0 unexpected failures, 3 expected failures** (example 29), 93% coverage, 10 min 4 s |
| Code coverage | 93% |
| Ruff, formatting, mypy | No issues |
| Benchmark, 42 test claims | 27 of 28 problem claims found, 2 false alarms |
| Sample project | 1 of 12 flawed and 11 of 12 corrected answers pass |
| Clean install from `requirements.txt` | Installed, created an account, started and reported ready |
| Compose file | Valid |

| Tests | Number |
|---|---|
| Text rules, risk patterns, metrics | 55 |
| Providers, against a local stand-in server | 26 |
| Security | 26 |
| Complete workflows, reports, API | 24 |
| Evaluator, judge, benchmark | 22 |
| Uploads and search | 23 |
| Database and migrations | 11 |
| Command line | 5 |
| Password reset | 32 |
| New accounts and approval | 25 |
| Faults found by the final audit | 68 |
| The harmful advice example | 8 |
| High-stakes safeguard | 40 |
| Review permissions and history | 22 |
| Review queue, filters, charts | 15 |
| Real browser (Microsoft Edge) | 4 |

Some tests failed during development. Most had wrong expectations in the test itself, and a few exposed real defects that were fixed, such as answers in the wrong format passing on a high average. No check was weakened to get a pass.

Extraction runs in a separate process, so its file shows 0% coverage although the upload tests exercise it.

## 7. Security checks

Automated tests cover sign-in, sessions, roles, project isolation, CSRF, SQL injection, script injection, malicious uploads, path traversal, rate limits, log contents and error pages. In addition, the running server was probed directly:

| Probe | Response |
|---|---|
| Page without signing in | 303, to the sign-in page |
| API without a token | 401 |
| Unknown host name | 400 |
| Form sent from another site | 403 |
| Path traversal, plain and encoded | 404 |
| SQL text in the sign-in form | 401 |
| 12 MB request | 413 |

These probes were made before the redesign; the automated tests for the same attacks passed after it. Bandit and pip-audit found no issues. The source contains no real keys. Details and known gaps are in [SECURITY.md](SECURITY.md).

## 8. Known limitations

- **Not verified:** live calls to OpenAI, Anthropic or any other provider, accuracy of the LLM judge, password reset through a real email provider, the Docker image, the GitHub workflow, Linux and macOS, and behaviour under load.
- The benchmark is small, simple, written for this project with AI help and not independently labelled.
- The offline models can be wrong in both directions. Known examples are in [EVALUATION_METHODOLOGY.md](EVALUATION_METHODOLOGY.md).
- The offline safety checks do not reliably detect harmful medical advice. High-stakes outputs require independent human or qualified specialist review. Topics can be missed: 143 of 144 were found in the last test, and 10 of 97 ordinary answers were marked by mistake.
- Rate limits and the run queue are in memory, so only one process is supported.

No functional bugs are known.

## 9. Deployment readiness

| Use | Ready? |
|---|---|
| Demo or portfolio on one computer | Yes |
| Trusted team on one server | After testing Docker or Linux, HTTPS and backups on that server |
| Public internet or regulated data | No. It needs an independent security review, multi-factor sign-in and load tests |

## 10. Next steps

1. Test one real call per provider you plan to show to clients.
2. Start Docker and build the image.
3. Review the repository, then publish it and let the GitHub workflow run.
4. Have someone else label new benchmark examples.
