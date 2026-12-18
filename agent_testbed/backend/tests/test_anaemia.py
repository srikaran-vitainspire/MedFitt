"""Anaemia (research/ANAEMIA.md, 2026-12-17): "Chronic Anaemia" and "anaemia"
in a diagnosis become `anaemia`, a supported condition. The Hb decides how
hard (below 8: no plan; below 10 or not known: no vigorous). A sign of
bleeding stops the draft; age 60+ and a normal latest Hb are lines for the
doctor, never a stop. Uses the real alias file."""
from datetime import date

import pytest
from sqlalchemy import select

from agent.conditions import load_reference, rule_findings
from agent.routing import finalize
from store import plans
from store.models import Condition, ConditionAlias, SafetyRule, WarningComplaint
from store.seed import _aliases, _from_csv, _rows, time_windows
from tests.test_cards import draft

TODAY = date(2026, 12, 17)
BLEEDING = "a sign of bleeding"
AGE_LINE = "needs a check for a bleeding cause"
NORMAL_LINE = "is in the normal range: the anaemia may be treated"


@pytest.fixture
def ref(db):
    ref = load_reference(db)
    ref.aliases = [ConditionAlias(**a) for a in _aliases(_from_csv()[0])]
    ref.warnings = [WarningComplaint(phrase=r["phrase"].strip().lower(), label=r["label"],
                                     stops=r["stops"].strip().lower() != "no")
                    for r in _rows("warning_complaints.csv")]
    ref.windows = {(w["what"], w["counts_from"]): w["days"] for w in time_windows(_from_csv()[0])}
    return ref


def context(visits=(), long_term=(), age=40, sex="FEMALE", vitals=()):
    return {"visits": list(visits), "vital_flags": [], "alerts": {"emergencies": []},
            "vitals_recent": list(vitals),
            "conditions": {"doctor_recorded": [], "long_term_conditions": list(long_term), "health_history": []},
            "body": {"bmi": 24.0, "measured_on": "2026-12-01"}, "patient": {"age": age, "sex": sex}}


def visit(day, diagnosis=None, complaint=None):
    return {"date": day, "diagnosis_provisional": diagnosis, "complaint": complaint, "vitals": {}}


def assess(ctx, ref):
    return finalize(ctx, ref, rule_findings(ctx, ref, TODAY), {"severity": "mild", "problem": "anaemia"}, [], TODAY)


def codes(out):
    return {c["code"] for c in out["conditions"]}


# ── Aliases ─────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("text", ["Anaemia", "Anemia", "Iron deficiency anaemia", "IDA", "Low Hb",
                                  "Microcytic anemia", "Chronic anaemia"])
def test_anaemia_wording_is_anaemia(ref, text):
    assert {f.code for f in rule_findings(context([visit("2026-12-01", text)]), ref, TODAY).findings} == {"anaemia"}


@pytest.mark.parametrize("text", ["Aplastic anaemia", "Sickle cell anemia", "Thalassaemia major",
                                  "Haemolytic anaemia"])
def test_specialist_anaemia_is_a_serious_blood_disorder(ref, text):
    out = assess(context([visit("2026-12-01", text)]), ref)
    assert codes(out) == {"blood_disorder"} and out["severity"] == "severe"
    assert out["severe_reasons"][0].startswith(f"Serious blood disorder needs a doctor: visit 2026-12-01, "
                                               f"diagnosis: \"{text}\"")


def test_blood_disorder_is_refer(db):
    assert db.get(Condition, "blood_disorder").bucket == "refer"


def test_chronic_anaemia_in_the_condition_list_is_no_longer_severe(ref):
    out = assess(context(long_term=["Chronic Anaemia"]), ref)
    assert codes(out) == {"anaemia"} and out["severity"] != "severe"


def test_an_old_diagnosis_still_counts_within_a_year(ref):
    assert "anaemia" in codes(assess(context([visit("2026-03-01", "Anaemia")]), ref))
    assert "anaemia" not in codes(assess(context([visit("2025-11-01", "Anaemia")]), ref))


def test_the_code_is_supported(db):
    assert plans.condition_labels(db, ["anaemia"]) == {"anaemia": "Anaemia"}


# ── Bleeding stops; lines for the doctor ────────────────────────────────────

@pytest.mark.parametrize("complaint", ["Black stools since 3 days", "Blood in stool", "Vomiting blood"])
def test_a_sign_of_bleeding_stops_the_draft(ref, complaint):
    out = assess(context([visit("2026-12-10", "Anaemia", complaint=complaint)], vitals=[
        {"date": "2026-12-10", "hb": 10.5}]), ref)
    assert out["severity"] == "severe" and any(BLEEDING in r for r in out["severe_reasons"])


def test_no_bleeding_line_without_anaemia(ref):
    out = assess(context([visit("2026-12-10", "Gastritis", complaint="Black stools")]), ref)
    assert not any(BLEEDING in r for r in out["severe_reasons"])


def test_age_60_is_a_line_for_the_doctor_not_a_stop(ref):
    out = assess(context([visit("2026-12-01", "Anaemia")], age=64), ref)
    assert out["severity"] != "severe" and any(AGE_LINE in c for c in out["concerns"])
    assert not any(AGE_LINE in c for c in assess(context([visit("2026-12-01", "Anaemia")], age=40), ref)["concerns"])


@pytest.mark.parametrize("sex,hb,line", [("FEMALE", 12.4, True), ("FEMALE", 11.5, False),
                                         ("MALE", 12.4, False), ("MALE", 13.2, True), (None, 12.5, False)])
def test_a_normal_hb_asks_to_cross_it_out(ref, sex, hb, line):
    out = assess(context([visit("2026-12-01", "Anaemia")], sex=sex, vitals=[{"date": "2026-12-01", "hb": hb}]), ref)
    assert any(NORMAL_LINE in c for c in out["concerns"]) == line


# ── Hb decides how hard; grid; plan ─────────────────────────────────────────

def _vigorous(db):
    return {e.activity_type for e in db.scalars(select(plans.Exercise)) if e.intensity == "vigorous"}


def test_no_hb_leaves_vigorous_out_and_asks_for_one(db):
    blocked, lines = plans.reading_limits(db, ["anaemia"], {})
    assert _vigorous(db) and _vigorous(db) <= set(blocked)
    assert any(line.startswith("Hb not known") for line in lines)
    assert "No Hb in the last 180 days: order a Hb, then Generate again." in draft(db, ["anaemia"], {}).ask_first


def test_hb_9_leaves_vigorous_out(db):
    blocked, _ = plans.reading_limits(db, ["anaemia"], {"hb": {"value": 9.0, "date": "2026-12-01"}})
    assert _vigorous(db) <= set(blocked)


def test_hb_7_5_leaves_no_exercise(db):
    blocked, _ = plans.reading_limits(db, ["anaemia"], {"hb": {"value": 7.5, "date": "2026-12-01"}})
    assert set(blocked) == {e.activity_type for e in db.scalars(select(plans.Exercise))}


def test_hb_11_leaves_nothing_out(db):
    assert plans.reading_limits(db, ["anaemia"], {"hb": {"value": 11.0, "date": "2026-12-01"}})[0] == {}


def test_the_grid(db):
    rows = {r.activity_type: r.verdict for r in
            db.scalars(select(SafetyRule).where(SafetyRule.condition_code == "anaemia"))}
    assert len(rows) == 64
    assert {a for a, v in rows.items() if v != "safe"} == {"running", "single_leg_stand", "heel_toe_walk", "glute_bridge", "pendulum", "bottle_row", "step_up",
                                                                      "brisk_walk", "cycling", "tandem_stand"}
    assert set(rows.values()) <= {"safe", "modify"}


def test_the_ask_question_and_the_advice(db):
    p = draft(db, ["anaemia"], {"hb": {"value": 11.0, "date": "2026-12-01"}})
    assert any(q.startswith("Breathless or heart racing on light effort") for q in p.ask_first)
    assert "Get up slowly from sitting or lying down." in p.instructions


def test_no_research_line_for_anaemia():
    assert not [r for r in _rows("exercise_benefits.csv") if r["condition_code"] == "anaemia"]


# ── Anaemia as the main condition: what the exercise works, then "not aimed" ─

def test_not_aimed_alone_keeps_what_the_exercise_works():
    from agent.draft import _why
    labels = {"anaemia": "Anaemia"}
    assert _why({"activity_type": "glute_bridge"}, "leg strength", None, codes=["anaemia"], labels=labels,
                main=["anaemia"]) == ("Leg strength: works the leg muscles used to stand up and walk"
                                      " · Anaemia: safe for it, but not aimed at it")
    assert _why({"activity_type": "walk"}, None, None, codes=["anaemia"], labels=labels, main=["anaemia"]) == \
        "The main exercise of the plan · Anaemia: safe for it, but not aimed at it"


def test_a_research_line_for_the_main_condition_is_unchanged():
    from agent.draft import _why
    e = {"activity_type": "walk", "benefit_by_code": {"bp_controlled": "lowers BP"}}
    assert _why(e, None, None, codes=["bp_controlled"], labels={"bp_controlled": "BP"},
                main=["bp_controlled"]) == "BP: lowers BP"
