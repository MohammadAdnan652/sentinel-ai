"""Conversations with a configured model. Failed calls are kept and shown as failures."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session as Db

from sentinel.db.models import Conversation, Message, Result, Role, Run, User
from sentinel.db.session import session_scope
from sentinel.errors import Invalid, NotFound
from sentinel.providers.base import ProviderError, Turn
from sentinel.providers.registry import estimate_cost, get_provider, parse_target
from sentinel.security import require
from sentinel.services import audit, projects

MAX_MESSAGE = 20_000
MAX_MESSAGES = 100


def start(
    db: Db, user: User, project_id: str, target: str, system_prompt: str, title: str
) -> Conversation:
    require(user, Role.EVALUATOR)
    project = projects.get(db, user, project_id)
    if project.is_sample:
        raise Invalid("The sample project holds synthetic data only. Choose another project.")
    try:
        provider, model = parse_target(target)
    except ValueError as exc:
        raise Invalid(str(exc)) from None
    if len(system_prompt) > 8_000:
        raise Invalid("The system prompt is longer than 8,000 characters.")
    conversation = Conversation(
        project_id=project.id,
        user_id=user.id,
        title=" ".join(title.split())[:80] or "New conversation",
        provider=provider,
        model=model,
        system_prompt=system_prompt.strip(),
    )
    db.add(conversation)
    db.flush()
    audit.record(
        db,
        user,
        "conversation.started",
        entity="conversation",
        entity_id=conversation.id,
        project_id=project.id,
        model=target,
    )
    return conversation


def evaluations(db: Db, conversation: Conversation) -> dict[int, Result]:
    """The latest stored evaluation of each answer, by message position. Nothing is computed."""
    found: dict[int, Result] = {}
    messages = conversation.messages
    for question, answer in zip(messages, messages[1:], strict=False):
        if answer.role != "assistant" or answer.error:
            continue
        query = (
            select(Result)
            .join(Run)
            .where(
                Run.project_id == conversation.project_id,
                Result.provider == conversation.provider,
                Result.model == conversation.model,
                Result.prompt == question.content.strip(),
                Result.response == answer.content.strip(),
            )
            .order_by(Run.created_at.desc())
        )
        if result := db.scalars(query).first():
            found[answer.ordinal] = result
    return found


def get(db: Db, user: User, conversation_id: str) -> Conversation:
    """Conversations are private to the person who started them."""
    query = select(Conversation).where(
        Conversation.id == conversation_id,
        Conversation.user_id == user.id,
        Conversation.project_id.in_(projects.visible_ids(user)),
    )
    if conversation := db.scalar(query):
        return conversation
    raise NotFound("Conversation not found.")


def recent(db: Db, user: User) -> list[Conversation]:
    query = select(Conversation).where(
        Conversation.user_id == user.id, Conversation.project_id.in_(projects.visible_ids(user))
    )
    return list(db.scalars(query.order_by(Conversation.created_at.desc()).limit(20)))


def validate_message(text: str) -> str:
    text = text.strip()
    if not 1 <= len(text) <= MAX_MESSAGE:
        raise Invalid(f"Enter a message of up to {MAX_MESSAGE:,} characters.")
    return text


def send(user: User, conversation_id: str, text: str) -> None:
    """Call the model with no transaction open, then save the question and the outcome."""
    require(user, Role.EVALUATOR)
    text = validate_message(text)
    with session_scope() as db:
        conversation = get(db, user, conversation_id)
        history = conversation.messages
        if len(history) >= MAX_MESSAGES:
            raise Invalid("This conversation is full. Start a new one.")
        # Exchanges that failed are left out of the history sent to the model.
        turns: list[Turn] = []
        for question, answer in zip(history[::2], history[1::2], strict=False):
            if not answer.error:
                turns += [Turn("user", question.content), Turn("assistant", answer.content)]
        turns.append(Turn("user", text))
        ordinal = len(history)
        provider, model = conversation.provider, conversation.model
        system = conversation.system_prompt
    reply = Message(conversation_id=conversation_id, ordinal=ordinal + 1, role="assistant")
    try:
        done = get_provider(provider).complete(model=model, turns=turns, system=system)
    except ProviderError as exc:
        reply.error = str(exc)
    else:
        reply.content, reply.finish_reason = done.text, done.finish_reason
        reply.latency_ms = done.latency_ms
        reply.input_tokens, reply.output_tokens = done.input_tokens, done.output_tokens
        reply.cost_usd = estimate_cost(provider, model, done)
    with session_scope() as db:
        db.add(Message(conversation_id=conversation_id, ordinal=ordinal, role="user", content=text))
        db.add(reply)
