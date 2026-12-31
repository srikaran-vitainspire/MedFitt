"""A change proposed in the chat (fix 25, step 2): the rules check it, nothing is saved, no AI."""
import json
from contextlib import contextmanager

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode

from agent import nodes, tools
from agent.state import AgentState
from store import plans as plan_store
from store.models import Exercise


def facts(**more):
    return {"codes": ["bp_controlled"], "crossed": {}, "age": 50, "bmi": 24, "main": ["bp_controlled"],
            "pipeline": "balanced", "doctor_writes": [], "removed": [],
            "readings": {"bp": {"sys": 124, "dia": 78, "date": "2026-12-20", "count": 2, "from": "2026-12-01"}}, **more}


def plan(db, *kinds):
    items = [{"activity_type": k, "sets": db.get(Exercise, k).default_sets, "amount": db.get(Exercise, k).default_amount}
             for k in kinds]
    return {"id": "plan-1", "exercises": plan_store.doctor_exercises(db, items)}


def context(db, *kinds, **more):
    return {"doctor_plan": plan(db, *(kinds or ("walk", "sit_to_stand", "wall_pushup"))), "problems": [], **more}


def problem(note, warning=()):
    return {"note": note, "warning": list(warning), "resolved_on": None}


def propose(db, ctx, f, action, exercise, replacement=None, reason=""):
    return tools.propose_change(db, ctx, f, action, exercise, replacement, reason)


def test_an_easier_dose_comes_from_the_rules(db):
    p = propose(db, context(db), facts(), "lower_dose", "Sit to Stand", reason="She finds it hard.")["proposal"]
    assert p["plan_id"] == "plan-1" and p["reason"] == "She finds it hard."
    assert p["exercise"]["sets"] * p["exercise"]["amount"] < p["from"]["sets"] * p["from"]["amount"]


def test_the_lowest_dose_cannot_go_lower(db):
    ctx = context(db)
    ctx["doctor_plan"]["exercises"][1].update(sets=1, amount=1)
    assert "lowest dose" in propose(db, ctx, facts(), "lower_dose", "Sit to Stand")["error"]


def test_the_rules_choose_a_replacement_for_the_same_place(db):
    p = propose(db, context(db), facts(), "replace", "Wall Push-up")["proposal"]
    new = db.get(Exercise, p["exercise"]["activity_type"])
    assert new.exercise_type == "strength" and new.body_part == "upper" and p["activity_type"] == "wall_pushup"


def test_a_replacement_the_rules_leave_out_is_refused_with_the_reason(db):
    out = propose(db, context(db), facts(bmi=32), "replace", "Sit to Stand", "Glute Bridge")
    assert "proposal" not in out and "BMI 32" in out["error"] and "would choose" in out["error"]


def test_a_reported_problem_counts_for_the_new_exercise(db):
    """Knee pain in an open report: the new exercise carries the knee's caution."""
    knee = plan_store._verdicts(db, ["arthritis_knee"])
    free, _ = plan_store.candidates(db, ["bp_controlled"], 50, 24, facts()["readings"])
    kind = next(e["activity_type"] for e in free if e["verdict"] == "safe" and e["activity_type"] not in ("walk", "wall_pushup")
                and knee[e["activity_type"]]["arthritis_knee"].verdict == "modify")
    ctx = context(db, "walk", "wall_pushup")
    assert propose(db, ctx, facts(), "add", kind)["proposal"]["cautions"] == []
    ctx["problems"] = [problem("pain in my knee")]
    assert propose(db, ctx, facts(), "add", kind)["proposal"]["cautions"]


def test_a_problem_our_rules_cannot_plan_for_gets_no_new_exercise(db):
    ctx = context(db, problems=[problem("my ankle hurts")])
    assert "A doctor checks it first" in propose(db, ctx, facts(), "replace", "Sit to Stand")["error"]


def test_an_open_warning_sign_stops_every_proposal(db):
    ctx = context(db, problems=[problem("chest pain", ["Chest pain"])])
    for action in ("lower_dose", "replace", "remove"):
        assert "be seen first" in propose(db, ctx, facts(), action, "Sit to Stand")["error"]
    ctx["problems"][0]["resolved_on"] = "2026-12-30"
    assert "proposal" in propose(db, ctx, facts(), "remove", "Sit to Stand")


def test_an_exercise_a_doctor_removed_is_not_proposed(db):
    removed = [{"activity_type": "calf_raise", "name": "Calf Raise", "reason": "heel pain", "on": "2026-12-28"}]
    assert "heel pain" in propose(db, context(db), facts(removed=removed), "add", "Calf Raise")["error"]


def test_severe_only_makes_the_plan_lighter(db):
    f = facts(doctor_writes=["BP 170/100"])
    assert "BP 170/100" in propose(db, context(db), f, "replace", "Sit to Stand")["error"]
    assert "proposal" in propose(db, context(db), f, "remove", "Sit to Stand")


def test_a_main_condition_plan_gets_only_researched_exercises(db):
    p = propose(db, context(db), facts(pipeline="main"), "replace", "Sit to Stand")["proposal"]
    allowed, _ = plan_store.candidates(db, ["bp_controlled"], 50, 24, facts()["readings"])
    pick = next(e for e in allowed if e["activity_type"] == p["exercise"]["activity_type"])
    assert "bp_controlled" in pick["benefit_by_code"]


def test_input_errors(db):
    ctx = context(db)
    assert "No approved plan" in propose(db, {}, facts(), "remove", "Walking")["error"]
    assert "Unknown action" in propose(db, ctx, facts(), "raise_dose", "Walking")["error"]
    assert "isn't in the approved plan" in propose(db, ctx, facts(), "remove", "Calf Raise")["error"]
    assert "already in the plan" in propose(db, ctx, facts(), "add", "Walking")["error"]
    full = context(db, "walk", "sit_to_stand", "wall_pushup", "calf_raise", "slow_breathing")
    assert "replace one instead" in propose(db, full, facts(), "add", "side_arm_raise")["error"]


def test_a_made_up_number_in_the_reason_is_dropped(db):
    p = propose(db, context(db), facts(), "remove", "Walking", reason="Lowers BP by 37 mmHg.")["proposal"]
    assert p["reason"] == "Take Walking out of the plan."


def test_the_plan_is_left_as_it_was(db):
    ctx = context(db)
    before = json.dumps(ctx)
    for action in ("lower_dose", "replace", "remove"):
        propose(db, ctx, facts(), action, "Sit to Stand")
    assert json.dumps(ctx) == before


def test_the_proposal_reaches_the_answer_through_the_graph(db, monkeypatch):
    ready = propose(db, context(db), facts(), "remove", "Walking")

    @contextmanager
    def no_db():  # the graph runs tools in a thread, which the in-memory database can't follow
        yield None
    monkeypatch.setattr(tools, "_session", no_db)
    monkeypatch.setattr(tools, "propose_change", lambda *a: ready)
    g = StateGraph(AgentState)
    g.add_node("tools", ToolNode(tools.TOOLS))
    g.add_edge(START, "tools")
    g.add_edge("tools", END)
    call = {"name": "propose_change", "id": "1", "args": {"action": "remove", "exercise": "Walking", "reason": "Asked."}}
    out = g.compile().invoke({"messages": [HumanMessage(content="Remove walking"), AIMessage(content="", tool_calls=[call])],
                              "context": context(db), "facts": facts()})
    assert nodes.proposal(out["messages"])["name"] == "Walking"
    assert nodes.looked_up(out["messages"]) == ["safety check of the change"]
    # the next question starts without it
    assert nodes.proposal([*out["messages"], HumanMessage(content="Thanks")]) is None


@pytest.mark.parametrize("content", ['{"error": "no"}', "not json"])
def test_no_proposal_from_an_error(content):
    messages = [HumanMessage(content="x"), ToolMessage(content=content, name="propose_change", tool_call_id="1")]
    assert nodes.proposal(messages) is None
