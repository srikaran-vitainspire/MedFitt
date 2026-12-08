"""Chats between a doctor and the agent about one patient (fix 18a, 2026-12-07).

A doctor keeps chatting in the same chat until they press "New chat"; older
chats stay listed and can be opened again. Nothing is deleted: what the AI
told a doctor is kept for review.

A chat is its thread_id: the key used by agent_tmp.messages (what the screen
shows) and by LangGraph's checkpointer (what the AI remembers). A new
thread_id means the AI starts with an empty memory, so nothing is cleared.

The first chat of a doctor and patient keeps the old ID,
doctor:{doctor_id}:{patient_id}, so every chat from before fix 18a still works.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from store.models import ChatThread, Message

TITLE_LENGTH = 60  # characters of the first question kept as the chat's title


def _now() -> datetime:
    return datetime.now(timezone.utc)


def legacy_id(doctor_id: str, patient_id: str) -> str:
    """The first chat's ID, as before fix 18a."""
    return f"doctor:{doctor_id}:{patient_id}"


def short_title(question: str) -> str:
    """The question on one line, cut to TITLE_LENGTH characters."""
    text = " ".join(question.split())
    return text if len(text) <= TITLE_LENGTH else text[:TITLE_LENGTH - 1].rstrip() + "…"


def as_dict(row: ChatThread, questions: int) -> dict:
    """A chat as the API returns it."""
    return {"thread_id": row.thread_id, "title": row.title, "questions": questions,
            "started_at": row.started_at.isoformat(), "last_at": row.last_at.isoformat()}


def _latest(db: Session, doctor_id: str, patient_id: str) -> ChatThread | None:
    return db.scalars(select(ChatThread)
                      .where(ChatThread.doctor_id == doctor_id, ChatThread.patient_id == patient_id)
                      .order_by(ChatThread.last_at.desc(), ChatThread.id.desc()).limit(1)).first()


def _questions(db: Session, thread_id: str) -> int:
    """How many questions the doctor asked in this chat."""
    return db.scalar(select(func.count()).select_from(Message)
                     .where(Message.thread_id == thread_id, Message.role == "user")) or 0


def _row(db: Session, thread_id: str, doctor_id: str, patient_id: str) -> ChatThread:
    """The chat's row, created if it has none yet (a first chat not used since fix 18a)."""
    row = db.scalars(select(ChatThread).where(ChatThread.thread_id == thread_id)).first()
    if row is None:
        now = _now()
        row = ChatThread(thread_id=thread_id, doctor_id=doctor_id, patient_id=patient_id,
                         started_at=now, last_at=now)
        db.add(row)
        db.flush()
    return row


def current(db: Session, doctor_id: str, patient_id: str) -> str:
    """The chat shown by default: the one used last. None yet: the first chat's ID."""
    row = _latest(db, doctor_id, patient_id)
    return row.thread_id if row else legacy_id(doctor_id, patient_id)


def start(db: Session, doctor_id: str, patient_id: str) -> dict:
    """ "New chat": a fresh chat that becomes the current one. If the current
    chat has no questions yet, that one is returned, so blank chats don't pile up."""
    now_id = current(db, doctor_id, patient_id)
    if _questions(db, now_id) == 0:
        return as_dict(_row(db, now_id, doctor_id, patient_id), 0)
    now = _now()
    row = ChatThread(thread_id=f"{legacy_id(doctor_id, patient_id)}:{uuid.uuid4().hex[:8]}",
                     doctor_id=doctor_id, patient_id=patient_id, started_at=now, last_at=now)
    db.add(row)
    db.flush()
    return as_dict(row, 0)


def list_chats(db: Session, doctor_id: str, patient_id: str) -> list[dict]:
    """This doctor's chats about this patient, the one used last first."""
    rows = db.scalars(select(ChatThread)
                      .where(ChatThread.doctor_id == doctor_id, ChatThread.patient_id == patient_id)
                      .order_by(ChatThread.last_at.desc(), ChatThread.id.desc())).all()
    if not rows:
        return []
    counts = dict(db.execute(select(Message.thread_id, func.count())
                             .where(Message.thread_id.in_([r.thread_id for r in rows]), Message.role == "user")
                             .group_by(Message.thread_id)).all())
    return [as_dict(r, counts.get(r.thread_id, 0)) for r in rows]


def touch(db: Session, thread_id: str, doctor_id: str, patient_id: str, question: str) -> None:
    """After each question: the chat becomes the one used last; its first question is its title."""
    row = _row(db, thread_id, doctor_id, patient_id)
    row.last_at = _now()
    if not row.title:
        row.title = short_title(question)


def belongs(db: Session, thread_id: str, doctor_id: str, patient_id: str) -> bool:
    """Whether this chat is this doctor's chat about this patient."""
    if thread_id == legacy_id(doctor_id, patient_id):
        return True
    row = db.scalars(select(ChatThread).where(ChatThread.thread_id == thread_id)).first()
    return row is not None and row.doctor_id == doctor_id and row.patient_id == patient_id


def import_old(db: Session) -> int:
    """A row for every doctor chat saved before fix 18a, so it shows in the
    list. Safe on every start: adds only the missing ones. Returns how many."""
    have = set(db.scalars(select(ChatThread.thread_id)).all())
    chats = db.execute(select(Message.thread_id, Message.doctor_id, Message.patient_id,
                              func.min(Message.created_at), func.max(Message.created_at))
                       .where(Message.mode == "doctor", Message.doctor_id.is_not(None))
                       .group_by(Message.thread_id, Message.doctor_id, Message.patient_id)).all()
    added = 0
    for thread_id, doctor_id, patient_id, first_at, last_at in chats:
        if thread_id in have:
            continue
        question = db.scalars(select(Message.content)
                              .where(Message.thread_id == thread_id, Message.role == "user")
                              .order_by(Message.id).limit(1)).first() or ""
        db.add(ChatThread(thread_id=thread_id, doctor_id=doctor_id, patient_id=patient_id,
                          title=short_title(question), started_at=first_at, last_at=last_at))
        have.add(thread_id)
        added += 1
    return added