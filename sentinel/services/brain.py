"""Company brain: what a project's documents say about who, what and why, and how it connects.

Nothing here leaves the server except the text sent to the model provider that the person picks.
With a model server on the same machine, nothing leaves it at all.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from sqlalchemy import delete, select
from sqlalchemy.orm import Session as Db
from sqlalchemy.orm import joinedload

from sentinel.config import get_settings
from sentinel.db.models import Document, Fact, Project, Role, Run, User
from sentinel.db.session import session_scope
from sentinel.engine import connections as cx
from sentinel.engine import local_models as lm
from sentinel.engine.evidence import check_claims
from sentinel.engine.text import is_abstention
from sentinel.errors import Invalid, NotFound
from sentinel.providers.base import Completion, ProviderError, Turn
from sentinel.providers.registry import estimate_cost, get_provider, parse_target
from sentinel.security import limiter, require
from sentinel.services import audit, documents, projects, runs

BY_HAND = "by hand"
MAX_MAP_CHARS = 40_000
BATCH_CHARS = 8_000
MAX_FACTS = 5_000
EXAMPLE = "Marlow & Finch (fictional example)"
_EXAMPLE_FILES = Path(__file__).parent / "example_company"


def _call(target: str, system: str, prompt: str) -> Completion:
    provider, model = _target(target)
    try:
        return get_provider(provider).complete(
            model=model, system=system, turns=[Turn("user", prompt)]
        )
    except ProviderError as exc:
        raise Invalid(f"The model did not answer. {exc}") from exc


def _target(target: str) -> tuple[str, str]:
    try:
        return parse_target(target)
    except ValueError as exc:
        raise Invalid(str(exc)) from None


# --- Reading connections ------------------------------------------------------------------


@dataclass(frozen=True)
class Mapped:
    filename: str
    project_id: str
    kept: int
    dropped: int


def map_document(user: User, document_id: str, target: str) -> Mapped:
    """Ask a model for the connections in one document, and keep those the text backs up."""
    require(user, Role.EVALUATOR)
    _target(target)
    with session_scope() as db:
        document = documents.get(db, user, document_id)
        chunks = [(c.id, c.text) for c in document.chunks]
    if document.char_count > MAX_MAP_CHARS:
        raise Invalid(
            f"“{document.filename}” is too long to read for connections. "
            f"The limit is {MAX_MAP_CHARS:,} characters. Split it into parts."
        )
    batches: list[list[tuple[str, str]]] = [[]]
    for piece in chunks:
        if batches[-1] and sum(len(t) for _, t in batches[-1]) + len(piece[1]) > BATCH_CHARS:
            batches.append([])
        batches[-1].append(piece)
    # The database is not touched until every reply is in. A failure changes nothing.
    found: dict[tuple[str, str, str], tuple[str, cx.Proposed]] = {}
    dropped = 0
    for batch in batches:
        texts = [text for _, text in batch]
        limiter.hit(f"generate:{user.id}", get_settings().rate_limit_generate)
        reply = _call(target, cx.EXTRACT_SYSTEM, cx.extraction_prompt(texts))
        if reply.truncated:
            raise Invalid("The model's list was cut off at its output limit. Nothing was saved.")
        try:
            facts, lost = cx.read_reply(reply.text, texts)
        except ValueError as exc:
            raise Invalid(f"{exc} Nothing was saved. Try again or choose another model.") from exc
        dropped += lost
        for fact in facts:
            identity = (cx.key(fact.subject), fact.relation, cx.key(fact.object))
            found.setdefault(identity, (batch[fact.passage - 1][0], fact))
    with session_scope() as db:
        document = documents.get(db, user, document_id)  # it may have been deleted meanwhile
        _store(db, document, list(found.values()), target)
        audit.record(
            db, user, "document.mapped", entity="document", entity_id=document.id,
            project_id=document.project_id, model=target, kept=len(found), dropped=dropped,
        )  # fmt: skip
        return Mapped(document.filename, document.project_id, len(found), dropped)


def _store(
    db: Db, document: Document, facts: list[tuple[str, cx.Proposed]], mapped_by: str
) -> None:
    db.execute(delete(Fact).where(Fact.document_id == document.id))
    for chunk_id, fact in facts:
        db.add(
            Fact(
                project_id=document.project_id,
                document_id=document.id,
                chunk_id=chunk_id,
                **fact.model_dump(exclude={"passage"}),
            )
        )
    document.mapped_by = mapped_by


def add_example(db: Db, user: User) -> Project:
    """A made-up company whose connections were written by hand, so no model is needed."""
    if db.scalar(select(Project.id).where(Project.name == EXAMPLE)):
        raise Invalid("The example company already exists.")
    project = projects.create(
        db, user, EXAMPLE, "Every person, decision and number here is invented."
    )
    listed = json.loads((_EXAMPLE_FILES / "connections.json").read_text(encoding="utf-8"))
    for filename, rows in listed.items():
        data = (_EXAMPLE_FILES / filename).read_bytes()
        document = documents.add(db, user, project.id, filename, data)
        db.flush()
        facts = []
        for row in rows:
            for number, chunk in enumerate(document.chunks, 1):
                fact = cx.Proposed.model_validate({**row, "passage": number})
                if cx.backed(fact, [c.text for c in document.chunks]):
                    facts.append((chunk.id, fact))
                    break
        _store(db, document, facts, BY_HAND)
    return project


def remove_fact(db: Db, user: User, fact_id: str) -> Fact:
    require(user, Role.REVIEWER)
    query = select(Fact).where(Fact.id == fact_id, Fact.project_id.in_(projects.visible_ids(user)))
    fact = db.scalar(query)
    if fact is None:
        raise NotFound("Connection not found.")
    audit.record(
        db, user, "connection.removed", entity="connection", entity_id=fact.id,
        project_id=fact.project_id, document=fact.document_id,
    )  # fmt: skip
    db.delete(fact)
    return fact


# --- Looking around -----------------------------------------------------------------------


def facts(db: Db, user: User, project_id: str) -> list[Fact]:
    project = projects.get(db, user, project_id)
    query = (
        select(Fact)
        .options(joinedload(Fact.document), joinedload(Fact.chunk))
        .where(Fact.project_id == project.id)
        .order_by(Fact.created_at, Fact.id)
        .limit(MAX_FACTS)
    )
    return list(db.scalars(query))


@dataclass(frozen=True)
class Entity:
    key: str
    name: str
    kind: str
    links: int
    outdated: bool


def entities(found: list[Fact]) -> list[Entity]:
    """Everything named in the connections, most connected first."""
    old, links = cx.outdated(found), Counter[str]()
    names: dict[str, tuple[str, str]] = {}
    for f in found:
        for name, kind in ((f.subject, f.subject_kind), (f.object, f.object_kind)):
            links[cx.key(name)] += 1
            if names.get(cx.key(name), ("", "other"))[1] == "other":
                names[cx.key(name)] = (name, kind)
    listed = [Entity(k, *names[k], links[k], k in old) for k in names]
    return sorted(listed, key=lambda e: (-e.links, e.name.lower()))


# --- Asking -------------------------------------------------------------------------------


@dataclass(frozen=True)
class Source:
    number: int
    kind: Literal["connection", "passage"]
    text: str
    quote: str
    document: str
    passage: str  # the whole passage, used to check statements
    outdated: bool = False


@dataclass(frozen=True)
class Checked:
    text: str
    cited: list[int]
    verdict: str  # supported | contradicted | unsupported | uncited | not_checked
    note: str = ""


@dataclass(frozen=True)
class Answer:
    question: str
    text: str
    status: str  # supported | check | not_found
    statements: list[Checked]
    sources: list[Source]
    model: str
    latency_ms: int
    input_tokens: int | None
    output_tokens: int | None
    cost_usd: float | None
    truncated: bool = False


@dataclass
class _Gathered:
    sources: list[Source] = field(default_factory=list)

    def add(self, **values: Any) -> None:
        self.sources.append(Source(number=len(self.sources) + 1, **values))


def gather(db: Db, user: User, project_id: str, question: str) -> list[Source]:
    """Connections around the things a question names, then the passages closest in meaning."""
    passages = documents.search(db, user, project_id, question, top_k=4)
    known = facts(db, user, project_id)
    old = cx.outdated(known)
    start = cx.mentioned(question, known)
    if not start:  # nothing is named, so start from what the closest passages talk about
        near = {p.chunk_id for p in passages[:2]}
        start = {cx.key(n) for f in known if f.chunk_id in near for n in (f.subject, f.object)}
    out = _Gathered()
    for fact, _ in cx.connected(known, start, hops=3, limit=30):
        out.add(
            kind="connection",
            text=cx.as_text(fact),
            quote=fact.quote,
            document=fact.document.filename,
            passage=fact.chunk.text,
            outdated=bool({cx.key(fact.subject), cx.key(fact.object)} & old)
            and fact.relation != cx.REPLACES,
        )
    for p in passages:
        name = p.filename + (f", page {p.page}" if p.page else "")
        out.add(kind="passage", text=p.text, quote="", document=name, passage=p.text)
    return out.sources


def _prompt(question: str, sources: list[Source]) -> str:
    lines = []
    for s in sources:
        mark = "OUTDATED. " if s.outdated else ""
        quote = f" (from: “{s.quote}”)" if s.quote else ""
        lines.append(f"[{s.number}] {mark}{s.text}{quote}")
    return f"{cx.fence('sources', chr(10).join(lines))}\n\nQuestion: {question}"


def ask(user: User, project_id: str, question: str, target: str) -> Answer:
    """Answer from the project's own knowledge, then check every sentence against its sources."""
    require(user, Role.EVALUATOR)
    _target(target)
    question = question.strip()
    limiter.hit(f"generate:{user.id}", get_settings().rate_limit_generate)
    with session_scope() as db:
        sources = gather(db, user, project_id, question)
        # The question itself is not logged. It can hold confidential details.
        audit.record(
            db, user, "brain.asked", entity="project", entity_id=project_id,
            project_id=project_id, model=target, sources=len(sources),
        )  # fmt: skip
    done = _call(target, cx.ANSWER_SYSTEM, _prompt(question, sources))
    checked = check(done.text, sources)
    return Answer(
        question=question,
        text=done.text,
        status="check" if done.truncated else status_of(done.text, checked),
        statements=checked,
        sources=sources,
        model=target,
        latency_ms=done.latency_ms,
        input_tokens=done.input_tokens,
        output_tokens=done.output_tokens,
        cost_usd=estimate_cost(*_target(target), done),
        truncated=done.truncated,
    )


def status_of(answer: str, checked: list[Checked]) -> str:
    if is_abstention(cx.without_citations(answer)):
        return "not_found"
    good = bool(checked) and all(c.verdict == "supported" for c in checked)
    return "supported" if good else "check"


def check(answer: str, sources: list[Source]) -> list[Checked]:
    """Compare each statement with the sources it names, then with the others it was given.

    A statement that names no source, or a source that does not exist, is never "supported".
    """
    ready = lm.is_installed("nli") and lm.is_installed("embedder")
    out = []
    before = ""
    for s in cx.statements(answer, len(sources)):
        if s.unknown:
            missing = ", ".join(map(str, s.unknown))
            out.append(Checked(s.text, s.cited, "unsupported", f"There is no source {missing}."))
        elif not s.cited:
            out.append(Checked(s.text, [], "uncited", "It names no source."))
        elif not ready:
            out.append(Checked(s.text, s.cited, "not_checked", "Local models are not installed."))
        else:
            verdict, note = _backed(s.text, before, s.cited, sources)
            out.append(Checked(s.text, s.cited, verdict, note))
        before = s.text
    return out


def _backed(
    statement: str, before: str, cited: list[int], sources: list[Source]
) -> tuple[str, str]:
    """Whether the sources back a statement, as a whole or fact by fact, and a note.

    The named sources come first. If they do not hold a fact, the other sources that the model
    was given are tried, and the note says which one the answer left out.
    """
    named = [sources[n - 1] for n in cited]
    texts = list(dict.fromkeys(n.passage for n in named))
    # Steps are often combined in one sentence, so the texts are also read together.
    joined = " ".join(dict.fromkeys(n.quote or n.passage for n in named))
    together = texts + ([joined] if len(named) > 1 and joined not in texts else [])
    missing = cx.unknown_names(statement, " ".join(texts))
    whole = check_claims([statement], together)[:1]
    if missing or not whole or whole[0].verdict != "supported":
        left_out = _fact_by_fact(cx.single_facts(statement, before), cited, sources)
        if left_out is None:
            if missing:
                return "unsupported", f"The source does not mention {', '.join(missing)}."
            return (whole[0].verdict, whole[0].note) if whole else ("unsupported", "")
        if left_out:
            numbers = ", ".join(map(str, left_out))
            return "supported", f"It also rests on source {numbers}, which the answer left out."
    # A replaced fact is still written in its old document, so the text check would pass.
    if all(n.outdated for n in named):
        return "unsupported", "It rests only on an outdated source."
    return "supported", ""


def _fact_by_fact(facts: list[str], cited: list[int], sources: list[Source]) -> list[int] | None:
    """Sources that were needed but not named, or None when a fact is in no source.

    A source counts only if it holds every name in the fact.
    """
    left_out: list[int] = []
    for fact in facts:
        holds = [s for s in sources if not cx.unknown_names(fact, s.passage)]
        texts = list(dict.fromkeys(s.passage for s in holds if s.number in cited))
        if texts and check_claims([fact], texts)[0].verdict == "supported":
            continue
        for other in holds:
            if other.number in cited or other.outdated or other.passage in texts:
                continue
            texts.append(other.passage)
            if check_claims([fact], [other.passage])[0].verdict == "supported":
                left_out.append(other.number)
                break
        else:
            return None
    return list(dict.fromkeys(left_out))


# --- Testing a model ----------------------------------------------------------------------


def test_connections(user: User, project_id: str, target: str) -> str:
    """Ask a model questions that need two connections, and save its answers as a run.

    The expected end of each path is never sent. The run then checks for it by exact name.
    """
    require(user, Role.EVALUATOR)
    provider, model = _target(target)
    with session_scope() as db:
        tests = cx.chains(facts(db, user, project_id))
        if not tests:
            raise Invalid("There are no two-step paths to test yet. Read more documents first.")
        prepared = [
            (
                chain,
                cx.chain_question(chain),
                gather(db, user, project_id, cx.chain_question(chain)),
            )
            for chain in tests
        ]
    items = []
    for (first, second), question, sources in prepared:
        limiter.hit(f"generate:{user.id}", get_settings().rate_limit_generate)
        done = _call(target, cx.ANSWER_SYSTEM, _prompt(question, sources))
        texts = dict.fromkeys((s.passage, s.document) for s in sources)
        items.append(
            runs.Item(
                prompt=question,
                response=cx.without_citations(done.text),
                passages=[{"text": text, "source": name} for text, name in texts],
                reference=f"{first.quote} {second.quote}",
                constraints={"must_include": [second.object]},
                case_name=f"{first.subject} → {first.object} → {second.object}",
                provider=provider,
                model=model,
                latency_ms=done.latency_ms,
                input_tokens=done.input_tokens,
                output_tokens=done.output_tokens,
                cost_usd=estimate_cost(provider, model, done),
            )
        )
    with session_scope() as db:
        run: Run = runs.create(
            db,
            user,
            project_id,
            name=f"Connection test: {model}"[:160],
            kind="connections",
            items=items,
            config=runs.parse_config({}),
        )
        run_id = run.id
    runs.submit(run_id)
    return run_id
