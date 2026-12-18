"""Osteoarthritis (research/OSTEOARTHRITIS.md, 2026-12-16): "Osteoarthritis",
"arthritis", "joint pain"… with no joint named (oa_any). A joint named
elsewhere in the record carries it; otherwise `osteoarthritis` (knee and hip
together), at any age. Under 45, age not known, or several joints after a
recent fever: a line for the doctor, never a stop. Uses the real alias file."""
from datetime import date

import pytest
from sqlalchemy import select

from agent.conditions import Finding, load_reference, rule_findings
from agent.routing import finalize
from store import plans
from store.models import Condition, ConditionAlias, Exercise, SafetyRule, WarningComplaint
from store.seed import _aliases, _from_csv, _rows
from tests.test_balance_slot import slots
from tests.test_cards import draft

TODAY = date(2026, 12, 16)
UNUSUAL = "osteoarthritis is unusual under 45"
CHIKUNGUNYA = "could be chikungunya"


@pytest.fixture
def ref(db):
    ref = load_reference(db)
    ref.aliases = [ConditionAlias(**a) for a in _aliases(_from_csv()[0])]
    ref.warnings = [WarningComplaint(phrase=r["phrase"].strip().lower(), label=r["label"],
                                     stops=r["stops"].strip().lower() != "no")
                    for r in _rows("warning_complaints.csv")]
    return ref


def context(visits=(), recorded=(), long_term=(), age=60, vitals=()):
    return {"visits": list(visits), "vital_flags": [], "alerts": {"emergencies": []},
            "vitals_recent": list(vitals),
            "conditions": {"doctor_recorded": [{"name": n} for n in recorded],
                           "long_term_conditions": list(long_term), "health_history": []},
            "body": {"bmi": 24.0, "measured_on": "2026-12-01"}, "patient": {"age": age}}


def visit(day, diagnosis=None, complaint=None):
    return {"date": day, "diagnosis_provisional": diagnosis, "complaint": complaint, "vitals": {}}


def assess(ctx, ref, ai_findings=()):
    return finalize(ctx, ref, rule_findings(ctx, ref, TODAY), {"severity": "mild", "problem": "joint pain"},
                    list(ai_findings), TODAY)


def codes(out):
    return {c["code"] for c in out["conditions"]}


# ── Aliases ─────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("text", ["Osteoarthritis", "Arthritis", "Joint pain", "joints pain", "Arthralgia",
                                  "Polyarthralgia", "DJD", "OA", "OA / OA"])  # "OA" alone: 4 of 6 test patients
def test_unnamed_joint_wording_is_oa_any(ref, text):
    assert {f.code for f in rule_findings(context([visit("2026-12-01", text)]), ref, TODAY).findings} == {"oa_any"}


@pytest.mark.parametrize("text", ["Knee joint pain", "DJD knee", "osteoarthritis knee", "OA knee", "OA knees"])
def test_a_named_joint_still_wins_in_the_same_text(ref, text):
    assert {f.code for f in rule_findings(context([visit("2026-12-01", text)]), ref, TODAY).findings} \
        == {"arthritis_knee"}


@pytest.mark.parametrize("text, code", [("OA hip", "arthritis_hip"), ("Hand OA", "hand_pain")])
def test_oa_with_another_joint_is_that_joint(ref, text, code):
    assert {f.code for f in rule_findings(context([visit("2026-12-01", text)]), ref, TODAY).findings} == {code}


def test_oa_with_a_recent_knee_complaint_is_knee(ref):
    """eb556e6f: dx "OA", complaint "Knee pain" the same day."""
    out = assess(context([visit("2026-12-01", "OA", complaint="Knee pain")]), ref)
    assert codes(out) == {"arthritis_knee"}


# ── Same visit: the joint named with the diagnosis, however old (2026-12-16) ──

def test_an_old_knee_complaint_at_the_oa_visit_names_the_joint(ref):
    """01fcfa6b / 3ed580d8: dx "OA", complaint "Knee pain" at the same visit,
    past the complaint's 183-day limit: still knee."""
    out = assess(context([visit("2025-10-25", "OA", complaint="Knee Pain Chakkar")]), ref)
    assert codes(out) == {"arthritis_knee"}
    assert not any(UNUSUAL in c for c in out["concerns"])


def test_the_doctors_note_at_the_oa_visit_names_the_joint(ref):
    """7a3679d4: the note says "Both knee pain"."""
    v = {**visit("2025-06-30", "OA", complaint="body pain"), "patient_instructions": "Both knee pain"}
    assert codes(assess(context([v]), ref)) == {"arthritis_knee"}


def test_the_note_in_visits_all_names_the_joint(ref):
    """4462bbba, as the API sends it: the rules read visits_all."""
    ctx = context([])
    ctx["visits_all"] = [{"date": "2025-12-06", "diagnosis_provisional": "OA",
                          "complaint": "Weakness, pain in leg, muscle spasm in the legs since 3 month",
                          "patient_instructions": "Plenty of fluid ; Gen weakness, both knee pain"}]
    assert codes(assess(ctx, ref)) == {"arthritis_knee"}


def test_knee_and_hip_at_the_oa_visit_are_both_kept(ref):
    out = assess(context([visit("2025-06-30", "Osteoarthritis", complaint="Knee pain, hip pain")]), ref)
    assert codes(out) == {"arthritis_knee", "arthritis_hip"}


def test_an_old_knee_complaint_at_another_visit_does_not_count(ref):
    out = assess(context([visit("2025-06-30", "OA"), visit("2025-03-01", complaint="Knee pain")]), ref)
    assert codes(out) == {"osteoarthritis"}


def test_an_ai_only_osteoarthritis_never_takes_a_same_visit_joint(ref):
    """The AI's own OA must not turn into the looser knee (the AI may only add)."""
    ctx = context([visit("2025-06-30", "Osteoarthritis"), visit("2025-05-01", "degenerative changes", complaint="Knee pain")])
    out = assess(ctx, ref, [Finding("osteoarthritis", "ai", "visit 2025-05-01, diagnosis", "degenerative changes")])
    assert "arthritis_knee" not in codes(out)


def test_the_code_is_supported(db):
    c = db.get(Condition, "osteoarthritis")
    assert c.bucket == "supported" and c.display_name == "Joint arthritis (joint not recorded)"


# ── Resolving oa_any ────────────────────────────────────────────────────────

def test_recorded_osteoarthritis_with_oa_knee_is_knee_only(ref):
    """The gap: a recorded "Osteoarthritis" used to add a refer code although
    a visit says "OA knee"."""
    out = assess(context([visit("2026-12-01", "OA knee")], recorded=["Osteoarthritis"]), ref)
    assert codes(out) == {"arthritis_knee"} and out["severity"] != "severe"
    knee = next(c for c in out["conditions"] if c["code"] == "arthritis_knee")
    assert any("Osteoarthritis" in line for line in knee["evidence"])  # the recorded line joins the knee


def test_joint_pain_with_a_hand_diagnosis_is_hand(ref):
    out = assess(context([visit("2026-11-01", "Hand pain"), visit("2026-12-01", "joint pain")]), ref)
    assert codes(out) == {"hand_pain"}


def test_osteoarthritis_alone_at_60(ref):
    out = assess(context(long_term=["Osteoarthritis"], age=60), ref)
    assert codes(out) == {"osteoarthritis"} and out["severity"] != "severe"
    assert not any(UNUSUAL in c for c in out["concerns"])


def test_under_45_is_a_line_for_the_doctor_not_a_stop(ref):
    out = assess(context([visit("2026-12-01", "Arthritis")], age=32), ref)
    assert codes(out) == {"osteoarthritis"} and out["severity"] != "severe"
    assert any(c.startswith("Joint pain at 32 with no joint named") and UNUSUAL in c for c in out["concerns"])


def test_age_not_known_is_a_line_for_the_doctor(ref):
    out = assess(context([visit("2026-12-01", "Joint pain")], age=None), ref)
    assert codes(out) == {"osteoarthritis"}
    assert any("the age is not known" in c for c in out["concerns"])


def test_a_knee_only_the_ai_found_never_replaces_osteoarthritis(ref):
    """The AI may only add: knee alone is less strict than knee and hip."""
    ai = Finding("arthritis_knee", "ai", "visit 2026-12-01, diagnosis", "Arthritis")
    out = assess(context([visit("2026-12-01", "Arthritis")]), ref, [ai])
    assert {"osteoarthritis", "arthritis_knee"} <= codes(out)


def test_an_ai_osteoarthritis_joins_the_knee(ref):
    ai = Finding("osteoarthritis", "ai", "visit 2026-12-01, diagnosis", "OA knee")
    out = assess(context([visit("2026-12-01", "OA knee")]), ref, [ai])
    assert codes(out) == {"arthritis_knee"}


# ── Several joints after a fever ────────────────────────────────────────────

def test_polyarthralgia_after_a_fever_complaint(ref):
    out = assess(context([visit("2026-11-16", complaint="Fever, body ache"), visit("2026-12-01", "Polyarthralgia")]),
                 ref)
    line = next(c for c in out["concerns"] if CHIKUNGUNYA in c)
    assert "fever in the complaint on 2026-11-16" in line and out["severity"] != "severe"


def test_several_joints_after_a_high_temperature(ref):
    ctx = context([visit("2026-12-01", "Multiple joint pain")], vitals=[{"date": "2026-11-10", "temp_f": 101.2}])
    assert any("temperature 101.2 °F on 2026-11-10" in c and CHIKUNGUNYA in c for c in assess(ctx, ref)["concerns"])


def test_a_celsius_reading_counts(ref):
    ctx = context([visit("2026-12-01", "Polyarthralgia")], vitals=[{"date": "2026-11-10", "temp_c": 38.5}])
    assert any(CHIKUNGUNYA in c for c in assess(ctx, ref)["concerns"])


def test_an_old_fever_or_a_normal_temperature_is_no_line(ref):
    old = context([visit("2026-08-01", complaint="fever"), visit("2026-12-01", "Polyarthralgia")])
    normal = context([visit("2026-12-01", "Polyarthralgia")], vitals=[{"date": "2026-11-10", "temp_f": 98.6}])
    for ctx in (old, normal):
        assert not any(CHIKUNGUNYA in c for c in assess(ctx, ref)["concerns"])


def test_one_joint_with_a_fever_is_no_line(ref):
    ctx = context([visit("2026-11-16", complaint="fever"), visit("2026-12-01", "Joint pain")])
    assert not any(CHIKUNGUNYA in c for c in assess(ctx, ref)["concerns"])


# ── What still goes to a doctor ─────────────────────────────────────────────

@pytest.mark.parametrize("ctx", [context([visit("2026-12-01", "Rheumatoid arthritis")]),
                                 context(recorded=["Rheumatoid Arthritis"]),
                                 context([visit("2026-12-01", "Joint pain")], recorded=["Rheumatoid Arthritis"])])
def test_rheumatoid_still_needs_a_doctor(ref, ctx):
    out = assess(ctx, ref)
    assert "other_unlisted" in codes(out) and out["severity"] == "severe"


def test_a_hot_swollen_joint_stops_the_draft(ref):
    out = assess(context([visit("2026-12-01", "Arthritis", complaint="Right knee hot and swollen")]), ref)
    assert out["severity"] == "severe"
    assert any("hot or red, swollen joint" in r for r in out["severe_reasons"])


# ── Grid, research lines, plan ──────────────────────────────────────────────

def test_the_grid_is_the_stricter_of_knee_and_hip(db):
    rank = {"safe": 0, "modify": 1, "avoid": 2}
    rows = db.scalars(select(SafetyRule).where(
        SafetyRule.condition_code.in_(["osteoarthritis", "arthritis_knee", "arthritis_hip"]))).all()
    by = {}
    for r in rows:
        by.setdefault(r.activity_type, {})[r.condition_code] = r.verdict
    assert len(by) == 64 and all(len(v) == 3 for v in by.values())
    for activity, v in by.items():
        assert rank[v["osteoarthritis"]] == max(rank[v["arthritis_knee"]], rank[v["arthritis_hip"]]), activity


def test_the_main_condition_place_gets_a_leg_strength_exercise(db):
    s = slots(db, ["osteoarthritis"], ["osteoarthritis"], 50, 24.0)
    assert "balance" not in s and s[plans.MAIN_SLOT]
    leg = set(db.scalars(select(Exercise.activity_type).where(Exercise.exercise_type == "strength",
                                                              Exercise.body_part == "lower")))
    assert all(a in leg for a in s[plans.MAIN_SLOT])  # any leg strength (more of them since 2026-12-18)


def test_the_why_label_and_the_ask_question(db):
    assert plans.condition_labels(db, ["osteoarthritis"]) == {"osteoarthritis": "Joints"}
    p = draft(db, ["osteoarthritis"], {})
    assert any(q.startswith("Which joints hurt?") for q in p.ask_first)
