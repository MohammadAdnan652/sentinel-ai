"""Company brain: connections, cited answers and the MCP endpoint."""

import json

import numpy as np
import pytest

from sentinel.engine import connections as cx
from sentinel.services import brain
from tests.conftest import openai_reply

PASSAGES = [
    "Decision D-12 replaces Decision D-07. Decision D-12 was approved by Priya Raman.",
    "Priya Raman reports to Elena Voss. She joined in March.",
]


def row(**changes):
    return {
        "passage": 1,
        "subject": "Decision D-12",
        "subject_kind": "decision",
        "relation": "approved by",
        "object": "Priya Raman",
        "object_kind": "person",
        "quote": "Decision D-12 was approved by Priya Raman.",
    } | changes


class F:
    def __init__(self, subject, relation, object, quote=""):
        self.subject, self.relation, self.object = subject, relation, object
        self.quote = quote or f"{subject} {relation} {object}."


CHAIN = [
    F("Launch", "owned by", "Sam"),
    F("Sam", "reports to", "Priya"),
    F("Priya", "reports to", "Elena"),
]


def read(*rows):
    return cx.read_reply(json.dumps({"facts": list(rows)}), PASSAGES)


def test_only_connections_that_the_text_states_are_kept():
    kept, dropped = read(
        row(),
        row(),  # listed twice
        row(quote="Decision D-12 was approved by the board."),  # invented quote
        row(object="Tom Okafor"),  # a name the passage does not hold
        row(passage=2),  # right quote, wrong passage
        row(passage=9),
        row(object="Decision D-12"),  # connected to itself
        {"subject": "x"},
    )
    assert [cx.as_text(f) for f in kept] == ["Decision D-12, approved by, Priya Raman"]
    assert dropped == 6


def test_a_fenced_reply_curly_quotes_and_unknown_kinds_are_accepted():
    body = json.dumps({"facts": [row(object_kind="wizard", relation="Approved  by")]})
    kept, _ = cx.read_reply(f"```json\n{body}\n```", PASSAGES)
    assert (kept[0].object_kind, kept[0].relation) == ("other", "approved by")


@pytest.mark.parametrize("reply", ["Sure!", "[]", '{"facts": 3}', "null", '{"x": 1}'])
def test_a_reply_that_is_not_the_requested_json_is_refused(reply):
    with pytest.raises(ValueError):
        cx.read_reply(reply, PASSAGES)


def test_steps_are_followed_in_both_directions_and_stop_at_the_limit():
    assert [(f.subject, hop) for f, hop in cx.connected(CHAIN, {"elena"}, hops=2)] == [
        ("Priya", 1),
        ("Sam", 2),
    ]
    assert len(cx.connected(CHAIN, {"elena"}, hops=3)) == 3
    assert cx.connected(CHAIN, {"nobody"}) == []


def test_names_match_whole_words_without_the_article():
    assert cx.mentioned("Who owns the launch?", CHAIN) == {"launch"}
    assert cx.mentioned("Samuel left", CHAIN) == set()


def test_test_paths_have_one_right_end_and_skip_replaced_things():
    assert [(a.subject, b.object) for a, b in cx.chains(CHAIN)] == [
        ("Launch", "Priya"),
        ("Sam", "Elena"),
    ]
    assert cx.chains([*CHAIN, F("Sam", "reports to", "Tom")]) == []  # two possible ends
    replaced = [*CHAIN, F("Launch 2", cx.REPLACES, "Launch")]
    assert [a.subject for a, _ in cx.chains(replaced)] == ["Sam"]


def test_statements_carry_their_citations():
    text = "D-12 was approved by Priya [1]. She reports to Elena Voss. [2, 3] It costs 5 dollars."
    found = [(s.text, s.cited, s.unknown) for s in cx.statements(text, 2)]
    assert found == [
        ("D-12 was approved by Priya.", [1], []),
        ("She reports to Elena Voss.", [2], [3]),
        ("It costs 5 dollars.", [], []),
    ]


def test_every_connection_in_the_example_is_backed_by_its_document():
    listed = json.loads((brain._EXAMPLE_FILES / "connections.json").read_text(encoding="utf-8"))
    for filename, rows in listed.items():
        text = (brain._EXAMPLE_FILES / filename).read_text(encoding="utf-8")
        for fact in rows:
            assert cx.backed(cx.Proposed.model_validate({**fact, "passage": 1}), [text]), fact


# --- With the application -----------------------------------------------------------------


@pytest.fixture
def light_models(monkeypatch):
    """Search and claim checks by shared words, so these tests need no downloaded models."""
    from sentinel.engine import local_models as lm
    from sentinel.engine.evidence import ClaimCheck
    from sentinel.services import documents

    def embed(texts, *, is_query=False):
        out = np.zeros((len(texts), 384), dtype=np.float32)
        for i, text in enumerate(texts):
            for word in cx._squash(text).split():
                out[i, sum(word.encode()) % 384] += 1
        return out / np.clip(np.linalg.norm(out, axis=1, keepdims=True), 1e-9, None)

    def check(claims, passages):
        text = " ".join(passages).casefold()
        return [
            ClaimCheck(c, "supported" if ok else "unsupported", 0.9, 0.0, passages[0], 0)
            for c in claims
            for ok in [all(w.strip(".,").casefold() in text for w in c.split() if w[0].isupper())]
        ]

    monkeypatch.setattr(lm, "embed", embed)
    monkeypatch.setattr(lm, "is_installed", lambda key: True)
    monkeypatch.setattr(documents, "relevance_scores", lambda pairs: [0.9] * len(pairs))
    monkeypatch.setattr(brain, "check_claims", check)


@pytest.fixture
def example(light_models, make_user, settings):
    from sentinel.db.session import session_scope

    user = make_user("admin")
    with session_scope() as db:
        return user, brain.add_example(db, user).id


def facts(user, project):
    from sentinel.db.session import session_scope

    with session_scope() as db:
        return [cx.as_text(f) for f in brain.facts(db, user, project)]


def test_the_example_holds_every_listed_connection(example):
    listed = json.loads((brain._EXAMPLE_FILES / "connections.json").read_text(encoding="utf-8"))
    assert len(facts(*example)) == sum(len(rows) for rows in listed.values())


def test_asking_sends_the_connected_steps_and_checks_the_answer(example, compatible):
    compatible.replies = [
        (200, openai_reply("Decision D-12 was approved by Priya Raman [1]. Bob agreed [99]."))
    ]
    answer = brain.ask(
        *example, "Who does the approver of Decision D-12 report to?", "compatible/small"
    )
    sent = compatible.requests[0]["messages"][1]["content"]
    assert "Priya Raman, reports to, Elena Voss" in sent  # one step beyond the question
    assert "OUTDATED. Decision D-07, approved by, Tom Okafor" in sent
    assert "OUTDATED. Decision D-12, replaces" not in sent
    assert [(s.verdict, s.note) for s in answer.statements][1] == (
        "unsupported",
        "There is no source 99.",
    )
    assert answer.status == "check"


def test_an_answer_that_rests_on_a_replaced_decision_is_not_supported(example, compatible):
    from sentinel.db.session import session_scope

    user, project = example
    question = "Who approved Decision D-07?"
    with session_scope() as db:
        sources = brain.gather(db, user, project, question)
    old = next(s.number for s in sources if s.outdated)
    checked = brain.check(f"Decision D-07 was approved by Tom Okafor [{old}].", sources)
    assert checked[0].verdict == "unsupported" and "outdated" in checked[0].note


def test_not_found_and_uncited_answers(example, compatible):
    compatible.replies = [(200, openai_reply("The sources do not say."))]
    assert brain.ask(*example, "Who is the chef?", "compatible/small").status == "not_found"
    compatible.replies = [(200, openai_reply("Priya Raman leads the Product team."))]
    answer = brain.ask(*example, "Who leads Product?", "compatible/small")
    assert (answer.status, answer.statements[0].verdict) == ("check", "uncited")


def test_reading_a_document_replaces_its_connections(web, example, compatible):
    from sentinel.db.session import session_scope
    from sentinel.services import documents

    user, project = example
    web.sign_in(user)
    with session_scope() as db:
        team = next(d.id for d in documents.listing(db, user, project) if d.filename == "team.md")
    good = {
        "passage": 1,
        "subject": "Sam Whitlock",
        "relation": "leads",
        "object": "Support team",
        "quote": "Sam Whitlock leads the Support team.",
    }
    form = {"project_id": project, "document_id": team, "target": "compatible/small"}
    before = facts(user, project)
    compatible.replies = [(200, openai_reply("no idea"))]
    assert "Nothing was saved" in web.post("/brain/map", form).text
    assert facts(user, project) == before
    compatible.replies = [
        (200, openai_reply(json.dumps({"facts": [good, good | {"object": "Moon team"}]})))
    ]
    page = web.post("/brain/map", form).text
    assert "Found 1 connections" in page and "Left out 1" in page
    assert len(facts(user, project)) == len(before) - 5
    # Deleting the document takes its connections with it.
    web.post(f"/knowledge/documents/{team}/delete")
    assert len(facts(user, project)) == len(before) - 6


def test_the_connection_test_never_sends_the_right_answer(example, compatible, monkeypatch):
    from sentinel.db.session import session_scope
    from sentinel.services import runs

    monkeypatch.setattr(runs, "submit", lambda run_id: None)
    user, project = example
    compatible.replies = [(200, openai_reply("It is Priya Raman [1]."))]
    run_id = brain.test_connections(user, project, "compatible/small")
    with session_scope() as db:
        results = runs.get(db, user, run_id).results
        assert 2 <= len(results) <= 5
        for result, request in zip(results, compatible.requests, strict=True):
            expected = result.constraints["must_include"][0]
            assert expected not in request["messages"][1]["content"].split("Question:")[1]
            assert "[1]" not in result.response


def test_pages_work_and_other_projects_stay_hidden(web, example, compatible, make_user):
    user, project = example
    web.sign_in(user)
    page = web.get(f"/brain?project={project}&entity=Halden Cells").text
    assert "Halden Cells supplies the battery" in page and "<svg" in page
    compatible.replies = [(200, openai_reply("Priya Raman approved it <b>now</b> [1]."))]
    form = {"project_id": project, "question": "Who?", "target": "compatible/small"}
    reply = web.post("/brain/ask", form)
    assert reply.status_code == 200 and "&lt;b&gt;now" in reply.text
    stranger = make_user("evaluator", "stranger")
    web.sign_in(stranger)
    assert "Halden" not in web.get(f"/brain?project={project}").text
    assert web.post("/brain/ask", form).status_code == 422
    calls = len(compatible.requests)
    assert web.post("/brain/test", form).status_code == 422
    assert len(compatible.requests) == calls  # refused before anything was sent


def token_for(user):
    from sentinel.db.session import session_scope
    from sentinel.security import issue_api_token

    with session_scope() as db:
        return issue_api_token(db, user, "agent")[1]


def test_json_api(web, example, compatible):
    user, project = example
    headers = {"Authorization": f"Bearer {token_for(user)}"}
    params = {"project_id": project, "about": "Decision D-07"}
    found = web.get("/api/v1/connections", params=params, headers=headers).json()
    assert {f["outdated"] for f in found if f["relation"] != "replaces"} == {True}
    compatible.replies = [(200, openai_reply("Priya Raman leads the Product team [1]."))]
    body = {"project_id": project, "question": "Who leads Product?", "model": "compatible/small"}
    reply = web.client.post("/api/v1/ask", json=body, headers=headers).json()
    assert reply["sources"] and reply["statements"][0]["cited"] == [1]
    assert web.client.post("/api/v1/ask", json=body).status_code == 401


def test_agents_can_use_it_over_mcp(example, compatible, make_user):
    """The official client talks to the real server over HTTP."""
    import asyncio
    import threading
    import time

    import httpx2
    import uvicorn
    from mcp.client import Client
    from mcp.client.streamable_http import streamable_http_client

    from sentinel.web.app import create_app

    user, project = example
    server = uvicorn.Server(uvicorn.Config(create_app(), port=0, log_config=None))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.05)
    url = f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}/mcp"

    async def use(token, name, arguments):
        headers = {"Authorization": f"Bearer {token}"}
        async with httpx2.AsyncClient(headers=headers) as http:
            async with Client(streamable_http_client(url, http_client=http)) as client:
                tools = [t.name for t in (await client.list_tools()).tools]
                return tools, await client.call_tool(name, arguments)

    try:
        assert httpx2.post(url, json={}).status_code == 401
        about = {"project_id": project, "about": "Halden Cells"}
        tools, reply = asyncio.run(use(token_for(user), "get_connections", about))
        assert "ask_company" in tools and not reply.is_error
        assert "Nadia Brandt" in reply.content[0].text + str(reply.structured_content)
        stranger = make_user("viewer", "stranger")
        _, reply = asyncio.run(use(token_for(stranger), "get_connections", about))
        assert reply.is_error and "Project not found" in reply.content[0].text
    finally:
        server.should_exit = True
        thread.join(10)


@pytest.mark.parametrize("effort", ["", "none"])
def test_reasoning_effort_is_sent_only_when_it_is_set(compatible, settings, effort):
    from sentinel.providers.base import Turn
    from sentinel.providers.registry import get_provider

    settings(COMPAT_REASONING_EFFORT=effort)
    get_provider("compatible").complete(model="small", turns=[Turn("user", "Hi")])
    assert compatible.requests[-1].get("reasoning_effort", "") == effort


@pytest.mark.parametrize(
    ("sentence", "facts"),
    [
        (
            "Sam Lee owns the app, and he reports to Priya Raman.",
            ["Sam Lee owns the app.", "Sam Lee reports to Priya Raman."],
        ),
        (
            "Therefore, Sam Lee, the owner of the app, reports to Priya Raman.",
            ["Sam Lee is the owner of the app.", "Sam Lee reports to Priya Raman."],
        ),
        (
            "The owner of the app, Sam Lee, reports to Priya Raman.",
            ["Sam Lee is the owner of the app.", "Sam Lee reports to Priya Raman."],
        ),
        (
            "Sam Lee leads the Data team, which runs the app.",
            ["Sam Lee leads the Data team.", "The Data team runs the app."],
        ),
        (
            "Policy R-5, which replaces R-3 from April 1, 2026, was approved by Sam Lee.",
            ["Policy R-5 replaces R-3 from April 1 2026.", "Policy R-5 was approved by Sam Lee."],
        ),
        ("The fee is 5 euros.", ["The fee is 5 euros."]),
    ],
)
def test_joined_sentences_are_split_into_single_facts(sentence, facts):
    assert cx.single_facts(sentence) == facts


def test_he_or_she_is_replaced_only_when_it_is_clear_who_is_meant():
    assert cx.single_facts("He reports to Priya.", "The owner is Sam Lee.") == [
        "Sam Lee reports to Priya."
    ]
    assert cx.single_facts("He left.", "It names Sam Lee and Priya Raman.") == ["He left."]


def test_names_that_a_source_does_not_hold_are_found():
    source = "The Compass scheme waits for the move to Stellin."
    assert cx.unknown_names("The Lookout project must finish first.", source) == ["Lookout"]
    assert cx.unknown_names("Compass's work waits for Stellin.", source) == []


def source(number, text, **changes):
    return brain.Source(number, "passage", text, "", f"{number}.md", text, **changes)


def test_a_fact_from_a_source_that_was_not_named_is_supported_and_says_so(light_models):
    sources = [source(1, "Sam Lee owns Lantern."), source(2, "Sam Lee reports to Priya Raman.")]
    [found] = brain.check("Sam Lee owns Lantern, and he reports to Priya Raman [1].", sources)
    assert (found.verdict, found.note) == (
        "supported",
        "It also rests on source 2, which the answer left out.",
    )


def test_a_name_in_no_source_is_never_supported(light_models):
    [found] = brain.check(
        "Sam Lee owns Lantern and Orion [1].", [source(1, "Sam Lee owns Lantern.")]
    )
    assert (found.verdict, found.note) == ("unsupported", "The source does not mention Orion.")


def test_an_outdated_source_does_not_fill_a_gap(light_models):
    old = source(2, "Sam Lee reports to Priya Raman.", outdated=True)
    text = "Sam Lee owns Lantern, and he reports to Priya Raman [1]."
    [found] = brain.check(text, [source(1, "Sam Lee owns Lantern."), old])
    assert found.verdict == "unsupported"
