"""The patient's progress (store.progress): ticks on the latest approved plan,
the last 7 days only, never before the plan or in the future. Since
2026-12-10, counted per plan-week (Day 1 = the approval day) against the
weekly timetable (store/schedule.py)."""
from datetime import date, datetime, timezone

import pytest

from store import plans, progress
from store.models import PlanProposal

TODAY = date(2026, 12, 9)  # plan_given()'s plan (1 Dec): week 2, Day 2 (week 2 is 8-14 Dec)


def row(out, day):
    return next(d for d in out["days"] + out["earlier"] if d["date"] == day.isoformat())


def plan_given(db, on=date(2026, 12, 1), patient="p1"):
    p = PlanProposal(patient_id=patient, kind="starter", source="ai", instructions="draft", exercises=[],
                     reason="", conditions=[])
    db.add(p)
    db.flush()
    items = [{"activity_type": "walk", "sets": 1, "amount": 10, "notes": "", "days_per_week": 5},
             {"activity_type": "wall_pushup", "sets": 2, "amount": 5, "notes": ""}]
    plan = plans.approve(db, p, "d1", "Once a day.", plans.doctor_exercises(db, items), None)
    plan.created_at = datetime(on.year, on.month, on.day, 6, tzinfo=timezone.utc)
    db.flush()
    return plan


def test_nothing_done_yet(db):
    out = progress.progress(db, plan_given(db), TODAY)
    assert out["week_number"] == 2 and out["week_start"] == "2026-12-08"
    assert [d["date"] for d in out["days"]] == ["2026-12-08", "2026-12-09"] + [f"2026-12-{n}" for n in range(10, 15)]
    assert [d["day_no"] for d in out["days"]] == [1, 2, 3, 4, 5, 6, 7]
    assert [d["date"] for d in out["earlier"]] == [f"2026-12-0{n}" for n in range(3, 8)]  # last week, still markable
    assert all(d["done"] == [] for d in out["days"])
    assert out["active_days"] == 0
    assert out["last_done"] is None
    assert out["week"][0] == {"activity_type": "walk", "target_days": 5, "done_days": 0, "extra_days": 0, "counted": 0}


def test_tick_and_untick(db):
    plan = plan_given(db)
    progress.set_done(db, plan, "walk", TODAY, TODAY, True)
    progress.set_done(db, plan, "wall_pushup", TODAY, TODAY, True)
    progress.set_done(db, plan, "walk", date(2026, 12, 8), TODAY, True)
    out = progress.progress(db, plan, TODAY)
    assert row(out, TODAY)["done"] == ["walk", "wall_pushup"]
    assert out["week"][0]["done_days"] == 2
    assert out["active_days"] == 2
    assert out["last_done"] == "2026-12-09"
    progress.set_done(db, plan, "walk", TODAY, TODAY, False)  # the same row, not a second one
    out = progress.progress(db, plan, TODAY)
    assert row(out, TODAY)["done"] == ["wall_pushup"]
    assert out["week"][0]["done_days"] == 1


def test_target_falls_back_to_the_exercise_default(db):
    out = progress.progress(db, plan_given(db), TODAY)
    assert out["week"][1]["target_days"] >= 1


def test_the_first_week_starts_on_the_approval_day(db):
    out = progress.progress(db, plan_given(db, on=date(2026, 12, 7)), TODAY)
    assert out["week_number"] == 1 and out["days"][0]["date"] == "2026-12-07" and out["earlier"] == []
    assert [d["future"] for d in out["days"]] == [False] * 3 + [True] * 4
    assert [d["can_mark"] for d in out["days"]] == [True] * 3 + [False] * 4


def test_each_day_lists_its_exercises_from_the_timetable(db):
    out = progress.progress(db, plan_given(db), TODAY)
    push = out["schedule"]["wall_pushup"]
    assert len(push) == 3 and not any(d + 1 in push for d in push)  # strength: never two days in a row
    assert len(out["schedule"]["walk"]) == 5
    for d in out["days"]:
        assert ("wall_pushup" in d["scheduled"]) == (d["day_no"] in push)


def test_an_extra_day_counts_up_to_the_target(db):
    plan = plan_given(db)
    days = progress.progress(db, plan, TODAY)["days"]  # week 2: 8-14 Dec
    on = next(d["date"] for d in days if "wall_pushup" in d["scheduled"] and not d["future"])
    off = next(d["date"] for d in days if "wall_pushup" not in d["scheduled"] and not d["future"])
    progress.set_done(db, plan, "wall_pushup", date.fromisoformat(on), TODAY, True)  # a planned day
    progress.set_done(db, plan, "wall_pushup", date.fromisoformat(off), TODAY, True)  # an extra day
    w = progress.progress(db, plan, TODAY)["week"][1]
    assert (w["done_days"], w["extra_days"], w["counted"], w["target_days"]) == (2, 1, 2, 3)
    for n in range(3, 8):  # more extra days than the target: never above it
        progress.set_done(db, plan, "wall_pushup", date(2026, 12, n), date(2026, 12, 9), True)
    w = progress.progress(db, plan, TODAY)["week"][1]
    assert w["done_days"] == 2  # 3-7 Dec are last week: they don't count this week
    assert row(progress.progress(db, plan, TODAY), date(2026, 12, 5))["done"] == ["wall_pushup"]


def test_a_new_week_starts_empty_and_last_weeks_ticks_stay(db):
    plan = plan_given(db)
    progress.set_done(db, plan, "walk", date(2026, 12, 7), TODAY, True)  # Day 7 of week 1
    out = progress.progress(db, plan, TODAY)
    assert out["week"][0]["done_days"] == 0 and out["active_days"] == 1
    assert row(out, date(2026, 12, 7))["can_mark"]  # still within the last 7 days


@pytest.mark.parametrize("kind, day, message", [
    ("running", TODAY, "isn't in your plan"),
    ("walk", date(2026, 12, 10), "hasn't come yet"),
    ("walk", date(2026, 12, 2), "last 7 days"),
])
def test_refused_ticks(db, kind, day, message):
    with pytest.raises(progress.ProgressError, match=message):
        progress.set_done(db, plan_given(db), kind, day, TODAY, True)


def test_no_tick_before_the_plan_was_given(db):
    with pytest.raises(progress.ProgressError, match="before your plan"):
        progress.set_done(db, plan_given(db, on=date(2026, 12, 8)), "walk", date(2026, 12, 7), TODAY, True)


def test_a_new_plan_starts_empty(db):
    old = plan_given(db)
    progress.set_done(db, old, "walk", TODAY, TODAY, True)
    new = plan_given(db, on=TODAY)
    assert progress.progress(db, new, TODAY)["active_days"] == 0


def test_patient_today_within_a_day_of_the_server():
    server = date(2026, 12, 9)
    assert progress.patient_today("2026-12-10", server) == date(2026, 12, 10)  # India is ahead of UTC
    assert progress.patient_today("2026-12-12", server) == server
    assert progress.patient_today("not a date", server) == server
    assert progress.patient_today(None, server) == server


# ── Problems the patient reports with an exercise (2026-12-09) ──────────────

def test_a_reported_problem_has_date_exercise_and_note(db):
    plan = plan_given(db)
    progress.report_issue(db, plan, "wall_pushup", "  Pain in the right shoulder\nafter 3 push-ups ", TODAY)
    [issue] = progress.issues(db, "p1")
    assert (issue["day"], issue["exercise"], issue["note"]) == ("2026-12-09", "Wall Push-up",
                                                              "Pain in the right shoulder after 3 push-ups")
    assert issue["plan_id"] == plan.id and issue["activity_type"] == "wall_pushup"


def test_problems_are_newest_first_and_only_this_patients(db):
    plan = plan_given(db)
    other = plan_given(db, patient="p2")
    first = progress.report_issue(db, plan, "walk", "Breathless", TODAY)
    first.created_at = datetime(2026, 12, 8, tzinfo=timezone.utc)
    progress.report_issue(db, plan, "wall_pushup", "Wrist hurts", TODAY)
    progress.report_issue(db, other, "walk", "Someone else", TODAY)
    db.flush()
    assert [i["note"] for i in progress.issues(db, "p1")] == ["Wrist hurts", "Breathless"]


def test_problems_stay_when_the_plan_changes(db):
    old = plan_given(db)
    progress.report_issue(db, old, "walk", "Knee pain", TODAY)
    plan_given(db, on=TODAY)  # a new plan approved
    assert [i["note"] for i in progress.issues(db, "p1")] == ["Knee pain"]


@pytest.mark.parametrize("kind, note, message", [
    ("running", "Too hard", "isn't in your plan"),
    ("walk", "   ", "write what the problem is"),
    ("walk", "x" * (progress.ISSUE_LENGTH + 1), "under"),
])
def test_a_problem_that_cant_be_saved(db, kind, note, message):
    with pytest.raises(progress.ProgressError, match=message):
        progress.report_issue(db, plan_given(db), kind, note, TODAY)


def test_the_doctor_marks_a_problem_resolved_and_can_undo_it(db):
    plan = plan_given(db)
    issue = progress.report_issue(db, plan, "walk", "Knee pain", TODAY)
    assert progress.issues(db, "p1")[0]["resolved_on"] is None
    progress.set_resolved(db, "p1", issue.id, True)
    assert progress.issues(db, "p1")[0]["resolved_on"] is not None
    progress.set_resolved(db, "p1", issue.id, False)
    assert progress.issues(db, "p1")[0]["resolved_on"] is None


def test_another_patients_problem_cant_be_resolved(db):
    issue = progress.report_issue(db, plan_given(db), "walk", "Knee pain", TODAY)
    with pytest.raises(progress.ProgressError):
        progress.set_resolved(db, "p2", issue.id, True)


# ── The doctor edits the current plan in place (2026-12-09) ─────────────────

def test_editing_the_plan_keeps_its_id_and_the_ticks(db):
    plan = plan_given(db)
    progress.set_done(db, plan, "walk", TODAY, TODAY, True)
    new = plans.doctor_exercises(db, [{"activity_type": "walk", "sets": 1, "amount": 15, "notes": "", "days_per_week": 5},
                                      {"activity_type": "calf_raise", "sets": 2, "amount": 8, "notes": ""}])
    edit = plans.edit_plan(db, plan, "Twice a day.", new, "portal", "Dr. Rao")
    assert plans.latest_plan(db, "p1").id == plan.id
    assert [e["activity_type"] for e in plan.exercises] == ["walk", "calf_raise"] and plan.instructions == "Twice a day."
    assert {c["note"] for c in edit.changes} == {"Dose changed", "Added", "Removed"}
    assert [e["activity_type"] for e in edit.before["exercises"]] == ["walk", "wall_pushup"]
    out = progress.progress(db, plan, TODAY)
    assert row(out, TODAY)["done"] == ["walk"]  # the tick carried on
    assert len(out["schedule"]["calf_raise"]) == 3  # the timetable is rebuilt from the same Day 1
    assert plans.last_edit(db, plan)["by"] == "Dr. Rao"


def test_saving_an_unchanged_plan_records_nothing(db):
    plan = plan_given(db)
    assert plans.edit_plan(db, plan, plan.instructions, plan.exercises, "portal") is None
    assert plans.last_edit(db, plan) is None


def test_history_week_by_week_newest_first(db):
    """Fix 25: for the doctor chat. TODAY is week 2, Day 2; walk 5 days a week."""
    plan = plan_given(db)
    for day in (date(2026, 12, 3), date(2026, 12, 4), date(2026, 12, 8)):
        progress.set_done(db, plan, "walk", day, TODAY, True)
    out = progress.history(db, plan, TODAY)
    assert [(w["week"], w["finished"]) for w in out["weeks"]] == [(2, False), (1, True)]
    walk = [next(x for x in w["exercises"] if x["exercise"] == "Walking") for w in out["weeks"]]
    assert walk[1]["done_days"] == 2 and walk[1]["due_days"] == 5
    assert walk[0]["done_days"] == 1 and walk[0]["due_days"] <= 1  # today isn't due until it is ticked
    assert out["active_days"] == 3 and out["last_tick"] == "2026-12-08"


def test_history_keeps_the_last_weeks_only(db):
    out = progress.history(db, plan_given(db, on=date(2026, 9, 1)), TODAY)
    assert len(out["weeks"]) == progress.HISTORY_WEEKS and out["last_tick"] is None
