# SENTINEL AI

**AI Reliability & Evaluation Platform, by [Mohammad Adnan](https://mohammadadnan652.github.io/)**

SENTINEL AI tests the answers that AI assistants give. It finds claims the source documents do not support, checks whether retrieval found the right text, checks which tools an agent called, and turns the result into a report. People review the failures before anything counts as a finding.

It also holds a **Company Brain**: it reads who decided what, who owns it and what it depends on from a company's documents, answers questions with sources, and checks every sentence of the answer.

It runs offline on an ordinary computer. No paid API is needed. With a free open model on the same machine, no company text leaves it.

![Dashboard with the synthetic sample project](docs/screenshots/01-dashboard.png)

*All screenshots show synthetic data. The company, questions and answers are fictional; the evaluator calculated the scores.*

## Features

| Module | What it does |
|---|---|
| Dashboard | Pass rate, quality trend, risk distribution and comparison, filtered by project, response set, outcome and date |
| Company Brain | Links people, decisions and projects, each with the sentence it came from. Answers questions with sources and marks what a newer decision replaced |
| Evaluation lab | Scores one response on up to 10 metrics, with the evidence behind each score |
| Knowledge base | Reads PDF, Word, text and Markdown files, shows what a question retrieves, and scores answers against it |
| Playground | Chats with a configured model. Shows real responses only, or the real error |
| Model comparison | Sends identical test cases to several models and scores every answer the same way |
| Risk analysis | Lists unsupported or contradicted claims, leaked secrets, personal data and forbidden agent actions |
| Human review | Approve, reject or send back results, and confirm or dismiss each warning. Medical, legal and financial answers wait here before they can count as passed |
| Runs and reports | PDF and CSV, with the method and limitations included |
| Audit log | Who did what and when. The database refuses edits and deletions |

There is also a [JSON API](API_DOCUMENTATION.md) for your own scripts, and an [MCP endpoint](API_DOCUMENTATION.md#connect-an-ai-agent-mcp) so that Claude Code, Cursor and other AI agents can use the Company Brain.

## Quick start

You need Python 3.11 and about 1 GB of disk space. These commands are for Windows PowerShell; on macOS or Linux use `.venv/bin/python` instead.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m sentinel download-models
.venv\Scripts\python -m sentinel serve
```

Open <http://127.0.0.1:8000>, choose **Create account**, then **Add sample data** on the dashboard. The first account is the administrator.

`download-models` fetches about 220 MB once. After that the app needs no internet connection.

## The demo

**Try it live:** [mohammadadnan652.github.io/sentinel-ai/demo](https://mohammadadnan652.github.io/sentinel-ai/demo/) is a read-only copy of the demo with the sample project evaluated by the real evaluator. It needs no account, and it is rebuilt by [a GitHub workflow](.github/workflows/demo-site.yml) on every change. See [Public demo](DEPLOYMENT.md#public-read-only-demo).

**Add sample data** (or the `seed-demo` command) adds a fictional smart-home shop with four policy documents and 12 customer questions. Each question has two scripted answers: a flawed first version and a corrected one. They cover a correct answer, wrong facts, invented claims, a retrieval failure, an irrelevant answer, a missing answer, a self-contradiction, leaked personal data, a wrong format and an agent that issues a refund it must not issue.

The evaluator scores both versions when you add it: 1 of 12 flawed answers pass and 11 of 12 corrected ones do. The answers were written to show the checks at work, so this is **not** a measured improvement of any AI system. The [demo guide](CLIENT_DEMO_GUIDE.md) has a five-minute walkthrough.

## Company Brain

![Company Brain with a made-up company](docs/screenshots/28-company-brain.png)

Open **Company Brain** and choose **Add the example company**. The map works without a model. To ask questions, set up a model: `.env.example` shows how to use a free one on your own computer.

A model proposes the connections, and code keeps only those whose quote and names are really in the text. It was tested with two free 4B-class models on two other made-up companies. Right answers, by Claude's reading:

| Sources given to the model | Round 1, easy (76 answers) | Round 2, harder (56 answers) |
|---|---|---|
| 4 passages from ordinary search | 89% | 70% |
| Connections and 4 passages | 93% | 84% |
| 10 passages from ordinary search | 95% | 91% |

**Connections helped in the harder test, but simply giving the model more passages helped more.** The checker still holds back about one right answer in four, and an answer marked "supported" can leave out what was asked. The tests were written with AI help and checked by no person. Read the results and limits of [round 1](benchmarks/company_brain/RESULTS.md) and [round 2](benchmarks/company_brain/round2/RESULTS.md) before relying on it.

## How scoring works

Every score names its method:

- **Rule-based:** format, word counts, required words, agent tool calls, patterns of secrets and personal data.
- **Semantic:** three small open models on your CPU judge relevance and whether each claim follows from the source.
- **LLM judge (optional):** a model you configure grades against a written rubric.
- **Human review:** a person's decision, stored separately from the scores.

A response passes when its weighted average reaches 0.70, no answer metric is below 0.50 (0.30 for answer relevance) and there is no high-severity flag. A medical, legal or financial answer, or one with an open safety warning, shows **Needs review** instead until a person approves it. If a check could not run, or there was nothing to check the answer against, there is no verdict.

On 42 test claims written for this project and not used for tuning, the offline evaluator caught all 28 unsupported or contradicted claims and raised 2 false alarms. In the latest test of whole answers, on new cases locked before the change, 13 of 508 wrong ones passed and 86 of 444 correct ones (19.4%) were wrongly held or failed. The version before held back 133 (30.0%), so round 3 cut that by a third, but it still misses the 10% limit set beforehand ([round 3](benchmarks/platform/RESULTS_3.md), [round 2](benchmarks/platform/RESULTS_2.md)). AI helped write both sets, and no expert has checked them. **A score measures agreement with the sources you provide. It does not prove that a statement is true.** Formulas, benchmark and limits are in [EVALUATION_METHODOLOGY.md](EVALUATION_METHODOLOGY.md).

## Architecture

![Architecture diagram](docs/architecture.svg)

Python 3.11, FastAPI, Jinja2, SQLAlchemy, Alembic, SQLite, ONNX Runtime and ReportLab. The interface is server-rendered HTML with one stylesheet and two small scripts. Details are in [ARCHITECTURE.md](ARCHITECTURE.md).

## Configuration

Copy `.env.example` to `.env`. Every setting is optional. To generate answers or use an LLM judge, add a key for OpenAI or Anthropic, or the address of an OpenAI-compatible server. Keys are read from the environment only, and are never stored in the database or shown. The same file holds the email settings that turn on "Forgot password?" ([details](DEPLOYMENT.md#password-reset-emails)).

## Tests

```powershell
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest tests -q
.venv\Scripts\python -m sentinel benchmark
```

The suite has 513 tests. 510 pass, and 3 are expected failures that record [one unsolved example](FAILED_EXAMPLE_INVESTIGATION.md). They cover scoring, uploads, the database, permissions, security, accounts and password resets, complete workflows, the high-stakes safeguard, the faults found in the [final audit](FINAL_QA_AUDIT.md) and four journeys in a real browser. Provider tests use a local stand-in server. Live calls were verified on 22 December 2026 with two open models through the OpenAI-compatible connection. **No live OpenAI or Anthropic call has been verified yet.** The run of 12 December 2026 after the scoring change covered 93% of the code. An earlier run is described in [FINAL_ENGINEERING_REPORT.md](FINAL_ENGINEERING_REPORT.md).

## Security

Argon2 password hashing, hashed session, reset and API tokens, CSRF protection, four roles, per-project access, upload checks in a separate process and a strict content security policy. See [SECURITY.md](SECURITY.md) for what is covered and what is not.

## Limitations

- Built for one server and a small team. It is a working portfolio project, not a certified production system.
- Correct answers are blocked too often: 19.4% in the latest test, and all 16 long ones, mostly because the language model reads some paraphrases as contradictions.
- The local models read English. They miss some paraphrases and arithmetic.
- Harmful advice, bias and toxicity are not detected by the offline checks. Dangerous advice can score 1.00 if the source agrees with it. See [the investigation](FAILED_EXAMPLE_INVESTIGATION.md). A second detector for advice against medical help flagged no safe answer but only 6 of 20 harmful ones on a locked set, so it was not added ([round 2](benchmarks/harmful_advice_round2.md)).
- The offline safety checks do not reliably detect harmful medical advice. High-stakes outputs require independent human or qualified specialist review. The app marks these topics and holds the answer, but it can miss a topic. Measured results are in the [release report](RELEASE_READINESS_REPORT.md).
- The Company Brain knows only what the documents say in plain words. It can miss connections, and one name written in two ways counts as two things.
- Agent tests check a recorded trace. SENTINEL AI does not run agents.
- The Docker image builds and starts in GitHub's automatic checks, but has not been used for real work.

## Documentation

[Architecture](ARCHITECTURE.md) · [Methodology](EVALUATION_METHODOLOGY.md) · [API](API_DOCUMENTATION.md) · [Security](SECURITY.md) · [Deployment](DEPLOYMENT.md) · [Demo guide](CLIENT_DEMO_GUIDE.md) · [High-stakes review](HIGH_STAKES_SAFETY_REVIEW.md) · [Release readiness](RELEASE_READINESS_REPORT.md) · [Evidence index](EVIDENCE_INDEX.md) · [Roadmap](ROADMAP.md) · [Engineering report](FINAL_ENGINEERING_REPORT.md) · [Interface report](UI_UX_VERIFICATION_REPORT.md)

## Who made this

Mohammad Adnan, project lead and AI evaluation engineer. Claude Code was used as an AI-assisted development tool. The [case study](https://mohammadadnan652.github.io/sentinel-ai/) describes the project.

## License

[MIT](LICENSE), copyright 2026 Mohammad Adnan. The models are downloaded separately from Hugging Face. The original BGE model is published under MIT, and the two cross-encoder models under Apache 2.0.
