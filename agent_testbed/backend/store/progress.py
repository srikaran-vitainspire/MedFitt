"""The patient's progress on their approved plan (2026-12-09): which
exercises they ticked as done, day by day.

Since 2026-12-10 the plan has a weekly timetable (store/schedule.py): the
plan's week starts on its approval day, and each exercise has its days.
Progress is counted per plan-week against those days. An exercise done on a
day it wasn't scheduled is allowed and counts ("extra"), up to its days a
week. A missed day is missed: nothing moves to the next day.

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

from store.models import ExerciseIssue, ExerciseLog, Plan, PlanEdit
from store.schedule import WEEK, schedule_for

WINDOW_DAYS = 7  # the days the patient can tick: today and the 6 before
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


def plan_week(start: date, day: date) -> tuple[int, int]:
    """(week number from 1, plan day 1..7) of a date; the plan's week starts on its approval day."""
    n = (day - start).days
    return n // WEEK + 1, n % WEEK + 1


def progress(db: Session, plan: Plan, today: date) -> dict:
    """This plan-week's timetable and ticks (Day 1 = the approval day), and per
    exercise how many of its scheduled days are done this week. A tick on a day
    that wasn't scheduled counts too ("extra"), up to the exercise's days a week."""
    start = plan.created_at.date()
    if today < start:  # the patient's date may be a day behind the server's
        today = start
    week_no, _ = plan_week(start, today)
    week_start = start + timedelta(days=(week_no - 1) * WEEK)
    week_days = [week_start + timedelta(days=n) for n in range(WEEK)]
    # The days that can still be marked: the last 7, not before the plan. Some may be last plan-week.
    window = [today - timedelta(days=n) for n in range(WINDOW_DAYS - 1, -1, -1)]
    earlier = [d for d in window if start <= d < week_start]
    first = min([week_start] + earlier)
    logs = db.scalars(select(ExerciseLog).where(ExerciseLog.plan_id == plan.id, ExerciseLog.done.is_(True),
                                                ExerciseLog.day >= first.isoformat(),
                                                ExerciseLog.day <= week_days[-1].isoformat())).all()
    done_on: dict[str, set[str]] = {}
    for log in logs:
        done_on.setdefault(log.day, set()).add(log.activity_type)
    kinds = [x["activity_type"] for x in plan.exercises]
    timetable = schedule_for(db, plan.exercises)

    def day_row(d: date) -> dict:
        _, n = plan_week(start, d)
        return {"date": d.isoformat(), "day_no": n,
                "scheduled": [k for k in kinds if n in timetable.get(k, [])],
                "done": [k for k in kinds if k in done_on.get(d.isoformat(), set())],
                "future": d > today, "can_mark": start <= d <= today and d >= window[0]}

    week = []
    for k in kinds:
        planned = timetable.get(k, [])
        done = [d for d in week_days if k in done_on.get(d.isoformat(), set())]
        extra = sum(plan_week(start, d)[1] not in planned for d in done)
        week.append({"activity_type": k, "target_days": len(planned), "done_days": len(done),
                     "extra_days": extra, "counted": min(len(done), len(planned))})
    all_days = db.scalars(select(ExerciseLog.day).where(ExerciseLog.plan_id == plan.id,
                                                        ExerciseLog.done.is_(True)).distinct()).all()
    return {
        "plan_id": plan.id,
        "started_on": start.isoformat(),
        "today": today.isoformat(),
        "week_number": week_no,
        "week_start": week_start.isoformat(),
        "schedule": timetable,  # {activity_type: [plan days 1..7]}
        "days": [day_row(d) for d in week_days],  # this plan-week, Day 1 to Day 7
        "earlier": [day_row(d) for d in earlier],  # last plan-week's days that can still be marked
        "week": week,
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

HISTORY_WEEKS = 6  # plan-weeks history() goes back


def history(db: Session, plan: Plan, today: date) -> dict:
    """Fix 25: the ticks week by week since the plan was given (the last
    HISTORY_WEEKS), newest week first, for the doctor chat. done_days: days
    ticked (an extra day counts). due_days: scheduled days already past; today
    counts only once it is ticked."""
    start = plan.created_at.date()
    today = max(today, start)
    ticked = {(r.activity_type, r.day) for r in db.scalars(
        select(ExerciseLog).where(ExerciseLog.plan_id == plan.id, ExerciseLog.done.is_(True)))}
    timetable = schedule_for(db, plan.exercises)
    this_week, _ = plan_week(start, today)
    weeks = []
    for n in range(this_week, max(0, this_week - HISTORY_WEEKS), -1):
        days = [start + timedelta(days=(n - 1) * WEEK + i) for i in range(WEEK)]
        rows = []
        for x in plan.exercises:
            kind = x["activity_type"]
            done = [d for d in days if (kind, d.isoformat()) in ticked]
            due = [d for day_no, d in enumerate(days, 1)
                   if day_no in timetable.get(kind, []) and (d < today or d in done)]
            rows.append({"exercise": x.get("name") or kind, "done_days": len(done), "due_days": len(due)})
        weeks.append({"week": n, "from": days[0].isoformat(), "to": days[-1].isoformat(),
                      "finished": days[-1] < today, "exercises": rows})
    all_days = {day for _, day in ticked}
    return {"plan_given_on": start.isoformat(), "today": today.isoformat(), "weeks": weeks,
            "active_days": len(all_days), "last_tick": max(all_days, default=None)}


def plan_changes(db: Session, plan: Plan) -> dict:
    """Fix 25, step 3: from the plan's edits, {"added": {name: day}, "taken_out": {name: day}}:
    today's exercises that came in later, and those no longer in the plan."""
    now = {x["activity_type"]: x.get("name") or x["activity_type"] for x in plan.exercises}
    added, taken_out = {}, {}
    for e in db.scalars(select(PlanEdit).where(PlanEdit.plan_id == plan.id).order_by(PlanEdit.created_at)):
        day = e.created_at.date().isoformat()
        was = {x["activity_type"]: x.get("name") or x["activity_type"] for x in e.before.get("exercises") or []}
        then = {x["activity_type"] for x in e.after.get("exercises") or []}
        added |= {now[k]: day for k in then if k in now and k not in was}
        taken_out |= {name: day for k, name in was.items() if k not in then and k not in now}
    return {"added": added, "taken_out": taken_out}


# ── Problems the patient reports with an exercise (2026-12-09) ──────────────

def report_issue(db: Session, plan: Plan, activity_type: str, note: str, today: date,
                 warning: list[str] | None = None) -> ExerciseIssue:
    """The patient reports a problem with one exercise of their latest plan, dated today (their date).
    `warning`: the warning signs found in the note (agent/issue_advice.py warning_signs()); the
    suggestion is made afterwards, in the background (status "pending" until then)."""
    item = next((x for x in plan.exercises if x["activity_type"] == activity_type), None)
    if item is None:
        raise ProgressError("This exercise isn't in your plan.")
    note = " ".join(note.split())
    if not note:
        raise ProgressError("Please write what the problem is.")
    if len(note) > ISSUE_LENGTH:
        raise ProgressError(f"Please keep it under {ISSUE_LENGTH} characters.")
    issue = ExerciseIssue(patient_id=plan.patient_id, plan_id=plan.id, activity_type=activity_type,
                          exercise_name=item.get("name") or activity_type, day=today.isoformat(), note=note,
                          warning=warning or None, suggestion_status="pending")
    db.add(issue)
    db.flush()
    return issue


def issues(db: Session, patient_id: str) -> list[dict]:
    """Every problem the patient reported, newest first, on any of their plans."""
    rows = db.scalars(select(ExerciseIssue).where(ExerciseIssue.patient_id == patient_id)
                      .order_by(ExerciseIssue.created_at.desc())).all()
    return [{"id": r.id, "plan_id": r.plan_id, "activity_type": r.activity_type, "exercise": r.exercise_name,
             "day": r.day, "note": r.note, "reported_at": r.created_at.isoformat(),
             "resolved_on": r.resolved_at.date().isoformat() if r.resolved_at else None,
             # 2026-12-10: warning signs in the note, and the suggested change for the doctor
             "warning": r.warning or [], "suggestion": r.suggestion, "suggestion_status": r.suggestion_status}
            for r in rows]


def set_resolved(db: Session, patient_id: str, issue_id: str, resolved: bool) -> None:
    """The doctor marks a reported problem resolved, or open again."""
    issue = db.get(ExerciseIssue, issue_id)
    if issue is None or issue.patient_id != patient_id:
        raise ProgressError("Problem not found for this patient.")
    issue.resolved_at = datetime.now(timezone.utc) if resolved else None
    db.flush()
