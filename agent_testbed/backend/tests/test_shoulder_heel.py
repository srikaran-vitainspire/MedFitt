"""Shoulder and heel pain (research/SHOULDER_AND_HEEL.md, 2026-12-17): two
supported conditions with their own exercises. Shoulder and foot exercises
are offered only to those patients (as hand exercises are), and take one
place of the plan: shoulder the upper-body place, foot the balance place.
Also the research lines added for the rarer conditions (research/OTHER_CONDITIONS.md)."""
from datetime import date

import pytest
from sqlalchemy import select

from agent.conditions import load_reference, rule_findings
from agent.routing import finalize
from store import plans
from store.models import Condition, ConditionAlias, Exercise, SafetyRule, WarningComplaint
from store.seed import _aliases, _from_csv, _rows
from tests.test_balance_slot import slots

TODAY = date(2026, 12, 17)
SHOULDER = {"pendulum", "wall_climb", "cross_body_stretch", "shoulder_squeeze"}
FOOT = {"plantar_stretch", "foot_roll"}


@pytest.fixture
def ref(db):
    ref = load_reference(db)
    ref.aliases = [ConditionAlias(**a) for a in _aliases(_from_csv()[0])]
    ref.warnings = [WarningComplaint(phrase=r["phrase"].strip().lower(), label=r["label"],
                                     stops=r["stops"].strip().lower() != "no")
                    for r in _rows("warning_complaints.csv")]
    return ref


def context(diagnosis):
    return {"visits": [{"date": "2026-12-01", "diagnosis_provisional": diagnosis, "complaint": None, "vitals": {}}],
            "vital_flags": [], "alerts": {"emergencies": []}, "vitals_recent": [],
            "conditions": {"doctor_recorded": [], "long_term_conditions": [], "health_history": []},
            "body": {"bmi": 24.0, "measured_on": "2026-12-01"}, "patient": {"age": 45, "sex": "FEMALE"}}


# ── Aliases: no longer "doctor decides" ─────────────────────────────────────

@pytest.mark.parametrize("text,code", [("Frozen shoulder", "shoulder_pain"), ("Periarthritis shoulder", "shoulder_pain"),
                                       ("Rt shoulder pain", "shoulder_pain"), ("Adhesive capsulitis", "shoulder_pain"),
                                       ("Plantar fasciitis", "heel_pain"), ("Heel pain", "heel_pain"),
                                       ("Calcaneal spur", "heel_pain")])
def test_wording_maps_to_a_supported_condition(ref, text, code):
    out = finalize(context(text), ref, rule_findings(context(text), ref, TODAY), {"severity": "mild", "problem": "x"},
                   [], TODAY)
    assert {c["code"] for c in out["conditions"]} == {code} and out["severity"] != "severe"


def test_ankle_pain_still_goes_to_the_doctor(ref):
    assert {f.code for f in rule_findings(context("Ankle pain"), ref, TODAY).findings} == {"other_unlisted"}


def test_both_conditions_are_supported_with_a_full_grid(db):
    every = set(db.scalars(select(Exercise.activity_type)))
    assert len(every) == 64
    for code in ("shoulder_pain", "heel_pain"):
        assert db.get(Condition, code).bucket == "supported"
        rules = list(db.scalars(select(SafetyRule).where(SafetyRule.condition_code == code)))
        assert {r.activity_type for r in rules} == every
        assert sorted(r.usefulness_rank for r in rules) == list(range(1, 65)), code


def test_heel_pain_avoids_running_and_eases_walking(db):
    rules = {r.activity_type: r for r in db.scalars(select(SafetyRule).where(SafetyRule.condition_code == "heel_pain"))}
    assert rules["running"].verdict == "avoid"
    assert rules["walk"].verdict == "modify" and "supportive shoes" in rules["walk"].note


# ── Only for those patients ─────────────────────────────────────────────────

def test_shoulder_and_foot_exercises_only_for_those_patients(db):
    allowed = {e["activity_type"] for e in plans.candidates(db, ["bp_controlled"], 45, 24.0)[0]}
    assert not (SHOULDER | FOOT) & allowed
    assert SHOULDER <= {e["activity_type"] for e in plans.candidates(db, ["shoulder_pain"], 45, 24.0)[0]}
    assert FOOT <= {e["activity_type"] for e in plans.candidates(db, ["heel_pain"], 45, 24.0)[0]}


def test_the_reason_a_shoulder_exercise_is_not_offered(db):
    assert ("Shoulder exercises are offered only for shoulder pain (a doctor can still add them)."
            in plans.left_out_reasons(db, "pendulum", ["bp_controlled"], 45, 24.0))


# ── Their place in the plan ─────────────────────────────────────────────────

def test_shoulder_takes_the_upper_body_place(db):
    s = slots(db, ["shoulder_pain"], [], 45, 24.0)
    assert "upper-body strength" not in s and s["shoulder"][0] == "pendulum"
    assert set(s["shoulder"]) <= SHOULDER and "balance" in s


def test_heel_takes_the_balance_place(db):
    s = slots(db, ["heel_pain"], [], 45, 24.0)
    assert "balance" not in s and s["foot"][0] == "plantar_stretch"
    assert "upper-body strength" in s and "calf_raise" in s["leg strength"]


def test_heel_as_main_condition_also_takes_that_place(db):
    s = slots(db, ["heel_pain", "bp_controlled"], ["heel_pain"], 45, 24.0)
    assert plans.MAIN_SLOT not in s and s["foot"][0] == "plantar_stretch"


def test_hand_and_shoulder_together(db):
    s = slots(db, ["hand_pain", "shoulder_pain"], [], 45, 24.0)
    assert "hand" in s and "shoulder" in s  # hand the upper-body place, shoulder the balance place
    assert "upper-body strength" not in s and "balance" not in s


def test_targeted_exercises_never_fill_other_places(db):
    s = slots(db, ["bp_controlled", "arthritis_knee"], ["bp_controlled"], 45, 24.0)
    assert not any((SHOULDER | FOOT) & set(v) for v in s.values())


# ── Research lines ──────────────────────────────────────────────────────────

LINES = list(_rows("exercise_benefits.csv"))


@pytest.mark.parametrize("code", ["shoulder_pain", "heel_pain", "pcos", "gout", "bursitis", "carpal_tunnel",
                                  "sprain_strain", "herniated_disk", "degenerative_disc", "spinal_stenosis",
                                  "spondylosis"])
def test_every_condition_has_research_lines(code):
    assert any(r["condition_code"] == code for r in LINES)


def test_no_research_line_on_an_avoided_exercise(db):
    avoid = {(r.condition_code, r.activity_type) for r in db.scalars(select(SafetyRule).where(SafetyRule.verdict == "avoid"))}
    assert not [r for r in LINES if (r["condition_code"], r["activity_type"]) in avoid]


def test_why_this_draft_says_which_place_was_taken(db):
    from agent.draft import body_slot_lines
    allowed, _ = plans.candidates(db, ["heel_pain"], 45, 24.0)
    shape = plans.plan_shape([], 45, 24.0)
    exercises = plans.balanced_plan(allowed, shape=shape)
    assert body_slot_lines(allowed, shape, exercises) == [
        "Sole-of-foot Stretch in place of a balance exercise (standing on one leg loads the heel). Add one if you want it."]
    allowed, _ = plans.candidates(db, ["bp_controlled"], 45, 24.0)
    assert body_slot_lines(allowed, shape, plans.balanced_plan(allowed, shape=shape)) == []


# ── 2026-12-17, 011f5bcd retest ─────────────────────────────────────────────

def test_sole_stretch_keeps_its_10_second_hold_at_60(db):
    """At 60+ doses go one step lower, but a 5-second hold is too short to stretch the sole."""
    older = {e["activity_type"]: e for e in plans.candidates(db, ["heel_pain"], 62, 24.0)[0]}
    younger = {e["activity_type"]: e for e in plans.candidates(db, ["heel_pain"], 45, 24.0)[0]}
    assert older["plantar_stretch"]["amount"] == younger["plantar_stretch"]["amount"] == 10
    assert older["calf_raise"]["amount"] < younger["calf_raise"]["amount"]  # the others still step down


def test_a_modify_exercise_is_not_called_safe_for_the_main_condition(db):
    from agent.draft import why_parts
    allowed = {e["activity_type"]: e for e in plans.candidates(db, ["bp_controlled", "heel_pain"], 62, 24.0)[0]}
    labels = {"bp_controlled": "BP", "heel_pain": "Heel"}
    walk = why_parts(allowed["walk"], None, ["bp_controlled", "heel_pain"], labels, main=["heel_pain"])
    assert walk == ["Heel: allowed with care (see the note), not aimed at it"]
    push = why_parts(allowed["wall_pushup"], None, ["bp_controlled", "heel_pain"], labels, main=["heel_pain"])
    assert push == ["Heel: safe for it, but not aimed at it"]


# ── 2026-12-17, bd8b445c retest (hand, shoulder, back pain and spondylosis) ─

def test_hand_and_shoulder_why_lines_give_each_its_own_reason(db):
    from agent.draft import body_slot_lines
    allowed, _ = plans.candidates(db, ["hand_pain", "shoulder_pain"], 45, 24.0)
    shape = plans.plan_shape([], 45, 24.0)
    lines = body_slot_lines(allowed, shape, plans.balanced_plan(allowed, shape=shape))
    assert len(lines) == 2
    assert "(Wall Push-up puts weight on the hands)" in lines[0]
    assert "in place of a balance exercise (the upper-body place went to the hand exercise)" in lines[1]


def test_the_same_note_from_two_conditions_shows_once(db):
    pendulum = next(e for e in plans.candidates(db, ["shoulder_pain", "chronic_back_pain", "spondylosis"], 45, 24.0)[0]
                    if e["activity_type"] == "pendulum")
    assert pendulum["notes"].count("Lean on a table") == 1


def test_spondylosis_and_back_pain_have_different_labels():
    assert plans.WHY_LABELS["spondylosis"] != plans.WHY_LABELS["chronic_back_pain"]
