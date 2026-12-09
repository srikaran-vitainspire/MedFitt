"""The patient's progress on their approved plan (2026-12-09): which
exercises they ticked as done, day by day.

Only the latest approved plan can be ticked, and only for the last 7 days
(today included) and not before the plan was given: patients forget a day,
but a tick weeks later would mean little. The day is the patient's own date
(their phone's), allowed one day either side of the server's, since the
server runs on UTC and the patients are in India.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from store.models import Exercise, ExerciseIssue, ExerciseLog, Plan

WINDOW_DAYS = 7  # the days the patient can see and tick: today and the 6 before
ISSUE_LENGTH = 500  # characters a reported problem may have


class ProgressError(ValueError):
    """A tick that can't be saved; the message is shown to the patient."""


def patient_today(given: str | None, server_today: date | None = None) -> date:
    """The patient's date if it's within a day of the server's, else the server's."""
    server = server_today or date.today()
    try:
        day = date.fromisoformat(given) if given else server
    except ValueError:
        return server
    return day if abs((day - server).days) <= 1 else server


def _plan_days(plan: Plan, exercises: dict[str, Exercise]) -> dict[str, int]:
    """Each exercise's days a week: the doctor's, else the exercise's default, else every day."""
    out = {}
    for x in plan.exercises:
        ex = exercises.get(x["activity_type"])
        out[x["activity_type"]] = x.get("days_per_week") or (ex.days_per_week if ex else None) or 7
    return out


def progress(db: Session, plan: Plan, today: date) -> dict:
    """The last 7 days of ticks, and per exercise how many days it was done in them."""
    start = plan.created_at.date()
    days = [today - timedelta(days=n) for n in range(WINDOW_DAYS - 1, -1, -1)]
    logs = db.scalars(select(ExerciseLog).where(ExerciseLog.plan_id == plan.id, ExerciseLog.done.is_(True),
                                                ExerciseLog.day >= days[0].isoformat(),
                                                ExerciseLog.day <= today.isoformat())).all()
    done_on: dict[str, set[str]] = {}
    for log in logs:
        done_on.setdefault(log.day, set()).add(log.activity_type)
    kinds = [x["activity_type"] for x in plan.exercises]
    exercises = {e.activity_type: e for e in db.scalars(select(Exercise).where(Exercise.activity_type.in_(kinds)))}
    targets = _plan_days(plan, exercises)
    all_days = db.scalars(select(ExerciseLog.day).where(ExerciseLog.plan_id == plan.id,
                                                        ExerciseLog.done.is_(True)).distinct()).all()
    return {
        "plan_id": plan.id,
        "started_on": start.isoformat(),
        "today": today.isoformat(),
        "days": [{"date": d.isoformat(), "in_plan": d >= start,
                  "done": [k for k in kinds if k in done_on.get(d.isoformat(), set())]} for d in days],
        "week": [{"activity_type": k, "done_days": sum(k in done_on.get(d.isoformat(), set()) for d in days),
                  "target_days": targets[k]} for k in kinds],
        "active_days": len(all_days),  # days with at least one exercise done, since the plan was given
        "last_done": max(all_days, default=None),  # the latest such day, for the doctor
    }


def set_done(db: Session, plan: Plan, activity_type: str, day: date, today: date, done: bool) -> ExerciseLog:
    """Tick (or untick) one exercise of the plan on one day."""
    if activity_type not in {x["activity_type"] for x in plan.exercises}:
        raise ProgressError("This exercise isn't in your plan.")
    if day > today:
        raise ProgressError("You can't mark a day that hasn't come yet.")
    if day < today - timedelta(days=WINDOW_DAYS - 1):
        raise ProgressError(f"Only the last {WINDOW_DAYS} days can be marked.")
    if day < plan.created_at.date():
        raise ProgressError("That day is before your plan was given.")
    log = db.scalars(select(ExerciseLog).where(ExerciseLog.plan_id == plan.id,
                                               ExerciseLog.activity_type == activity_type,
                                               ExerciseLog.day == day.isoformat())).first()
    if log is None:
        log = ExerciseLog(patient_id=plan.patient_id, plan_id=plan.id, activity_type=activity_type,
                          day=day.isoformat(), done=done)
        db.add(log)
    else:
        log.done = done
    db.flush()
    return log


# ── Problems the patient reports with an exercise (2026-12-09) ──────────────

def report_issue(db: Session, plan: Plan, activity_type: str, note: str, today: date) -> ExerciseIssue:
    """The patient reports a problem with one exercise of their latest plan, dated today (their date)."""
    item = next((x for x in plan.exercises if x["activity_type"] == activity_type), None)
    if item is None:
        raise ProgressError("This exercise isn't in your plan.")
    note = " ".join(note.split())
    if not note:
        raise ProgressError("Please write what the problem is.")
    if len(note) > ISSUE_LENGTH:
        raise ProgressError(f"Please keep it under {ISSUE_LENGTH} characters.")
    issue = ExerciseIssue(patient_id=plan.patient_id, plan_id=plan.id, activity_type=activity_type,
                          exercise_name=item.get("name") or activity_type, day=today.isoformat(), note=note)
    db.add(issue)
    db.flush()
    return issue


def issues(db: Session, patient_id: str) -> list[dict]:
    """Every problem the patient reported, newest first, on any of their plans."""
    rows = db.scalars(select(ExerciseIssue).where(ExerciseIssue.patient_id == patient_id)
                      .order_by(ExerciseIssue.created_at.desc())).all()
    return [{"id": r.id, "plan_id": r.plan_id, "activity_type": r.activity_type, "exercise": r.exercise_name,
             "day": r.day, "note": r.note, "reported_at": r.created_at.isoformat(),
             "resolved_on": r.resolved_at.date().isoformat() if r.resolved_at else None} for r in rows]


def set_resolved(db: Session, patient_id: str, issue_id: str, resolved: bool) -> None:
    """The doctor marks a reported problem resolved, or open again."""
    issue = db.get(ExerciseIssue, issue_id)
    if issue is None or issue.patient_id != patient_id:
        raise ProgressError("Problem not found for this patient.")
    issue.resolved_at = datetime.now(timezone.utc) if resolved else None
    db.flush()
