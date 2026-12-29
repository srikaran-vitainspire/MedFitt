"""Exercises a doctor removed from a plan, with the optional reason (fix 24, 2026-12-28).

Only the Remove button is logged (a smart switch is not), and only when the
doctor saves: approving a draft or saving the current plan. Two uses:
- this patient: a removed exercise is left out of their next drafts and of the
  smart switch's options, until a doctor puts it back in their plan;
- all patients: removed MARK_AT times or more, the exercise is marked, for us to
  change it or add an alternative (GET /exercise-removals). The AI is told,
  as background; the rules don't move it.
"""
from __future__ import annotations

from collections import Counter, defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from store.models import Exercise, ExerciseRemoval

MARK_AT = 3
REASON_CHARS = 500


def _clean(text: str | None) -> str:
    return " ".join((text or "").split())[:REASON_CHARS]


def _names(db: Session) -> dict[str, str]:
    return {e.activity_type: e.display_name for e in db.scalars(select(Exercise))}


def log(db: Session, patient_id: str, before: list[dict] | None, after: list[dict] | None,
        removed: list[dict] | None, *, pipeline: str | None = "balanced", proposal_id: str | None = None,
        plan_id: str | None = None, reviewer_name: str | None = None) -> list[ExerciseRemoval]:
    """One row per exercise removed with Remove: only one that was in `before`
    and isn't in `after`; a reason sent for anything else is ignored."""
    was = {x["activity_type"] for x in before or []}
    now = {x["activity_type"] for x in after or []}
    rows, seen = [], set()
    for r in removed or []:
        kind = r.get("activity_type")
        if kind in was and kind not in now and kind not in seen:
            seen.add(kind)
            rows.append(ExerciseRemoval(patient_id=patient_id, activity_type=kind, reason=_clean(r.get("reason")),
                                        pipeline=pipeline or "balanced", proposal_id=proposal_id, plan_id=plan_id,
                                        reviewer_name=reviewer_name))
    db.add_all(rows)
    db.flush()
    return rows


def for_patient(db: Session, patient_id: str, current_exercises: list[dict] | None = None) -> dict[str, dict]:
    """This patient's removed exercises still left out, latest removal each:
    {activity_type: {activity_type, name, reason, on}}. One a doctor put back
    in the current plan is not left out any more."""
    in_plan = {x["activity_type"] for x in current_exercises or []}
    names, out = _names(db), {}
    for r in db.scalars(select(ExerciseRemoval).where(ExerciseRemoval.patient_id == patient_id)
                        .order_by(ExerciseRemoval.created_at.desc())):
        if r.activity_type not in in_plan and r.activity_type not in out:
            out[r.activity_type] = {"activity_type": r.activity_type,
                                    "name": names.get(r.activity_type, r.activity_type),
                                    "reason": r.reason, "on": r.created_at.date().isoformat()}
    return out



def summary(db: Session) -> list[dict]:
    """Every exercise removed at least once, across all patients; marked ones first."""
    names, by = _names(db), defaultdict(list)
    for r in db.scalars(select(ExerciseRemoval).order_by(ExerciseRemoval.created_at.desc())):
        by[r.activity_type].append(r)
    out = []
    for kind, rows in by.items():
        reasons = Counter(r.reason for r in rows if r.reason)
        out.append({"activity_type": kind, "name": names.get(kind, kind), "removals": len(rows),
                    "patients": len({r.patient_id for r in rows}), "marked": len(rows) >= MARK_AT,
                    "reasons": [{"reason": t, "count": n} for t, n in reasons.most_common()],
                    "no_reason": sum(1 for r in rows if not r.reason),
                    "last": rows[0].created_at.date().isoformat()})
    return sorted(out, key=lambda x: (not x["marked"], -x["removals"], x["name"]))


def marked(db: Session) -> list[dict]:
    return [x for x in summary(db) if x["marked"]]


def reasons_text(item: dict, top: int = 3) -> str:
    """"can't get on the floor ×2, knee pain"."""
    parts = [r["reason"] + (f" ×{r['count']}" if r["count"] > 1 else "") for r in item["reasons"][:top]]
    return ", ".join(parts) or "no reason given"


def for_ai(db: Session) -> list[str]:
    """The marked exercises with their reasons, one line each, for the draft and switch prompts."""
    return [f"{x['name']} ({x['activity_type']}): removed {x['removals']} times for {x['patients']} patients; "
            f"reasons: {reasons_text(x)}" for x in marked(db)]