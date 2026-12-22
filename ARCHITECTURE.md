# Architecture

By Mohammad Adnan

![Architecture diagram](docs/architecture.svg)

## Overview

SENTINEL AI is one Python process with an SQLite database. That is a deliberate choice: the target is one team on one server, and a single process needs no message broker, cache or frontend build.

| Package | Responsibility |
|---|---|
| `sentinel/web` | Pages, JSON API, sign-in, CSRF, security headers, templates |
| `sentinel/services` | Business rules and permissions: projects, documents, runs, reviews, reports, audit |
| `sentinel/engine` | Scoring. Knows nothing about the web or the database, so it can be tested and benchmarked alone |
| `sentinel/providers` | OpenAI, Anthropic and OpenAI-compatible clients behind one interface |
| `sentinel/ingest` | Upload checks and text extraction |
| `sentinel/db` | Models, sessions and migrations |

Dependencies point one way: web → services → engine, providers, ingest and database. Pages and the API call the same services, so a permission rule cannot exist in one and be missing in the other.

## How a run works

![Data flow diagram](docs/data-flow.svg)

1. A page or API call validates the input and stores a run with its configuration and the IDs of the local models.
2. The request returns at once. A pool of two threads picks the run up.
3. If a model should write the answer, the provider client calls it and stores the response, latency and token counts. A failed call is stored as an error, not as a low score.
4. The engine calculates each metric. The scores, evidence and risk flags are saved one response at a time, so progress is visible.
5. Each stored answer is checked for a high-stakes topic and open safety warnings. If it needs a person, it is marked as held. The score and reasons are not changed.
6. The run page polls for progress and reloads when the run ends.

If the server stops during a run, the next start marks that run as failed instead of leaving it "running" forever.

## How the Company Brain works

1. A model reads a document and lists the connections it states, such as "Decision D-12, approved by, Priya Raman", each with a quote.
2. Code, not the model, decides what is kept. The passage must hold the quote word for word and name both ends. Everything else is dropped.
3. A question starts from the names in it and follows up to three connections. The answer model gets up to 30 connections and the four closest passages, all numbered. Anything a newer decision replaced is marked as outdated.
4. Every sentence of the answer is checked against the sources it names, by the local models. A sentence that joins several facts is also split and checked fact by fact. If a fact is only in a source that the answer did not name, the page says so. A sentence with a name that no source holds is not accepted. A sentence with no source, a source that does not exist or only an outdated source is never "supported".

The connections are rows in SQLite, not a graph database. That is enough for one team, and a step is one pass over the list. The [benchmark](benchmarks/company_brain/RESULTS.md) compares this with ordinary search.

## Data model

| Tables | Purpose |
|---|---|
| `users`, `sessions`, `api_tokens`, `password_resets` | Accounts. Only hashes of passwords and tokens are stored |
| `projects`, `project_members` | The boundary for access to data |
| `documents`, `chunks` | Extracted text, passages and their embeddings |
| `facts` | Connections between names, each with its quote, passage and document |
| `test_cases` | Saved questions, references, rules and expected tools |
| `runs`, `results`, `metric_scores`, `risk_flags` | Evaluations, with method and evidence for every score |
| `reviews`, `audit_events` | Human decisions and activity. Database triggers refuse updates and deletions |
| `conversations`, `messages` | Playground history |

Alembic creates and upgrades the schema at startup. A test checks that migrations and models describe the same schema.

## Main decisions

| Decision | Reason | Cost |
|---|---|---|
| Small local models by default | Works offline, free, repeatable, data stays on the machine | Less capable than a large LLM judge |
| Three specialised models, not one score | Relevance, support and contradiction are different questions | 220 MB of models |
| Retrieval scored apart from the answer | A wrong answer can come from bad retrieval or from a bad model, and the fix differs | Two numbers to explain |
| SQLite | Nothing to administer, easy backup | One server. Another database is untested |
| Exact vector search in NumPy | Correct, simple and fast enough for small document sets | Slows down with many thousands of passages |
| Server-rendered pages | Small, accessible, works with a strict security policy | Fewer live updates |
| Extraction in a separate process | A malformed file cannot crash the server | A short delay per upload |
| The review hold is stored apart from the score | A high score cannot hide an open safety question, and the original result is kept | Two things to explain |
| No automatic fallback to another model | An evaluation must test the model it names | A refused or failed request is shown as such |

## Technical challenges

**Evaluation was about 13 times too slow.** One answer took 8.6 seconds. The three ONNX sessions each kept idle threads spinning and starved one another. Turning spinning off brought the same answer to 0.66 seconds, with identical benchmark results.

**Contradiction detection raised false alarms.** Language inference models often call unrelated text "contradictory". The fix: search widely for support, but accept a contradiction only from the single most similar sentence, at 0.99 confidence. It misses more contradictions, but most of those are still reported as unsupported.

**Good averages hid real failures.** An answer in the wrong format passed because its other scores were high. Now any answer metric below 0.50 fails the response.

**"I don't know" looked like a bad answer.** An honest refusal makes no claims, so claim checks do not apply to it. If the reference also says there is no answer, the refusal is scored as complete.

**Logs recorded search text.** The web server's access log printed full addresses, including what people searched for. It is now off, and the app logs paths only.

## Limits

- Rate limits and the run queue live in memory, so run one process only.
- A run holds at most 60 responses. Uploads are limited to 10 MB by default.
- There is no single sign-on or multi-region setup. Email is used only for password resets.
