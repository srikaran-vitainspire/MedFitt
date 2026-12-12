"""Fix 18a (2026-12-07) and the portal (2026-12-09): chats. The chat stays the
same until someone presses "New chat"; older chats stay listed and can be
opened again. No doctor is chosen: a patient's chats are shared by every
doctor. Runs on the in-memory database from conftest.py (no real DB, no AI)."""
from datetime import datetime, timedelta, timezone

from store import chats
from store import messages as message_store
from store.models import PORTAL, ChatThread

PATIENT = "pat-1"
OTHER_PATIENT = "pat-2"
FIRST = f"chat:{PATIENT}"


def ask(db, thread_id, question="How is his BP?", patient=PATIENT):
    """One question and answer, saved the way run_turn saves them."""
    message_store.save_turn(db, thread_id, "doctor", patient, PORTAL, question, "An answer.", {})
    chats.touch(db, thread_id, patient, question)
    db.flush()


# ── Which chat is shown ─────────────────────────────────────────────────────

def test_with_no_chats_the_first_chat_has_the_patients_id(db):
    assert chats.current(db, PATIENT) == FIRST
    assert chats.list_chats(db, PATIENT) == []


def test_the_chat_stays_until_new_chat_is_pressed(db):
    ask(db, FIRST, "First question")
    ask(db, FIRST, "Second question")
    assert chats.current(db, PATIENT) == FIRST
    assert [c["questions"] for c in chats.list_chats(db, PATIENT)] == [2]


def test_new_chat_becomes_the_current_one(db):
    ask(db, FIRST)
    new = chats.start(db, PATIENT)
    assert new["thread_id"].startswith(FIRST + ":")
    assert new["thread_id"] != FIRST
    assert new["questions"] == 0
    assert chats.current(db, PATIENT) == new["thread_id"]


def test_new_chat_on_an_empty_chat_gives_the_same_chat(db):
    ask(db, FIRST)
    first = chats.start(db, PATIENT)
    again = chats.start(db, PATIENT)
    assert again["thread_id"] == first["thread_id"]
    assert db.query(ChatThread).count() == 2  # the first chat and one new one


def test_new_chat_with_no_chat_at_all_uses_the_first_id(db):
    assert chats.start(db, PATIENT)["thread_id"] == FIRST


def test_going_back_to_an_older_chat_makes_it_current(db):
    ask(db, FIRST, "Old question")
    new = chats.start(db, PATIENT)["thread_id"]
    ask(db, new, "New question")
    db.get(ChatThread, 2).last_at = datetime.now(timezone.utc) - timedelta(minutes=5)  # the new chat was used earlier
    ask(db, FIRST, "Back in the old chat")
    assert chats.current(db, PATIENT) == FIRST


def test_chats_are_saved_as_the_portal(db):
    ask(db, FIRST)
    assert db.query(ChatThread).one().doctor_id == PORTAL


# ── The list of chats ───────────────────────────────────────────────────────

def test_the_list_is_newest_first_with_titles_and_counts(db):
    ask(db, FIRST, "Old question")
    db.get(ChatThread, 1).last_at = datetime.now(timezone.utc) - timedelta(days=1)
    new = chats.start(db, PATIENT)["thread_id"]
    ask(db, new, "New question")
    ask(db, new, "Another new question")
    listed = chats.list_chats(db, PATIENT)
    assert [(c["thread_id"], c["title"], c["questions"]) for c in listed] == [
        (new, "New question", 2), (FIRST, "Old question", 1)]


def test_the_list_has_only_this_patients_chats(db):
    ask(db, FIRST)
    ask(db, f"chat:{OTHER_PATIENT}", patient=OTHER_PATIENT)
    assert [c["thread_id"] for c in chats.list_chats(db, PATIENT)] == [FIRST]


def test_the_title_is_the_first_question_only(db):
    ask(db, FIRST, "  What is   her\nlatest sugar?  ")
    ask(db, FIRST, "And her BP?")
    assert chats.list_chats(db, PATIENT)[0]["title"] == "What is her latest sugar?"


def test_a_long_first_question_is_cut(db):
    title = chats.short_title("word " * 40)
    assert len(title) == chats.TITLE_LENGTH
    assert title.endswith("…")


# ── Another patient's chat ──────────────────────────────────────────────────

def test_a_chat_belongs_only_to_its_patient(db):
    ask(db, FIRST)
    new = chats.start(db, PATIENT)["thread_id"]
    assert chats.belongs(db, new, PATIENT)
    assert chats.belongs(db, FIRST, PATIENT)
    assert not chats.belongs(db, new, OTHER_PATIENT)
    assert not chats.belongs(db, FIRST, OTHER_PATIENT)
    assert not chats.belongs(db, "chat:pat-1:made-up", PATIENT)
