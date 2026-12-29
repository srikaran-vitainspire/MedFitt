"""The suggested change when a patient reports a problem with an exercise
(agent/issue_advice.py, 2026-12-10): rules first, the AI picks from what the
rules allow, code checks it. The AI is a fake here: nothing is called."""
from datetime import date

import pytest

from agent import issue_advice
from agent.conditions import load_reference
from agent.issue_advice import AIIssueAdvice
from store import plans, progress, removals
from store.models import Assessment, ConditionAlias, Exercise, PlanProposal, WarningComplaint
from store.seed import _aliases, _from_csv, _rows

TODAY = date(2026, 12, 10)
BP = {"bp": {"sys": 128.0, "dia": 82.0, "date": "2026-12-01"}}


@pytest.fixture
def ref(db):
    ref = load_reference(db)
    ref.aliases = [ConditionAlias(**a) for a in _aliases(_from_csv()[0])]
    ref.warnings = [WarningComplaint(phrase=r["phrase"].strip().lower(), label=r["label"],
                                     stops=(r.get("stops") or "yes").strip().lower() != "no")
                    for r in _rows("warning_complaints.csv")]
    return ref


def setup(db, items, codes=("bp_controlled",), age=50, bmi=25.0):
    db.add(Assessment(patient_id="p1", doctor_id="portal", codes=list(codes), conditions=[], severity="moderate",
                      ai_status="ok", age=age, sex="M", bmi=bmi, readings=BP))
    p = PlanProposal(patient_id="p1", kind="starter", source="ai", instructions="draft", exercises=[],
                     reason="", conditions=list(codes))
    db.add(p)
    db.flush()
    return plans.approve(db, p, "portal", "Once a day.", plans.doctor_exercises(db, items), None)


WALK = {"activity_type": "walk", "sets": 1, "amount": 10, "notes": "", "days_per_week": 5}
SIT = {"activity_type": "sit_to_stand", "sets": 2, "amount": 8, "notes": ""}
PUSH = {"activity_type": "wall_pushup", "sets": 2, "amount": 8, "notes": ""}


def report(db, plan, kind, note):
    return progress.report_issue(db, plan, kind, note, TODAY)


def never(_about):
    raise AssertionError("the AI must not be called")


def answer(**kw):
    return lambda about: AIIssueAdvice(**{"reason": "Fine.", "ask": "Where is the pain?", **kw})


# ── Rules before the AI ─────────────────────────────────────────────────────

def test_a_warning_sign_stops_and_suggests_nothing(db, ref):
    plan = setup(db, [WALK, SIT])
    out = issue_advice.suggest(db, report(db, plan, "walk", "chest pain while walking"), plan, never, ref)
    assert out["status"] == "warning" and out["signs"] == ["Chest pain"]
    assert "exercise" not in out and "be seen" in out["reason"]


def test_warning_signs_are_found_in_the_note(ref):
    assert set(issue_advice.warning_signs(ref, "I feel dizziness and I am breathless")) == {"Dizziness", "Breathlessness"}
    assert issue_advice.warning_signs(ref, "my knee hurts") == []


def test_the_note_points_to_a_condition(ref):
    assert issue_advice.note_codes(ref, "pain in the knee when I stand up") == ["arthritis_knee"]
    assert issue_advice.note_codes(ref, "knee pain") == ["arthritis_knee"]  # the clinic's wording (alias)
    assert issue_advice.note_codes(ref, "my back hurts") == ["chronic_back_pain"]
    assert issue_advice.note_codes(ref, "the knee exercise is boring") == []  # no pain word: nothing


def test_a_refer_problem_goes_to_the_doctor(db, ref):
    plan = setup(db, [WALK, PUSH])
    out = issue_advice.suggest(db, report(db, plan, "wall_pushup", "pain in my ankle"), plan, never, ref)  # shoulder: supported since 2026-12-17
    assert out["status"] == "doctor" and out["action"] == "pause" and "exercise" not in out


# ── The AI's answer, checked ────────────────────────────────────────────────

def test_the_ai_replaces_with_an_allowed_exercise(db, ref):
    plan = setup(db, [WALK, SIT])
    seen = {}

    def ai(about):
        seen.update(about)
        return AIIssueAdvice(action="replace", replacement=about["options"][0]["activity_type"],
                             reason="Knee pain: a knee-friendly option.", ask="Is the knee swollen?")
    out = issue_advice.suggest(db, report(db, plan, "sit_to_stand", "pain in the knee when standing up"), plan, ai, ref)
    assert seen["new_problem_in_note"] == ["Knee pain"]
    assert all(o["activity_type"] not in ("walk", "sit_to_stand") for o in seen["options"])  # never one in the plan
    assert seen["options"][0]["type"] == "strength"  # the same type first
    assert (out["status"], out["source"], out["action"]) == ("ok", "ai", "replace")
    assert out["exercise"]["activity_type"] == seen["options"][0]["activity_type"]
    assert out["found"] == ["Knee pain"] and out["ask"] == "Is the knee swollen?"
    # The replacement is allowed with the knee problem added.
    allowed = {e["activity_type"] for e in plans.candidates(db, ["bp_controlled", "arthritis_knee"], 50, 25.0, BP)[0]}
    assert out["exercise"]["activity_type"] in allowed


def test_a_replacement_that_isnt_an_option_falls_back_to_the_rules(db, ref):
    plan = setup(db, [WALK, SIT])
    out = issue_advice.suggest(db, report(db, plan, "sit_to_stand", "too hard"), plan,
                               answer(action="replace", replacement="running"), ref)
    assert out["source"] == "rules" and out["action"] == "lower_dose"  # still allowed: one step easier
    assert out["exercise"]["amount"] < 8 or out["exercise"]["sets"] < 2


def test_when_the_ai_fails_the_rules_suggest(db, ref):
    def broken(_about):
        raise RuntimeError("no key")
    plan = setup(db, [WALK, SIT])
    out = issue_advice.suggest(db, report(db, plan, "sit_to_stand", "too tiring"), plan, broken, ref)
    assert out["source"] == "rules" and out["action"] == "lower_dose"
    assert out["from"] == {"sets": 2, "amount": 8}


def test_an_exercise_no_longer_allowed_is_replaced_not_kept(db, ref):
    stretch = {"activity_type": "hamstring_stretch", "sets": 2, "amount": 15, "notes": ""}
    plan = setup(db, [WALK, stretch])
    note = "my slip disc pain came back with this stretch"  # slip disc: the grid avoids this stretch
    out = issue_advice.suggest(db, report(db, plan, "hamstring_stretch", note), plan,
                               answer(action="keep"), ref)
    assert out["source"] == "rules" and out["action"] == "replace"
    assert out["exercise"]["activity_type"] != "hamstring_stretch"


def test_a_lower_dose_at_the_lowest_dose_is_refused(db, ref):
    plan = setup(db, [WALK, {"activity_type": "sit_to_stand", "sets": 1, "amount": 1, "notes": ""}])
    issue = report(db, plan, "sit_to_stand", "too hard")
    assert issue_advice.lower_dose(db.get(Exercise, "sit_to_stand"), 1, 1) is None
    out = issue_advice.suggest(db, issue, plan, answer(action="lower_dose"), ref)
    assert out["source"] == "rules" and out["action"] in ("replace", "pause")


def test_a_made_up_number_in_the_reason_is_dropped(db, ref):
    plan = setup(db, [WALK, SIT])
    out = issue_advice.suggest(db, report(db, plan, "sit_to_stand", "too hard"), plan,
                               answer(action="lower_dose", reason="Cuts knee load by 37%."), ref)
    assert out["source"] == "ai" and "37" not in out["reason"] and out["reason"].startswith("Lower Sit to Stand")


def test_pause_is_always_allowed(db, ref):
    plan = setup(db, [WALK, SIT])
    out = issue_advice.suggest(db, report(db, plan, "sit_to_stand", "sudden sharp pain in the knee"), plan,
                               answer(action="pause", reason="Sounds like an injury: pause it."), ref)
    assert (out["source"], out["action"]) == ("ai", "pause") and "exercise" not in out


# ── Saving ──────────────────────────────────────────────────────────────────

def test_the_problem_is_saved_pending_then_the_suggestion_is_added(db, ref, monkeypatch):
    plan = setup(db, [WALK, SIT])
    issue = progress.report_issue(db, plan, "walk", "chest pain", TODAY, warning=["Chest pain"])
    row = progress.issues(db, "p1")[0]
    assert row["warning"] == ["Chest pain"] and row["suggestion_status"] == "pending" and row["suggestion"] is None
    monkeypatch.setattr(issue_advice, "load_reference", lambda _db: ref)
    issue_advice.run(db, issue.id, never)
    row = progress.issues(db, "p1")[0]
    assert row["suggestion_status"] == "done" and row["suggestion"]["status"] == "warning"


def test_a_failed_suggestion_keeps_the_problem(db, monkeypatch):
    plan = setup(db, [WALK, SIT])
    issue = report(db, plan, "walk", "too hard")

    def boom(*_a, **_k):
        raise RuntimeError("database hiccup")
    monkeypatch.setattr(issue_advice, "suggest", boom)
    issue_advice.run(db, issue.id)
    row = progress.issues(db, "p1")[0]
    assert row["suggestion_status"] == "failed" and row["note"] == "too hard"


def test_an_exercise_a_doctor_removed_is_not_offered(db, ref):
    """Fix 24: what a doctor removed for this patient is no replacement option."""
    plan = setup(db, [WALK, SIT])
    issue = report(db, plan, "sit_to_stand", "too hard for me")
    seen = {}

    def ai(about):
        seen["options"] = [o["activity_type"] for o in about["options"]]
        return AIIssueAdvice(action="pause", reason="Fine.", ask="Where is the pain?")

    issue_advice.suggest(db, issue, plan, ai, ref)
    top = seen["options"][0]
    removals.log(db, "p1", [{"activity_type": top}], [], [{"activity_type": top, "reason": "knee pain"}])
    issue_advice.suggest(db, issue, plan, ai, ref)
    assert seen["options"] and top not in seen["options"]
