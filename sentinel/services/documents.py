"""Knowledge base: ingestion and semantic retrieval."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

import numpy as np
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as Db

from sentinel.db.models import Chunk, Document, Role, User
from sentinel.engine import local_models as lm
from sentinel.engine.evidence import relevance_scores
from sentinel.engine.text import chunk
from sentinel.errors import Invalid, NotFound
from sentinel.ingest.extract import extract
from sentinel.security import require
from sentinel.services import audit, projects

MAX_TOP_K = 10


@dataclass(frozen=True)
class Passage:
    chunk_id: str
    document_id: str
    filename: str
    page: int | None
    text: str
    similarity: float  # cosine similarity used for ranking
    relevance: float  # cross-encoder score, shown as a second opinion


def add(db: Db, user: User, project_id: str, filename: str, data: bytes) -> Document:
    require(user, Role.EVALUATOR)
    project = projects.get(db, user, project_id)
    digest = hashlib.sha256(data).hexdigest()
    existing = select(Document).where(Document.project_id == project.id, Document.sha256 == digest)
    if found := db.scalar(existing):
        raise Invalid(f"This file is already in the project as “{found.filename}”.")
    extracted = extract(filename, data)
    pieces = [p for page, text in extracted.pages for p in chunk(text, page=page)]
    if not pieces:
        raise Invalid("No readable sentences were found in this file.")
    vectors = lm.embed([p.text for p in pieces])
    document = Document(
        project_id=project.id,
        filename=extracted.filename,
        kind=extracted.kind,
        sha256=digest,
        size_bytes=len(data),
        char_count=extracted.char_count,
        embedding_model=lm.SPECS["embedder"].label,
        uploaded_by=user.id,
        chunks=[
            Chunk(ordinal=i, page=piece.page, text=piece.text, embedding=vector.tobytes())
            for i, (piece, vector) in enumerate(zip(pieces, vectors, strict=True))
        ],
    )
    db.add(document)
    try:
        db.flush()
    except IntegrityError:  # the same file arrived twice at the same moment
        db.rollback()
        raise Invalid("This file is already in the project.") from None
    audit.record(
        db, user, "document.uploaded", entity="document", entity_id=document.id,
        project_id=project.id, filename=document.filename, size_bytes=len(data),
        chunks=len(pieces),
    )  # fmt: skip
    return document


def get(db: Db, user: User, document_id: str) -> Document:
    query = select(Document).where(
        Document.id == document_id, Document.project_id.in_(projects.visible_ids(user))
    )
    if document := db.scalar(query):
        return document
    raise NotFound("Document not found.")


def listing(db: Db, user: User, project_id: str) -> list[Document]:
    project = projects.get(db, user, project_id)
    query = select(Document).where(Document.project_id == project.id)
    return list(db.scalars(query.order_by(Document.created_at.desc())))


def remove(db: Db, user: User, document_id: str) -> Document:
    require(user, Role.REVIEWER)
    document = get(db, user, document_id)
    audit.record(
        db, user, "document.deleted", entity="document", entity_id=document.id,
        project_id=document.project_id, filename=document.filename,
    )  # fmt: skip
    db.delete(document)
    return document


def search(
    db: Db,
    user: User,
    project_id: str,
    question: str,
    *,
    top_k: int = 4,
    document_ids: list[str] | None = None,
) -> list[Passage]:
    """Exact cosine search over the project's chunks."""
    project = projects.get(db, user, project_id)
    question = question.strip()
    if not 1 <= len(question) <= 4_000:
        raise Invalid("Enter a question of up to 4,000 characters.")
    query = (
        select(Chunk.id, Chunk.embedding)
        .join(Document)
        .where(
            Document.project_id == project.id,
            Document.embedding_model == lm.SPECS["embedder"].label,
        )
        .order_by(Document.created_at, Chunk.ordinal)
    )
    if document_ids:
        query = query.where(Document.id.in_(document_ids))
    rows = db.execute(query).all()
    if not rows:
        raise Invalid("There are no documents to search. Upload one first.")
    matrix = np.frombuffer(b"".join(r.embedding for r in rows), dtype=np.float32)
    scores = matrix.reshape(len(rows), -1) @ lm.embed([question], is_query=True)[0]
    best = np.argsort(-scores)[: max(1, min(top_k, MAX_TOP_K))]
    found = {
        c.id: c for c in db.scalars(select(Chunk).where(Chunk.id.in_([rows[i].id for i in best])))
    }
    chunks = [found[rows[i].id] for i in best]
    relevance = relevance_scores([(question, c.text) for c in chunks])
    return [
        Passage(
            chunk_id=c.id,
            document_id=c.document_id,
            filename=c.document.filename,
            page=c.page,
            text=c.text,
            similarity=round(float(scores[i]), 4),
            relevance=r,
        )
        for i, c, r in zip(best, chunks, relevance, strict=True)
    ]
