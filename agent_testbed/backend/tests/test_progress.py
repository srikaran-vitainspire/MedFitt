"""The patient's progress (store.progress): ticks on the latest approved plan,
the last 7 days only, never before the plan or in the future."""
from datetime import date, datetime, timezone

import pytest

from store import plans, progress
from store.models import PlanProposal

TODAY = date(2026, 12, 9)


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
    assert [d["date"] for d in out["days"]] == [f"2026-12-0{n}" for n in range(3, 10)]
    assert all(d["done"] == [] for d in out["days"])
    assert out["active_days"] == 0
    assert out["last_done"] is None
    assert out["week"][0] == {"activity_type": "walk", "done_days": 0, "target_days": 5}


def test_tick_and_untick(db):
    plan = plan_given(db)
    progress.set_done(db, plan, "walk", TODAY, TODAY, True)
    progress.set_done(db, plan, "wall_pushup", TODAY, TODAY, True)
    progress.set_done(db, plan, "walk", date(2026, 12, 8), TODAY, True)
    out = progress.progress(db, plan, TODAY)
    assert out["days"][-1]["done"] == ["walk", "wall_pushup"]
    assert out["week"][0]["done_days"] == 2
    assert out["active_days"] == 2
    assert out["last_done"] == "2026-12-09"
    progress.set_done(db, plan, "walk", TODAY, TODAY, False)  # the same row, not a second one
    out = progress.progress(db, plan, TODAY)
    assert out["days"][-1]["done"] == ["wall_pushup"]
    assert out["week"][0]["done_days"] == 1


def test_target_falls_back_to_the_exercise_default(db):
    out = progress.progress(db, plan_given(db), TODAY)
    assert out["week"][1]["target_days"] >= 1


def test_days_before_the_plan_are_marked(db):
    out = progress.progress(db, plan_given(db, on=date(2026, 12, 7)), TODAY)
    assert [d["in_plan"] for d in out["days"]] == [False] * 4 + [True] * 3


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
