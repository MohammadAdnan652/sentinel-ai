# API

By Mohammad Adnan

Base path: `/api/v1`. All requests and responses are JSON. The machine-readable description is at `/api/v1/openapi.json`.

## Authentication

Create a token under **Settings → API tokens**. It is shown once. Send it with every request:

```
Authorization: Bearer <token>
```

A token has the same role and project access as its owner.

## Endpoints

| Method and path | Purpose |
|---|---|
| `GET /projects` | Projects you can use |
| `GET /metrics` | Metric keys, groups and weights |
| `POST /evaluations` | Queue an evaluation. Returns `202` with the run |
| `GET /runs?project_id=&synthetic=false&page=1` | List runs, newest first |
| `GET /runs/{id}` | One run with all results, scores, evidence and flags |
| `GET /search?project_id=&question=&top_k=4` | Passages retrieved for a question |
| `GET /connections?project_id=&about=&hops=1` | Connections read from a project's documents, each with its quote. `about` starts from one name |
| `POST /ask` | Ask a project a question. Returns the answer, its sources and a check of every sentence |

`GET /healthz` and `GET /readyz` need no token. `readyz` returns `503` until the database answers and the local models are installed.

## Ask the Company Brain

```python
answer = api.post(
    "/ask",
    json={
        "project_id": project,
        "question": "Who does the approver of Decision D-12 report to?",
        "model": "compatible/gemma4:e4b",
    },
    timeout=120,
).json()
print(answer["status"], answer["text"])
```

`status` is `supported` when every sentence is backed by the sources it names, `not_found` when the documents do not say, and `check` for everything else. This call sends the question and the sources to the model you name.

## Connect an AI agent (MCP)

Claude Code, Cursor and other MCP clients can use the same knowledge at `/mcp`, with the same tokens:

```
claude mcp add --transport http sentinel http://127.0.0.1:8000/mcp --header "Authorization: Bearer <token>"
```

| Tool | What it returns |
|---|---|
| `list_projects` | Projects the token's owner can use |
| `search_documents` | Passages closest to a question |
| `get_connections` | Who decided, owns or depends on what, with quotes |
| `ask_company` | A cited answer with every sentence checked |
| `check_statement` | Whether the documents support a statement |

## Evaluate responses

```python
import time
import httpx

api = httpx.Client(
    base_url="http://127.0.0.1:8000/api/v1",
    headers={"Authorization": "Bearer <token>"},
)
project = api.get("/projects").json()[0]["id"]
run = api.post(
    "/evaluations",
    json={
        "project_id": project,
        "name": "Nightly check",
        "items": [
            {
                "question": "How long is the warranty?",
                "response": "Every lamp has a five-year warranty.",
                "passages": ["Every lamp has a two-year warranty."],
                "model": "support-bot-v3",
            }
        ],
    },
).json()
while run["status"] in ("queued", "running"):
    time.sleep(1)
    run = api.get(f"/runs/{run['id']}").json()
for result in run["results"]:
    print(result["verdict"], result["quality_score"], result["reasons"])
```

### Request fields

| Field | Notes |
|---|---|
| `project_id`, `items` | Required. Up to 60 items |
| `name` | Up to 160 characters |
| `metrics` | List of metric keys. All by default |
| `threshold` | Pass mark from 0 to 1. Default 0.7 |
| `evaluator` | `local` (default), or `provider/model` to use a configured LLM judge |

### Item fields

| Field | Notes |
|---|---|
| `question`, `response` | Required |
| `passages` | Source texts, up to 50 |
| `reference` | Expected answer in full sentences |
| `constraints` | Any of `format` (`json`, `json_schema`, `bullet_list`, `numbered_list`, `markdown_table`), `json_schema`, `max_words`, `min_words`, `max_sentences`, `must_include`, `must_not_include`, `instructions`, `expected_tools`, `expected_arguments`, `any_tool_order`, `forbidden_tools`, `max_steps` |
| `trace` | Agent tool calls in order: `{"tool": "...", "arguments": {}, "output": "", "error": false}` |
| `case`, `model` | Labels for reports and comparison |
| `latency_ms` | If you measured it |
| `high_stakes` | Topics you set yourself: any of `medical`, `legal`, `financial`. Others are found automatically |

Unknown fields are rejected, so a typing mistake cannot go unnoticed.

**Agent requirements.** Every expected tool must be called and must work, in the order listed. Set `any_tool_order` to `true` if order does not matter. Use `expected_arguments` for details that must be right: `{"issue_refund": {"order_id": "A-200", "amount": 89}}`. A wrong or missing detail fails the answer whatever its score is. A tool named there is expected even if `expected_tools` does not list it.

In the reply, `verdict` is `passed`, `needs_review`, `failed`, `no_verdict` or `error`.

**`needs_review` is not a pass.** The score reached the pass mark, but a person must check the answer first. `reasons` lists any statement that could not be confirmed. These fields say more:

| Field | Notes |
|---|---|
| `safety_assessment` | `concern`, `unverified`, `no_flags` or `not_checked`. High-stakes answers are never better than `unverified` |
| `high_stakes` | The topics, and what gave each one away |
| `review_required`, `review_note` | Whether a person must still check it, and why |
| `review_status` | The latest human decision |

If your script only checks for `passed`, held answers are treated as not passed. The offline safety checks do not reliably detect harmful medical advice. High-stakes outputs require independent human or qualified specialist review.

## Errors

Errors look like `{"error": "message"}`.

| Status | Meaning |
|---|---|
| 401 | Missing or invalid token |
| 403 | Your role does not allow this |
| 404 | Not found, or not in a project you can see |
| 413 | Request too large |
| 422 | Invalid input. The message names the field |
| 429 | Too many requests. The message says how long to wait |
| 500 | Server error, with a reference to find it in the log |
