"""The agent graph: a doctor asks about one of their patients.

  load_context (clinic record, no AI) → agent ⇄ tools (looks things up, then answers)

Patients don't chat with the agent: they only see the plan a doctor approved.
"""
from __future__ import annotations

import logging
import time

from langchain_core.messages import HumanMessage
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from agent import nodes
from agent import tools as chat_tools
from agent.nodes import AgentUnavailable
from agent.state import AgentState
from store import chats as chat_store
from store import messages as message_store
from store.db import SCHEMA, psycopg_url, session

__all__ = ["AgentUnavailable", "close_memory", "graph", "open_memory", "prune_memory", "run_turn"]

log = logging.getLogger("agent")

SAVE_TRIES = 3  # bug #3: the chat log is retried, so it doesn't miss a turn the AI remembers


def _in_our_schema(conn) -> None:
    # The checkpointer's tables live in the temp database's agent_tmp schema,
    # next to ours. (The temp database uses the session pooler, so this holds.)
    conn.execute(f'SET search_path TO "{SCHEMA}"')


# The agent's memory of each conversation, in the temp database: it survives
# restarts. Opened by open_memory() when the app starts.
_memory_pool = ConnectionPool(psycopg_url(), min_size=1, max_size=4, open=False, configure=_in_our_schema,
                              kwargs={"autocommit": True, "row_factory": dict_row, "prepare_threshold": None})
checkpointer = PostgresSaver(_memory_pool)


def open_memory() -> None:
    _memory_pool.open()
    checkpointer.setup()  # creates or migrates its tables; safe on every start


def prune_memory(thread_ids: list[str] | None = None) -> int:
    """Bug #4 (2026-12-08): LangGraph saves a full copy of a chat after every
    step, and only the latest copy is ever read. Keep that one per chat (it
    holds the whole chat, every lookup result included) and delete the older
    copies. The AI remembers the same; agent_tmp.messages (the screen's chat
    log) isn't touched. Safe while a chat is running: each chat is pruned in
    its own transaction, and what a run saves meanwhile is left alone.

    thread_ids: these chats; None = every chat with more than one copy (on
    start). Never raises: a failure is logged and the copies stay. Returns how
    many chats were pruned."""
    try:
        if thread_ids is None:
            with _memory_pool.connection() as conn:
                thread_ids = [r["thread_id"] for r in conn.execute(
                    "SELECT thread_id FROM checkpoints GROUP BY thread_id HAVING count(*) > 1")]
        pruned = 0
        for thread in thread_ids:  # one by one: a chat that fails doesn't stop the others
            try:
                checkpointer.prune([thread], strategy="keep_latest")
                pruned += 1
            except Exception as exc:
                log.warning("Chat memory not pruned for thread %s: %s", thread, exc)
        return pruned
    except Exception as exc:
        log.warning("Chat memory not pruned: %s", exc)
        return 0


def close_memory() -> None:
    _memory_pool.close(timeout=1)


def build_graph(checkpointer=checkpointer):
    """load_context → agent ⇄ tools → END (fix 18): the agent asks for tools
    until it can answer, at most nodes.MAX_TOOL_CALLS per message. Tests pass
    checkpointer=None (no database)."""
    g = StateGraph(AgentState)
    g.add_node("load_context", nodes.load_context)
    g.add_node("agent", nodes.agent)
    g.add_node("tools", ToolNode(chat_tools.TOOLS))
    g.add_edge(START, "load_context")
    g.add_edge("load_context", "agent")
    g.add_conditional_edges("agent", nodes.after_agent, ["tools", END])
    g.add_edge("tools", "agent")
    return g.compile(checkpointer=checkpointer)


graph = build_graph()


# UNUSED since fix 18 (step 8 clean-up, 2026-12-08): replaced by store.chats (fix 18a). Kept commented out for reference.
# def thread_id(patient_id: str, doctor_id: str) -> str:
#     """The first chat of a doctor and patient (fix 18a: later ones come from store.chats)."""
#     return chat_store.legacy_id(doctor_id, patient_id)



def run_turn(patient_id: str, doctor_id: str, message: str, thread: str | None = None) -> dict:
    """One question in a chat: the given one (app.main has checked it is this
    doctor's chat with this patient), else the one used last (fix 18a)."""
    if thread is None:
        with session() as db:
            thread = chat_store.current(db, doctor_id, patient_id)
    state = graph.invoke({"messages": [HumanMessage(content=message)], "patient_id": patient_id,
                          "doctor_id": doctor_id}, {"configurable": {"thread_id": thread}})
    reply = state["messages"][-1].content
    decision = {"conditions": state.get("conditions", []), "looked_up": nodes.looked_up(state["messages"])}
    saved = save_turn(thread, patient_id, doctor_id, message, reply, decision)
    prune_memory([thread])  # bug #4: keep only this chat's latest copy
    return {"reply": reply, "thread_id": thread, "saved": saved, **decision}


def save_turn(thread: str, patient_id: str, doctor_id: str, message: str, reply: str, decision: dict,
              tries: int = SAVE_TRIES, wait: float = 1.0) -> bool:
    """Bug #3: the AI's memory (the checkpoint) is already saved by now; save
    the chat log the screen shows too, retrying a brief database failure. One
    transaction per try, so a failed try leaves nothing behind and a retry
    can't save the turn twice. False if every try failed: the doctor still
    gets the answer, but it won't show after a reload."""
    for attempt in range(1, tries + 1):
        try:
            with session() as db:
                message_store.save_turn(db, thread, "doctor", patient_id, doctor_id, message, reply, decision)
                chat_store.touch(db, thread, doctor_id, patient_id, message)
            return True
        except Exception as exc:
            if attempt == tries:
                log.error("Chat log not saved for thread %s after %d tries: %s", thread, tries, exc)
                return False
            log.warning("Chat log save failed for thread %s (try %d of %d): %s", thread, attempt, tries, exc)
            time.sleep(wait * attempt)
    return False
