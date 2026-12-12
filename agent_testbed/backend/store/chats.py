"""Chats with the agent about one patient (fix 18a, 2026-12-07; the portal, 2026-12-09).

The portal has no doctor selection: any doctor enters a patient ID and gets
the same screen, so a patient's chats are shared by every doctor who opens
them. The chat stays the same until someone presses "New chat"; older chats
stay listed and can be opened again.

A chat is its thread_id: the key used by agent_tmp.messages (what the screen
shows) and by LangGraph's checkpointer (what the AI remembers). A new
thread_id means the AI starts with an empty memory, so nothing is cleared.

The patient's first chat is chat:{patient_id}; later ones add a short suffix.
The chats from before the portal (doctor:{doctor_id}:{patient_id}...) were
deleted on 2026-12-09.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from store.models import PORTAL, ChatThread, Message

TITLE_LENGTH = 60  # characters of the first question kept as the chat's title


def _now() -> datetime:
    return datetime.now(timezone.utc)


def first_id(patient_id: str) -> str:
    """The patient's first chat's ID."""
    return f"chat:{patient_id}"


def short_title(question: str) -> str:
    """The question on one line, cut to TITLE_LENGTH characters."""
    text = " ".join(question.split())
    return text if len(text) <= TITLE_LENGTH else text[:TITLE_LENGTH - 1].rstrip() + "…"


def as_dict(row: ChatThread, questions: int) -> dict:
    """A chat as the API returns it."""
    return {"thread_id": row.thread_id, "title": row.title, "questions": questions,
            "started_at": row.started_at.isoformat(), "last_at": row.last_at.isoformat()}


def _latest(db: Session, patient_id: str) -> ChatThread | None:
    return db.scalars(select(ChatThread)
                      .where(ChatThread.patient_id == patient_id)
                      .order_by(ChatThread.last_at.desc(), ChatThread.id.desc()).limit(1)).first()


def _questions(db: Session, thread_id: str) -> int:
    """How many questions were asked in this chat."""
    return db.scalar(select(func.count()).select_from(Message)
                     .where(Message.thread_id == thread_id, Message.role == "user")) or 0


def _row(db: Session, thread_id: str, patient_id: str) -> ChatThread:
    """The chat's row, created if it has none yet (the first chat, before its first question)."""
    row = db.scalars(select(ChatThread).where(ChatThread.thread_id == thread_id)).first()
    if row is None:
        now = _now()
        row = ChatThread(thread_id=thread_id, doctor_id=PORTAL, patient_id=patient_id,
                         started_at=now, last_at=now)
        db.add(row)
        db.flush()
    return row


def current(db: Session, patient_id: str) -> str:
    """The chat shown by default: the one used last. None yet: the first chat's ID."""
    row = _latest(db, patient_id)
    return row.thread_id if row else first_id(patient_id)


def start(db: Session, patient_id: str) -> dict:
    """ "New chat": a fresh chat that becomes the current one. If the current
    chat has no questions yet, that one is returned, so blank chats don't pile up."""
    now_id = current(db, patient_id)
    if _questions(db, now_id) == 0:
        return as_dict(_row(db, now_id, patient_id), 0)
    now = _now()
    row = ChatThread(thread_id=f"{first_id(patient_id)}:{uuid.uuid4().hex[:8]}",
                     doctor_id=PORTAL, patient_id=patient_id, started_at=now, last_at=now)
    db.add(row)
    db.flush()
    return as_dict(row, 0)


def list_chats(db: Session, patient_id: str) -> list[dict]:
    """This patient's chats, the one used last first."""
    rows = db.scalars(select(ChatThread)
                      .where(ChatThread.patient_id == patient_id)
                      .order_by(ChatThread.last_at.desc(), ChatThread.id.desc())).all()
    if not rows:
        return []
    counts = dict(db.execute(select(Message.thread_id, func.count())
                             .where(Message.thread_id.in_([r.thread_id for r in rows]), Message.role == "user")
                             .group_by(Message.thread_id)).all())
    return [as_dict(r, counts.get(r.thread_id, 0)) for r in rows]


def touch(db: Session, thread_id: str, patient_id: str, question: str) -> None:
    """After each question: the chat becomes the one used last; its first question is its title."""
    row = _row(db, thread_id, patient_id)
    row.last_at = _now()
    if not row.title:
        row.title = short_title(question)


def belongs(db: Session, thread_id: str, patient_id: str) -> bool:
    """Whether this chat is a chat about this patient."""
    if thread_id == first_id(patient_id):
        return True
    row = db.scalars(select(ChatThread).where(ChatThread.thread_id == thread_id)).first()
    return row is not None and row.patient_id == patient_id
