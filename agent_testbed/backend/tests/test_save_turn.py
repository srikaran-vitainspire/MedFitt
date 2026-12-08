"""Bug #3 (2026-12-08): the chat log the screen shows is saved after the AI's
memory. A brief database failure is retried, so the two don't drift apart;
if every try fails, the doctor still gets the answer. In-memory database from
conftest.py (no real DB, no AI)."""
from contextlib import contextmanager

import pytest
from langchain_core.messages import AIMessage

from agent import main as agent_main
from store import messages as message_store
from store.models import ChatThread

THREAD = "doctor:doc-1:pat-1"


@pytest.fixture
def flaky(db, monkeypatch):
    """session() fails the first `fails` times, then hands out the test database."""
    state = {"fails": 0, "calls": 0}

    @contextmanager
    def session():
        state["calls"] += 1
        if state["calls"] <= state["fails"]:
            raise ConnectionError("database dropped")
        yield db
        db.flush()

    monkeypatch.setattr(agent_main, "session", session)
    return state


def save(tries=3):
    return agent_main.save_turn(THREAD, "pat-1", "doc-1", "How is his BP?", "130/80 on 17 Sep.", {}, tries=tries,
                                wait=0)


def test_saved_first_time(db, flaky):
    assert save() is True
    assert [m["role"] for m in message_store.history(db, THREAD)] == ["user", "assistant"]
    assert flaky["calls"] == 1


def test_a_brief_failure_is_retried_and_saved_once(db, flaky):
    flaky["fails"] = 2
    assert save() is True
    assert flaky["calls"] == 3
    assert [m["content"] for m in message_store.history(db, THREAD)] == ["How is his BP?", "130/80 on 17 Sep."]


def test_the_chat_is_touched_with_the_turn(db, flaky):
    flaky["fails"] = 1
    save()
    row = db.query(ChatThread).filter_by(thread_id=THREAD).one()
    assert row.title == "How is his BP?" and row.last_at is not None


def test_every_try_failing_gives_false_not_an_error(db, flaky, caplog):
    flaky["fails"] = 99
    assert save() is False
    assert flaky["calls"] == 3
    assert message_store.history(db, THREAD) == []
    assert "not saved" in caplog.text


# ── Bug #4 (2026-12-08): only the latest copy of each chat's memory is kept ──

class FakeCheckpointer:
    def __init__(self, fail=()):
        self.pruned, self.fail = [], set(fail)

    def prune(self, thread_ids, strategy):
        assert strategy == "keep_latest" and not isinstance(thread_ids, str)
        if set(thread_ids) & self.fail:
            raise RuntimeError("serialization failure")
        self.pruned += thread_ids


def test_prune_keeps_the_latest_copy_of_each_chat(monkeypatch):
    fake = FakeCheckpointer()
    monkeypatch.setattr(agent_main, "checkpointer", fake)
    assert agent_main.prune_memory(["t1", "t2"]) == 2
    assert fake.pruned == ["t1", "t2"]


def test_a_chat_that_fails_doesnt_stop_the_others(monkeypatch, caplog):
    fake = FakeCheckpointer(fail={"t1"})
    monkeypatch.setattr(agent_main, "checkpointer", fake)
    assert agent_main.prune_memory(["t1", "t2"]) == 1
    assert fake.pruned == ["t2"] and "not pruned for thread t1" in caplog.text


def test_prune_never_raises(monkeypatch):
    """No database (as in these tests): the start of the app goes on."""
    assert agent_main.prune_memory() == 0


def test_each_turn_prunes_its_own_chat(monkeypatch):
    fake = FakeCheckpointer()
    monkeypatch.setattr(agent_main, "checkpointer", fake)
    monkeypatch.setattr(agent_main.graph, "invoke", lambda *a, **k: {"messages": [AIMessage(content="Fine.")]})
    monkeypatch.setattr(agent_main, "save_turn", lambda *a, **k: True)
    out = agent_main.run_turn("pat-1", "doc-1", "How is he?", THREAD)
    assert out["reply"] == "Fine." and fake.pruned == [THREAD]
