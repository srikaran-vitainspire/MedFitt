"""Fix 18a (2026-12-07): chats. A doctor keeps the same chat until they press
"New chat"; older chats stay listed and can be opened again; nothing is
deleted. Runs on the in-memory database from conftest.py (no real DB, no AI)."""
from datetime import datetime, timedelta, timezone

from store import chats
from store import messages as message_store
from store.models import ChatThread

DOCTOR = "doc-1"
OTHER_DOCTOR = "doc-2"
PATIENT = "pat-1"
OTHER_PATIENT = "pat-2"
LEGACY = f"doctor:{DOCTOR}:{PATIENT}"


def ask(db, thread_id, question="How is his BP?", doctor=DOCTOR, patient=PATIENT):
    """One question and answer, saved the way run_turn saves them."""
    message_store.save_turn(db, thread_id, "doctor", patient, doctor, question, "An answer.", {})
    chats.touch(db, thread_id, doctor, patient, question)
    db.flush()


# ── Which chat is shown ─────────────────────────────────────────────────────

def test_with_no_chats_the_first_chat_keeps_the_old_id(db):
    assert chats.current(db, DOCTOR, PATIENT) == LEGACY
    assert chats.list_chats(db, DOCTOR, PATIENT) == []


def test_the_old_chat_stays_until_new_chat_is_pressed(db):
    ask(db, LEGACY, "First question")
    ask(db, LEGACY, "Second question")
    assert chats.current(db, DOCTOR, PATIENT) == LEGACY
    assert [c["questions"] for c in chats.list_chats(db, DOCTOR, PATIENT)] == [2]


def test_new_chat_becomes_the_current_one(db):
    ask(db, LEGACY)
    new = chats.start(db, DOCTOR, PATIENT)
    assert new["thread_id"].startswith(LEGACY + ":")
    assert new["thread_id"] != LEGACY
    assert new["questions"] == 0
    assert chats.current(db, DOCTOR, PATIENT) == new["thread_id"]


def test_new_chat_on_an_empty_chat_gives_the_same_chat(db):
    ask(db, LEGACY)
    first = chats.start(db, DOCTOR, PATIENT)
    again = chats.start(db, DOCTOR, PATIENT)
    assert again["thread_id"] == first["thread_id"]
    assert db.query(ChatThread).count() == 2  # the old chat and one new one


def test_new_chat_with_no_chat_at_all_uses_the_old_id(db):
    assert chats.start(db, DOCTOR, PATIENT)["thread_id"] == LEGACY


def test_going_back_to_an_older_chat_makes_it_current(db):
    ask(db, LEGACY, "Old question")
    new = chats.start(db, DOCTOR, PATIENT)["thread_id"]
    ask(db, new, "New question")
    db.get(ChatThread, 2).last_at = datetime.now(timezone.utc) - timedelta(minutes=5)  # the new chat was used earlier
    ask(db, LEGACY, "Back in the old chat")
    assert chats.current(db, DOCTOR, PATIENT) == LEGACY


# ── The list of chats ───────────────────────────────────────────────────────

def test_the_list_is_newest_first_with_titles_and_counts(db):
    ask(db, LEGACY, "Old question")
    db.get(ChatThread, 1).last_at = datetime.now(timezone.utc) - timedelta(days=1)
    new = chats.start(db, DOCTOR, PATIENT)["thread_id"]
    ask(db, new, "New question")
    ask(db, new, "Another new question")
    listed = chats.list_chats(db, DOCTOR, PATIENT)
    assert [(c["thread_id"], c["title"], c["questions"]) for c in listed] == [
        (new, "New question", 2), (LEGACY, "Old question", 1)]


def test_the_list_has_only_this_doctors_chats_with_this_patient(db):
    ask(db, LEGACY)
    ask(db, f"doctor:{OTHER_DOCTOR}:{PATIENT}", doctor=OTHER_DOCTOR)
    ask(db, f"doctor:{DOCTOR}:{OTHER_PATIENT}", patient=OTHER_PATIENT)
    assert [c["thread_id"] for c in chats.list_chats(db, DOCTOR, PATIENT)] == [LEGACY]


def test_the_title_is_the_first_question_only(db):
    ask(db, LEGACY, "  What is   her\nlatest sugar?  ")
    ask(db, LEGACY, "And her BP?")
    assert chats.list_chats(db, DOCTOR, PATIENT)[0]["title"] == "What is her latest sugar?"


def test_a_long_first_question_is_cut(db):
    title = chats.short_title("word " * 40)
    assert len(title) == chats.TITLE_LENGTH
    assert title.endswith("…")


# ── Another doctor's chat ───────────────────────────────────────────────────

def test_a_chat_belongs_only_to_its_doctor_and_patient(db):
    ask(db, LEGACY)
    new = chats.start(db, DOCTOR, PATIENT)["thread_id"]
    assert chats.belongs(db, new, DOCTOR, PATIENT)
    assert chats.belongs(db, LEGACY, DOCTOR, PATIENT)
    assert not chats.belongs(db, new, OTHER_DOCTOR, PATIENT)
    assert not chats.belongs(db, new, DOCTOR, OTHER_PATIENT)
    assert not chats.belongs(db, LEGACY, OTHER_DOCTOR, PATIENT)
    assert not chats.belongs(db, "doctor:x:y:made-up", DOCTOR, PATIENT)


# ── Chats from before fix 18a ───────────────────────────────────────────────

def test_old_chats_are_listed_once(db):
    message_store.save_turn(db, LEGACY, "doctor", PATIENT, DOCTOR, "Saved before fix 18a", "An answer.", {})
    message_store.save_turn(db, LEGACY, "doctor", PATIENT, DOCTOR, "A later question", "An answer.", {})
    db.flush()
    assert chats.import_old(db) == 1
    db.flush()
    assert chats.import_old(db) == 0  # running it again on the next start adds nothing
    listed = chats.list_chats(db, DOCTOR, PATIENT)
    assert [(c["title"], c["questions"]) for c in listed] == [("Saved before fix 18a", 2)]


def test_patient_chats_are_not_imported(db):
    message_store.save_turn(db, "patient:pat-1", "patient", PATIENT, None, "Hi", "Hello.", {})
    db.flush()
    assert chats.import_old(db) == 0