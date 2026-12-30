"""Saved progress reviews of the approved plan (fix 25, step 3), and which
plans are due for one: review_days() (28) after the plan was given, or after
its last review. A new plan starts again from its own approval day."""
from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from store import plans as plan_store
from store.models import Assessment, Plan, PlanProposal, PlanReview

SHOWN = 10  # reviews listed for a patient, newest first


def save(db: Session, patient_id: str, plan_id: str, result: dict) -> PlanReview:
    row = PlanReview(patient_id=patient_id, plan_id=plan_id, **result)
    db.add(row)
    db.flush()
    return row


def review_dict(r: PlanReview) -> dict:
    return {"id": r.id, "plan_id": r.plan_id, "on": r.created_at.date().isoformat(),
            "reviewed_at": r.created_at.isoformat(), "alerts": r.alerts or [], "going_well": r.going_well or [],
            "not_going_well": r.not_going_well or [], "not_known": r.not_known or [],
            "proposals": r.proposals or [], "looked_up": r.looked_up or []}


def _due_on(plan: Plan, last_review, days: int) -> date:
    return max(plan.created_at.date(), last_review.date() if last_review else date.min) + timedelta(days=days)


def for_patient(db: Session, patient_id: str, today: date) -> dict:
    """{"reviews": newest first, "due_on": the current plan's next review (None without a plan), "due"}."""
    rows = db.scalars(select(PlanReview).where(PlanReview.patient_id == patient_id)
                      .order_by(PlanReview.created_at.desc()).limit(SHOWN)).all()
    plan = plan_store.latest_plan(db, patient_id)
    due_on = None
    if plan:
        last = db.scalar(select(func.max(PlanReview.created_at)).where(PlanReview.plan_id == plan.id))
        due_on = _due_on(plan, last, plan_store.review_days(db))
    return {"reviews": [review_dict(r) for r in rows], "due_on": due_on.isoformat() if due_on else None,
            "due": bool(due_on and due_on <= today)}


def due(db: Session, today: date) -> list[dict]:
    """Every patient whose current plan is due for a review, longest waiting first.
    One with a draft waiting is left out: they are in the queue for that already."""
    newest = select(Plan.patient_id, func.max(Plan.created_at).label("at")).group_by(Plan.patient_id).subquery()
    reviewed = (select(PlanReview.plan_id, func.max(PlanReview.created_at).label("at"))
                .group_by(PlanReview.plan_id).subquery())
    waiting = select(PlanProposal.patient_id).where(PlanProposal.status == "pending")
    rows = db.execute(select(Plan, reviewed.c.at, Assessment)
                      .join(newest, (Plan.patient_id == newest.c.patient_id) & (Plan.created_at == newest.c.at))
                      .outerjoin(reviewed, reviewed.c.plan_id == Plan.id)
                      .outerjoin(PlanProposal, PlanProposal.id == Plan.proposal_id)
                      .outerjoin(Assessment, Assessment.id == PlanProposal.assessment_id)
                      .where(Plan.patient_id.not_in(waiting))).all()
    days = plan_store.review_days(db)
    out = [{"patient_id": p.patient_id, "plan_id": p.id, "given_on": p.created_at.date().isoformat(),
            "due_on": _due_on(p, last, days).isoformat(), "age": a.age if a else None, "sex": a.sex if a else None,
            "problem": a.problem if a else ""} for p, last, a in rows]
    return sorted((x for x in out if x["due_on"] <= today.isoformat()), key=lambda x: x["due_on"])
