"""The progress review of an approved plan (fix 25, step 3), with a fake model: no AI, no real database."""
import json
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone

import pytest
from langchain_core.messages import AIMessage, ToolMessage

from agent import nodes, review
from agent import tools as chat_tools
from agent.conditions import load_reference, rule_findings
from store import plans as plan_store
from store import progress, reviews
from store.models import Assessment, ConditionAlias, Plan, PlanEdit, PlanProposal, PlanReview, WarningComplaint

TODAY = date(2026, 12, 30)


def context(**more):
    plan = {"id": "plan-1", "given_on": "2026-12-01", "instructions": "Go slowly.",
            "exercises": [{"activity_type": "walk", "name": "Walking", "sets": 1, "amount": 1, "unit": "km"},
                          {"activity_type": "sit_to_stand", "name": "Sit to Stand", "sets": 2, "amount": 8, "unit": "reps"}]}
    return {"doctor_plan": plan, "problems": [], "patient": {"age": 57}, "body": {"bmi": 24},
            "visits": [{"date": "2026-12-20", "vitals": {"bp": "128/80"}}, {"date": "2026-11-20", "vitals": {"bp": "131/84"}}],
            "progress": {"plan_given_on": "2026-12-01", "today": "2026-12-30", "active_days": 9, "last_tick": "2026-12-29",
                         "last_edit": None, "weeks": [{"week": 4, "from": "2026-12-22", "to": "2026-12-28", "finished": True, "exercises": [
                             {"exercise": "Walking", "done_days": 5, "due_days": 5},
                             {"exercise": "Sit to Stand", "done_days": 0, "due_days": 3}]}]}, **more}


def problem(note, warning=(), resolved=None):
    return {"day": "2026-12-28", "exercise": "Walking", "note": note, "warning": list(warning), "resolved_on": resolved,
            "plan_id": "plan-1", "suggestion": None}


def change(kind="sit_to_stand", action="remove", new=None):
    return {"plan_id": "plan-1", "action": action, "activity_type": kind, "name": kind, "from": None,
            "exercise": {"activity_type": new} if new else None, "cautions": [], "reason": "Missed in week 4."}


def result(p, call_id="1"):
    return ToolMessage(content=json.dumps({"proposal": p} if p else {"error": "no"}), name="propose_change", tool_call_id=call_id)


@pytest.fixture
def ai(monkeypatch):
    """The agent looks at the visits once, then stops; the summary is `seen["summary"]`."""
    seen = {"summary": review.Summary(going_well=["Walking was done on 5 of 5 days in week 4."],
                                      not_going_well=["Sit to Stand: 0 of 3 days in week 4."], not_known=[])}

    def ask(system, messages, tools, answer_now=False):
        seen.update(system=system, tools=[t.name for t in tools], start=json.loads(messages[0].content))
        if isinstance(messages[-1], ToolMessage):
            return AIMessage(content="DONE")
        return AIMessage(content="", tool_calls=[{"name": "get_visits", "args": {"last_n": 1}, "id": "1"}])

    def summarise(system, user, schema):
        seen["given"] = json.loads(user)
        return seen["summary"]
    monkeypatch.setattr(review, "ask_with_tools", ask)
    monkeypatch.setattr(review, "ask_structured", summarise)
    return seen


# ── The review ───────────────────────────────────────────────────

def test_a_review_looks_things_up_and_sums_up(ai):
    out = review.build(context(), {}, [], TODAY)
    assert out["going_well"] and out["not_going_well"] and out["proposals"] == []
    assert out["looked_up"] == ["the last visit"]
    assert "propose_change" in ai["tools"]
    assert [v["date"] for v in ai["start"]["visits_since_the_plan"]] == ["2026-12-20"]
    assert ai["given"]["looked_up"][0]["tool"] == "get_visits"
    PlanReview(patient_id="p", plan_id="x", **out)  # every key is a column


def test_an_open_warning_sign_means_be_seen_first_and_no_proposal(ai, monkeypatch):
    monkeypatch.setattr(review, "proposals", lambda *a: [change()])
    out = review.build(context(problems=[problem("chest pain", ["Chest pain"])]), {}, ["other"], TODAY)
    assert out["alerts"][0].startswith("Be seen first") and "Chest pain" in out["alerts"][0] and out["alerts"][1] == "other"
    assert out["proposals"] == [] and "propose_change" not in ai["tools"]
    # resolved: proposals are possible again
    out = review.build(context(problems=[problem("chest pain", ["Chest pain"], "2026-12-29")]), {}, [], TODAY)
    assert out["alerts"] == [] and out["proposals"] and "propose_change" in ai["tools"]


def test_no_ticks_is_not_known_whatever_the_ai_says(ai):
    ctx = context()
    ctx["progress"]["active_days"] = 0
    assert "not known" in review.build(ctx, {}, [], TODAY)["not_known"][0]


def test_a_line_with_a_made_up_number_is_dropped(ai):
    ai["summary"] = review.Summary(going_well=["BP fell by 37 mmHg.", "**Walking** is regular."], not_going_well=[], not_known=[])
    assert review.build(context(), {}, [], TODAY)["going_well"] == ["Walking is regular."]


@pytest.mark.parametrize("step", ["ask_with_tools", "ask_structured"])
def test_an_ai_failure_is_unavailable_and_nothing_is_made_up(ai, monkeypatch, step):
    def down(*args, **kwargs):
        raise RuntimeError("no key")
    monkeypatch.setattr(review, step, down)
    with pytest.raises(nodes.AgentUnavailable):
        review.build(context(), {}, [], TODAY)


def test_the_tool_calls_are_limited(monkeypatch):
    calls = []

    def ask(system, messages, tools, answer_now=False):
        calls.append(answer_now)
        return AIMessage(content="DONE") if answer_now else AIMessage(content="", tool_calls=[
            {"name": "get_visits", "args": {}, "id": str(len(calls))}])
    monkeypatch.setattr(review, "ask_with_tools", ask)
    messages = review._look("S", {}, context(), {}, review._LOOK_UPS)
    assert sum(isinstance(m, ToolMessage) for m in messages) == review.MAX_TOOL_CALLS and calls[-1] is True


def test_a_proposal_goes_through_the_real_tool(monkeypatch):
    """The review's copy of propose_change gets the patient from the graph, not from the AI."""
    seen = {}

    @contextmanager
    def no_db():
        yield None

    def propose(db, ctx, facts, action, exercise, replacement, reason):
        seen.update(plan=ctx["doctor_plan"]["id"], facts=facts, action=action)
        return {"proposal": change()}

    def ask(system, messages, tools, answer_now=False):
        if isinstance(messages[-1], ToolMessage):
            return AIMessage(content="DONE")
        return AIMessage(content="", tool_calls=[{"name": "propose_change", "id": "1", "args": {
            "action": "remove", "exercise": "Sit to Stand", "reason": "Missed."}}])
    monkeypatch.setattr(chat_tools, "_session", no_db)
    monkeypatch.setattr(chat_tools, "propose_change", propose)
    monkeypatch.setattr(review, "ask_with_tools", ask)
    messages = review._look("S", {}, context(), {"age": 57}, [*review._LOOK_UPS, review._PROPOSE])
    assert review.proposals(messages, 2)[0]["activity_type"] == "sit_to_stand"
    assert seen == {"plan": "plan-1", "facts": {"age": 57}, "action": "remove"}
    assert "At most 3 in a review" in review._PROPOSE.description
    assert "One\n    change per answer" not in review._PROPOSE.description  # the chat's own limit


def test_proposals_one_per_exercise_at_most_three():
    out = review.proposals([result(change("walk", "lower_dose")), result(None), result(change("walk"))], 5)
    assert [(p["activity_type"], p["action"], p["from_review"]) for p in out] == [("walk", "remove", True)]
    assert len(review.proposals([result(change(k)) for k in "abcd"], 5)) == 3


def test_proposals_never_bring_in_one_exercise_twice_or_overfill_the_plan():
    twice = [result(change("walk", "replace", "march")), result(change("sit_to_stand", "replace", "march"))]
    assert len(review.proposals(twice, 5)) == 1
    adds = [result(change("a", "add", "a")), result(change("b", "add", "b"))]
    assert len(review.proposals(adds, plan_store.MAX_EXERCISES - 1)) == 1


# ── The rules on today's record ──────────────────────────────────

@pytest.fixture
def ref(db):
    r = load_reference(db)
    r.aliases = [ConditionAlias(source="text", phrase="htn", code="bp_any"),
                 ConditionAlias(source="text", phrase="knee pain", code="arthritis_knee")]
    r.warnings = [WarningComplaint(phrase="chest pain", label="Chest pain")]
    return r


def record(*visits):
    return {"doctor_plan": context()["doctor_plan"], "patient": {"age": 57, "sex": "M"}, "visits": list(visits), "vital_flags": [], "alerts": {"emergencies": []},
            "conditions": {"doctor_recorded": [], "long_term_conditions": [], "health_history": []},
            "body": {"bmi": 24, "measured_on": "2026-10-10"},
            "assessment": {"codes": ["bp_controlled"], "conditions": [], "severe_reasons": [], "concerns": [],
                           "readings": {"bp": {"sys": 128, "dia": 80, "date": "2026-10-10"}},
                           "assessed_on": "2026-12-01T10:00"}}


def visit(day, bp, diagnosis="HTN", complaint=None):
    return {"date": day, "complaint": complaint, "diagnosis_provisional": diagnosis, "vitals": {"bp": bp}}


def facts_of(db, ref, ctx):
    return nodes.programme(db, ctx, ref, rule_findings(ctx, ref, TODAY), ctx["assessment"], TODAY)[3]


def test_a_reading_after_the_assessment_counts(db, ref):
    ctx = record(visit("2026-12-28", "172/104"), visit("2026-09-01", "128/80"))  # BP is averaged over 90 days
    facts = facts_of(db, ref, ctx)
    assert facts["readings"]["bp"]["sys"] == 128  # what the chat's tools would use
    alerts = nodes.refresh(db, ctx, facts, ref, TODAY)
    assert facts["readings"]["bp"]["sys"] > 140 and "bp_controlled" in facts["codes"]
    assert "BP not under control" in alerts[0] and "a doctor must write" in alerts[1]
    # walking stays, strength isn't advised: the doctor is told which exercise it is
    assert "not advised on today's record: Sit to Stand." in alerts[2] and "172/104" in alerts[2]
    out = chat_tools.propose_change(db, ctx, {**facts, "removed": []}, "add", "Calf Raise")
    assert "A doctor must write" in out["error"]  # and no new exercise is proposed


def test_a_new_condition_is_told_and_counts(db, ref):
    ctx = record(visit("2026-12-28", "126/80", "HTN, knee pain"))
    facts = facts_of(db, ref, ctx)
    alerts = nodes.refresh(db, ctx, facts, ref, TODAY)
    assert "arthritis_knee" in facts["codes"] and "not in the last assessment (2026-12-01)" in alerts[0]


def test_nothing_new_gives_no_alert_and_drops_nothing(db, ref):
    ctx = record(visit("2026-12-28", "126/80"))
    ctx["assessment"]["codes"] = ["bp_controlled", "skin_fungal"]  # the AI found the second one
    facts = facts_of(db, ref, ctx)
    assert nodes.refresh(db, ctx, facts, ref, TODAY) == []
    assert facts["codes"] == ["bp_controlled", "skin_fungal"]


def test_a_new_warning_complaint_means_a_doctor_writes_the_plan(db, ref):
    ctx = record(visit("2026-12-28", "126/80", complaint="chest pain"))
    facts = facts_of(db, ref, ctx)
    alerts = nodes.refresh(db, ctx, facts, ref, TODAY)
    assert facts["doctor_writes"] and any("a doctor must write" in a for a in alerts)


def test_a_milder_twin_is_nothing_new(db, ref):
    """The assessment's AI said BP isn't under control; the rules alone say it is."""
    ctx = record(visit("2026-12-28", "126/80"))
    ctx["assessment"]["codes"] = ["high_bp"]
    facts = facts_of(db, ref, ctx)
    assert nodes.refresh(db, ctx, facts, ref, TODAY) == [] and facts["codes"] == ["high_bp"]


def test_the_chat_is_told_what_is_new(db, ref):
    ctx = record(visit("2026-12-28", "172/104"), visit("2026-09-01", "128/80"))
    ctx["since_assessment"] = nodes.refresh(db, ctx, facts_of(db, ref, ctx), ref, TODAY)
    system = nodes._system({"context": ctx})
    assert "NEW_SINCE_ASSESSMENT" in system and "not advised on today's record: Sit to Stand." in system
    assert "NEW_SINCE_ASSESSMENT" not in nodes._system({"context": {**ctx, "since_assessment": []}})


# ── The weeks, sorted by code (30 Dec: the AI called 1 of 3 "going well") ──

def week(n, start, finished, **days):
    return {"week": n, "from": start, "to": start, "finished": finished,
            "exercises": [{"exercise": k, "done_days": d, "due_days": due} for k, (d, due) in days.items()]}


def test_code_says_what_was_done_and_leaves_the_current_week_out():
    weeks = [week(3, "2026-12-24", False, Walking=(0, 4)), week(2, "2026-12-17", True, Walking=(4, 5), Squat=(1, 3), Breathing=(0, 7))]
    out = review.finished_weeks({"weeks": weeks}, {})
    assert [w["week"] for w in out] == [2]
    assert [x["result"] for x in out[0]["exercises"]] == ["done", "partly done", "missed"]


def test_an_exercise_added_later_is_not_missed_before_that():
    weeks = [week(2, "2026-12-17", True, Marching=(0, 5), Walking=(5, 5)), week(1, "2026-12-10", True, Marching=(0, 5))]
    out = review.finished_weeks({"weeks": weeks}, {"Marching": "2026-12-16"})
    assert [[x["exercise"] for x in w["exercises"]] for w in out] == [["Marching", "Walking"], []]


def test_the_ai_is_told_what_came_in_and_went_out():
    start = review.opening(context(plan_changes={"added": {"Walking": "2026-12-30"}, "taken_out": {"Squat": "2026-12-30"}}), TODAY, [])
    assert start["added_later"] == {"Walking": "2026-12-30"} and start["taken_out"] == {"Squat": "2026-12-30"}
    assert [x["exercise"] for x in start["progress"]["weeks"][0]["exercises"]] == ["Sit to Stand"]


def test_the_plan_edits_say_what_came_in_and_went_out(db):
    def items(*kinds):
        return [{"activity_type": k, "name": k.title()} for k in kinds]
    plan = approved(db, "p1", TODAY - timedelta(days=20))
    plan.exercises = items("squat", "march")
    for day, was, then in ((5, ("walk", "squat"), ("squat",)), (0, ("squat",), ("squat", "march"))):
        db.add(PlanEdit(plan_id=plan.id, patient_id="p1", before={"exercises": items(*was)}, after={"exercises": items(*then)},
                        changes=[], by="portal", created_at=at(TODAY - timedelta(days=day))))
    db.flush()
    assert progress.plan_changes(db, plan) == {"added": {"March": "2026-12-30"}, "taken_out": {"Walk": "2026-12-25"}}


# ── Saved reviews and what is due ────────────────────────────────

def at(day):
    return datetime.combine(day, datetime.min.time(), timezone.utc) + timedelta(hours=9)


def approved(db, patient, day, plan_id=None):
    p = Plan(id=plan_id or f"plan-{patient}", patient_id=patient, doctor_id="d", instructions="x", exercises=[], created_at=at(day))
    db.add(p)
    db.flush()
    return p


def reviewed(db, plan, day):
    row = reviews.save(db, plan.patient_id, plan.id, {"going_well": ["Fine."], "proposals": [change()]})
    row.created_at = at(day)
    db.flush()


def test_a_plan_is_due_28_days_after_approval_and_again_after_a_review(db):
    plan = approved(db, "p1", TODAY - timedelta(days=28))
    assert reviews.for_patient(db, "p1", TODAY)["due"] is True
    assert [x["patient_id"] for x in reviews.due(db, TODAY)] == ["p1"]
    assert reviews.due(db, TODAY - timedelta(days=1)) == []
    reviewed(db, plan, TODAY)
    out = reviews.for_patient(db, "p1", TODAY)
    assert out["due"] is False and out["due_on"] == (TODAY + timedelta(days=28)).isoformat()
    assert out["reviews"][0]["going_well"] == ["Fine."] and out["reviews"][0]["not_known"] == []
    assert reviews.due(db, TODAY) == []
    assert [x["patient_id"] for x in reviews.due(db, TODAY + timedelta(days=28))] == ["p1"]


def test_only_the_current_plan_counts_longest_waiting_first(db):
    old = approved(db, "p1", TODAY - timedelta(days=90), "old")
    approved(db, "p1", TODAY - timedelta(days=30), "new")
    reviewed(db, old, TODAY - timedelta(days=40))
    approved(db, "p2", TODAY - timedelta(days=60))
    approved(db, "p3", TODAY - timedelta(days=60))
    approved(db, "p3", TODAY - timedelta(days=3), "p3-new")
    assert [(x["patient_id"], x["plan_id"]) for x in reviews.due(db, TODAY)] == [("p2", "plan-p2"), ("p1", "new")]


def test_a_patient_with_a_draft_waiting_is_not_listed_twice(db):
    a = Assessment(id="a1", patient_id="p1", doctor_id="d", severity="mild", ai_status="ok", age=57, sex="MALE", problem="BP")
    done = PlanProposal(id="pr1", patient_id="p1", assessment_id="a1", kind="starter", source="ai", status="approved",
                        instructions="x", reason="")
    db.add_all([a, done])
    plan = approved(db, "p1", TODAY - timedelta(days=40))
    plan.proposal_id = "pr1"
    db.flush()
    row = reviews.due(db, TODAY)[0]
    assert (row["age"], row["sex"], row["problem"]) == (57, "MALE", "BP")
    db.add(PlanProposal(patient_id="p1", assessment_id="a1", kind="update", source="ai", instructions="x", reason=""))
    db.flush()
    assert reviews.due(db, TODAY) == []


def test_no_plan_no_review(db, monkeypatch):
    @contextmanager
    def same_db():
        yield db
    monkeypatch.setattr(review, "session", same_db)
    with pytest.raises(review.NoPlan):
        review.run("nobody")
    assert reviews.for_patient(db, "nobody", TODAY) == {"reviews": [], "due_on": None, "due": False}


def test_a_review_is_saved_for_the_plan_it_reviewed(db, ai, monkeypatch):
    @contextmanager
    def same_db():
        yield db
    approved(db, "p1", TODAY - timedelta(days=28), "plan-1")
    before = json.dumps(context()["doctor_plan"])
    ctx = context()
    monkeypatch.setattr(review, "session", same_db)
    monkeypatch.setattr(nodes, "load_context", lambda state: {"context": ctx, "facts": {"doctor_writes": []}})
    review.run("p1")
    saved = reviews.for_patient(db, "p1", TODAY)["reviews"][0]
    assert saved["plan_id"] == "plan-1" and saved["looked_up"] == ["the last visit"]
    assert json.dumps(ctx["doctor_plan"]) == before
