"""The progress review of an approved plan (fix 25, step 3): the doctor clicks
"Review progress".

  the record and the rules (no AI) → agent ⇄ tools → a short summary (AI) → checks

- The ticks, problems, plan and visits since approval are always given; the AI
  chooses what else to look up (at most MAX_TOOL_CALLS).
- The rules run again on today's record (nodes.refresh(), as in the chat): a new
  BP reading or diagnosis counts when a change is checked, and is told to the
  doctor as an alert.
- Code says which exercises were done, partly done or missed, finished weeks only.
- Changes come only from propose_change (step 2), at most MAX_PROPOSALS. With an
  open warning sign the AI doesn't get that tool at all.
- The alerts, and "no ticks: not known", come from code, not from the AI.
Nothing in the plan changes: the doctor applies a proposal in the plan editor.
"""
from __future__ import annotations

import json
import logging
from datetime import date

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode
from pydantic import BaseModel, Field

from agent import llm, nodes
from agent import tools as chat_tools
from agent.draft import _numbers
from agent.llm import ask_structured, ask_with_tools
from agent.nodes import AgentUnavailable
from agent.prompts import PLAN_REVIEW, PLAN_REVIEW_SUMMARY, core_block, status_block
from agent.state import AgentState
from store import plans as plan_store
from store import progress as progress_store
from store import reviews as review_store
from store.db import session

log = logging.getLogger("agent.review")

MAX_TOOL_CALLS = 10  # as the chat's limit, higher: one review can need several checks and proposals
MAX_PROPOSALS = 3
MAX_LINES = 4  # per part of the summary
LINE_CHARS = 300
DONE_SHARE = 0.8  # "done": at least this share of the due days, e.g. 4 of 5, 3 of 3
UNAVAILABLE = "The review couldn't be made right now. Please try again in a minute."

_PROPOSE = chat_tools.propose_change_tool.model_copy(update={"description": (
    "Propose one change to the approved plan, checked by our safety rules. It changes nothing: the doctor gets a "
    f"button that opens it in the plan editor. At most {MAX_PROPOSALS} in a review, one per exercise. Doses come from "
    "our rules. An error means no proposal is shown.")})
_LOOK_UPS = [chat_tools.get_visits_tool, chat_tools.get_readings_tool, chat_tools.check_exercise_tool,
             chat_tools.list_programme_tool, chat_tools.get_research_tool]


class NoPlan(ValueError):
    pass


class Summary(BaseModel):
    going_well: list[str] = Field(description="What is going well, one short sentence each; empty if nothing shows it")
    not_going_well: list[str] = Field(description="What is not going well, one short sentence each")
    not_known: list[str] = Field(description="What the record doesn't show and the doctor should ask")


# ── Before the AI (no AI) ────────────────────────────────────────

def warning_signs(context: dict) -> list[str]:
    """The warning signs of the problems still open."""
    return sorted({s for p in context.get("problems") or [] if not p.get("resolved_on") for s in p.get("warning") or []})


def finished_weeks(progress: dict | None, added: dict[str, str]) -> list[dict]:
    """The finished weeks with a result per exercise, so the AI doesn't judge the
    counts; an exercise only for the weeks that began after it came into the plan."""
    out = []
    for week in (progress or {}).get("weeks") or []:
        if not week["finished"]:
            continue
        rows = [{**x, "result": "done" if x["done_days"] >= DONE_SHARE * x["due_days"] else
                 "partly done" if x["done_days"] else "missed"}
                for x in week["exercises"] if x["due_days"] and week["from"] >= added.get(x["exercise"], "")]
        out.append({**week, "exercises": rows})
    return out


def opening(context: dict, today: date, alerts: list[str]) -> dict:
    """What the AI always sees, whatever it looks up."""
    plan = context["doctor_plan"]
    changes = context.get("plan_changes") or {"added": {}, "taken_out": {}}
    since = [v for v in context.get("visits") or [] if str(v.get("date") or "")[:10] >= plan["given_on"]]
    return {"today": today.isoformat(), "alerts": alerts, "plan": chat_tools.get_plan(context),
            "progress": {**(context.get("progress") or {}), "weeks": finished_weeks(context.get("progress"), changes["added"])},
            "added_later": changes["added"], "taken_out": changes["taken_out"], "problems": chat_tools.get_problems(context),
            "visits_since_the_plan": since or "No visit in the record since the plan was given."}


# ── The agent and its tools ──────────────────────────────────────

def _look(system: str, start: dict, context: dict, facts: dict, tools: list) -> list:
    """agent ⇄ tools until the AI has seen enough: every message, tool results included."""
    def agent(state: dict) -> dict:
        used = state.get("tool_calls", 0)
        reply = ask_with_tools(system, state["messages"], tools, answer_now=used >= MAX_TOOL_CALLS)
        if reply.tool_calls and used < MAX_TOOL_CALLS:
            return {"messages": [reply], "tool_calls": used + len(reply.tool_calls)}
        return {"messages": [AIMessage(content=str(reply.text))]}

    g = StateGraph(AgentState)
    g.add_node("agent", agent)
    g.add_node("tools", ToolNode(tools))
    g.add_edge(START, "agent")
    g.add_conditional_edges("agent", nodes.after_agent, ["tools", END])
    g.add_edge("tools", "agent")
    out = g.compile().invoke({"messages": [HumanMessage(content=json.dumps(start, ensure_ascii=False, default=str))],
                              "context": context, "facts": facts, "tool_calls": 0})
    return out["messages"]


def proposals(messages: list, in_plan: int) -> list[dict]:
    """The checked proposals, read from the tool's own results. Each was checked
    alone, so here: one per exercise (the last one), no exercise brought in
    twice, and the plan never above MAX_EXERCISES."""
    found: dict[str, dict] = {}
    for m in messages:
        if isinstance(m, ToolMessage) and m.name == "propose_change":
            try:
                p = json.loads(m.content).get("proposal")
            except (TypeError, ValueError, AttributeError):
                continue
            if p:
                found.pop(p["activity_type"], None)
                found[p["activity_type"]] = p
    out, brought, size = [], set(), in_plan
    for p in found.values():
        new = p["exercise"]["activity_type"] if p["action"] in ("replace", "add") else None
        if new in brought or (p["action"] == "add" and size >= plan_store.MAX_EXERCISES):
            continue
        if new:
            brought.add(new)
        size += p["action"] == "add"
        out.append({**p, "from_review": True})
    return out[:MAX_PROPOSALS]


# ── After the AI (no AI) ─────────────────────────────────────────

def _lines(lines: list[str], evidence: set[str]) -> list[str]:
    """Clean, short lines; one with a number that isn't in what the AI was given is dropped."""
    out = []
    for line in lines:
        line = " ".join(nodes.plain(line).split()).removeprefix("- ")[:LINE_CHARS]
        if line and _numbers(line) <= evidence:
            out.append(line)
        elif line:
            log.warning("Review line dropped: a number that isn't in the record")  # no health data in logs
    return out[:MAX_LINES]


def build(context: dict, facts: dict, alerts: list[str], today: date) -> dict:
    """The review, not saved yet. Raises AgentUnavailable when the AI fails."""
    signs = warning_signs(context)
    if signs:
        alerts = [f"Be seen first: the patient reported a warning sign that is still open ({', '.join(signs)}). "
                  "No change is proposed.", *alerts]
    start = opening(context, today, alerts)
    system = (f"{PLAN_REVIEW}\n\nCONDITIONS\n{context.get('chat_conditions') or 'none'}"
              f"\n\nSTATUS\n{status_block(context)}\n\nPATIENT\n{core_block({'context': context})}")
    try:
        messages = _look(system, start, context, facts, _LOOK_UPS if signs else [*_LOOK_UPS, _PROPOSE])
        changes = [] if signs else proposals(messages, len(context["doctor_plan"]["exercises"]))
        seen = {**start, "looked_up": [{"tool": m.name, "result": m.content} for m in messages
                                       if isinstance(m, ToolMessage) and m.name != "propose_change"],
                "proposed_changes": changes}
        given = json.dumps(seen, ensure_ascii=False, default=str)
        summary = ask_structured(PLAN_REVIEW_SUMMARY, given, Summary)
    except Exception as exc:
        log.error("Progress review failed: %s", exc)
        raise AgentUnavailable(UNAVAILABLE)
    numbers = _numbers(given)
    out = {k: _lines(getattr(summary, k), numbers) for k in ("going_well", "not_going_well", "not_known")}
    if not (context.get("progress") or {}).get("active_days"):  # never left to the AI
        out["not_known"] = [chat_tools.NO_TICKS, *out["not_known"]]
    if not any(out.values()):
        raise AgentUnavailable(UNAVAILABLE)
    return {**out, "alerts": alerts, "proposals": changes, "looked_up": nodes.looked_up(messages), "model": llm.MODEL}


def run(patient_id: str) -> None:
    """Review the patient's approved plan and save it."""
    today = date.today()
    with session() as db:
        plan = plan_store.latest_plan(db, patient_id)
        if plan is None:
            raise NoPlan("No approved plan for this patient: there is no progress to review.")
        changes = progress_store.plan_changes(db, plan)
    loaded = nodes.load_context({"patient_id": patient_id})
    context, facts = {**loaded["context"], "plan_changes": changes}, loaded["facts"]
    result = build(context, facts, context.get("since_assessment") or [], today)
    with session() as db:
        review_store.save(db, patient_id, context["doctor_plan"]["id"], result)
