"""Removal reasons (fix 24): a doctor's Remove is logged on save; 3+ removals
across patients mark an exercise; this patient's removals stay out of their drafts."""
from agent import draft, switch
from agent.draft import build_draft
from agent.switch import AISwitch
from store import removals
from store.models import Assessment

PATIENT = {"age": 45, "sex": "F", "bmi": 24.0}
PLAN = ["walk", "sit_to_stand", "wall_pushup", "single_leg_stand", "slow_breathing"]


def assessment(codes):
    return {"id": "assessment-1", "codes": codes, "severity": "moderate", "severe_reasons": [],
            "problem": "knee pain on walking", "body_area": "knee", "concerns": [],
            "conditions": [{"code": c, "name": c} for c in codes]}


def ex(*kinds):
    return [{"activity_type": k} for k in kinds]


def ai_down(*_):
    raise TimeoutError("no answer")


def remove(db, patient, kind, reason=""):
    return removals.log(db, patient, ex(kind), [], [{"activity_type": kind, "reason": reason}])


def test_only_an_exercise_that_left_the_plan_is_logged(db):
    rows = removals.log(db, "p1", ex("walk", "sit_to_stand", "wall_pushup"), ex("walk", "wall_pushup"),
                        [{"activity_type": "sit_to_stand", "reason": "  knee   pain "},
                         {"activity_type": "walk", "reason": "still in the plan"},
                         {"activity_type": "glute_bridge", "reason": "never in the plan"}])
    assert [(r.activity_type, r.reason) for r in rows] == [("sit_to_stand", "knee pain")]


def test_an_empty_reason_is_fine(db):
    (row,) = remove(db, "p1", "sit_to_stand")
    assert row.reason == ""


def test_the_mark_comes_at_the_third_removal_across_patients(db):
    remove(db, "p1", "glute_bridge", "can't get on the floor")
    remove(db, "p2", "glute_bridge", "can't get on the floor")
    assert removals.marked(db) == []
    remove(db, "p3", "glute_bridge", "knee pain")
    (m,) = removals.marked(db)
    assert (m["activity_type"], m["removals"], m["patients"]) == ("glute_bridge", 3, 3)
    assert removals.reasons_text(m) == "can't get on the floor ×2, knee pain"


def test_back_in_the_current_plan_it_is_no_longer_left_out(db):
    remove(db, "p1", "sit_to_stand", "knee pain")
    assert removals.for_patient(db, "p1")["sit_to_stand"]["reason"] == "knee pain"
    assert removals.for_patient(db, "p1", ex("sit_to_stand")) == {}
    assert removals.for_patient(db, "p2") == {}


def test_the_patients_removed_exercise_stays_out_of_their_next_draft_only(db):
    a = assessment(["chronic_back_pain"])
    first = build_draft(db, "p1", a, PATIENT, ask_ai=ai_down)
    gone = first.exercises[1]["activity_type"]
    remove(db, "p1", gone, "knee pain")
    again = build_draft(db, "p1", a, PATIENT, ask_ai=ai_down)
    assert gone not in [x["activity_type"] for x in again.exercises]
    assert "Removed by a doctor" not in again.reason + again.reason_details  # shown in its own box, not here
    other = build_draft(db, "p2", a, PATIENT, ask_ai=ai_down)
    assert gone in [x["activity_type"] for x in other.exercises]


def test_the_draft_ai_is_told_which_exercises_doctors_often_remove(db, monkeypatch):
    for p in ("p1", "p2", "p3"):
        remove(db, p, "glute_bridge", "knee pain")
    got = {}

    def fake(prompt, _user, _schema):
        got["prompt"] = prompt
        raise TimeoutError("stop here")

    monkeypatch.setattr(draft, "ask_structured", fake)
    build_draft(db, "p9", assessment(["chronic_back_pain"]), PATIENT)
    assert "OFTEN REMOVED" in got["prompt"]
    assert "Glute Bridge (glute_bridge): removed 3 times for 3 patients; reasons: knee pain ×3" in got["prompt"]


def test_the_switch_skips_the_patients_removed_exercise_and_tells_the_ai(db):
    db.add(Assessment(patient_id="p1", doctor_id="portal", codes=["bp_controlled"], conditions=[],
                      severity="moderate", ai_status="ok", age=50, sex="M", bmi=25.0,
                      readings={"bp": {"sys": 128.0, "dia": 82.0, "date": "2026-12-01"}}))
    db.flush()
    seen = {}

    def ai(about):
        seen.clear()
        seen.update(about)
        return AISwitch(replacement=about["options"][0]["activity_type"], reason="Same job.")

    top = switch.suggest(db, "p1", "sit_to_stand", PLAN, ["bp_controlled"], [], ai)["exercise"]["activity_type"]
    remove(db, "p1", top, "knee pain")
    for p in ("q1", "q2", "q3"):
        remove(db, p, "glute_bridge", "can't get on the floor")
    switch.suggest(db, "p1", "sit_to_stand", PLAN, ["bp_controlled"], [], ai)
    assert top not in [o["activity_type"] for o in seen["options"]]
    assert any(line.startswith("Glute Bridge") for line in seen["often_removed"])


def test_the_switch_skips_an_exercise_removed_but_not_saved_yet(db):
    """2026-12-29: Remove is logged only on save; until then the editor sends it."""
    ask = lambda about: AISwitch(replacement=about["options"][0]["activity_type"], reason="Same job.")
    top = switch.suggest(db, "p1", "sit_to_stand", PLAN, ["bp_controlled"], [], ask)["exercise"]["activity_type"]
    out = switch.suggest(db, "p1", "sit_to_stand", PLAN, ["bp_controlled"], [], ask, removed=[top])
    assert out["source"] == "ai" and out["exercise"]["activity_type"] != top
    assert removals.for_patient(db, "p1") == {}
