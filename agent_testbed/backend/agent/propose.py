"""A change to the approved plan proposed in the doctor chat (fix 25, step 2).

The AI picks the action and the exercise; the rules here check it. Nothing is
saved: the doctor opens the proposal in the plan editor and saves it there.

- lower_dose, remove: always possible, they only make the plan lighter.
- replace, add: only an exercise the safety rules allow, for the patient's
  conditions and for any problem in an open report ("knee pain"), and that no
  doctor removed for this patient. The dose is its own starting dose.
- An open problem with a warning sign: no proposal, the patient is seen first.
"""
from __future__ import annotations

import json

from sqlalchemy.orm import Session

from agent import issue_advice, switch
from agent.conditions import load_reference
from agent.draft import _numbers
from store import crossed as crossed_store
from store import plans as plan_store
from store.models import Exercise

ACTIONS = ("lower_dose", "replace", "remove", "add")
REASON_CHARS = 300
NOTE = ("The doctor sees this proposal under your answer, with a button to open it in the plan editor. "
        "Nothing has changed: never say the plan was changed.")


def _error(text: str) -> dict:
    return {"error": text}


def _reason(text: str, known: dict, fallback: str) -> str:
    """The AI's reason; the fallback when it is empty or holds a number we didn't give (as fix 21)."""
    text = " ".join((text or "").split())[:REASON_CHARS]
    made_up = _numbers(text) - _numbers(json.dumps(known, ensure_ascii=False, default=str))
    return fallback if not text or made_up else text


def check(db: Session, context: dict, facts: dict, action: str, ex: Exercise, new: Exercise | None = None,
          reason: str = "") -> dict:
    """One checked proposal: {"proposal", "note"}, or {"error"} saying why not.
    `ex`: the exercise to change (for add: the one to add). `new`: the
    replacement, or None to let the rules choose the best one."""
    plan = context.get("doctor_plan")
    if not plan:
        return _error("No approved plan yet: there is nothing to change. A waiting draft is edited on its own card.")
    problems = [p for p in context.get("problems") or [] if not p.get("resolved_on")]
    signs = sorted({s for p in problems for s in p.get("warning") or []})
    if signs:
        return _error(f"No change is proposed: the patient reported a warning sign ({', '.join(signs)}) that is "
                      "still open. They should stop exercising and be seen first.")

    in_plan = {x["activity_type"]: x for x in plan["exercises"]}
    item = in_plan.get(ex.activity_type)
    if action == "add":
        if item:
            return _error(f"{ex.display_name} is already in the plan.")
        if len(in_plan) >= plan_store.MAX_EXERCISES:
            return _error(f"The plan already has {len(in_plan)} exercises (we propose at most "
                          f"{plan_store.MAX_EXERCISES}): replace one instead.")
    elif not item:
        return _error(f"{ex.display_name} isn't in the approved plan. It has: "
                      f"{', '.join(x['name'] for x in in_plan.values())}.")

    def result(kind: str, name: str, fallback: str, exercise: dict | None = None, cautions: list[str] = ()) -> dict:
        proposal = {"plan_id": plan["id"], "action": action, "activity_type": kind, "name": name,
                    "from": {"sets": item["sets"], "amount": item["amount"]} if item else None,
                    "exercise": exercise, "cautions": list(cautions)}
        known = {"proposal": proposal, "plan": plan["exercises"], "problems": problems,
                 "progress": context.get("progress"), **{k: facts.get(k) for k in ("readings", "age", "bmi")}}
        proposal["reason"] = _reason(reason, known, fallback)
        return {"proposal": proposal, "note": NOTE}

    if action == "remove":
        return result(ex.activity_type, item["name"], f"Take {item['name']} out of the plan.")
    if action == "lower_dose":
        easier = issue_advice.lower_dose(ex, item["sets"], item["amount"])
        if not easier:
            return _error(f"{item['name']} is already at its lowest dose: propose replace or remove.")
        exercise = {**{k: item.get(k) for k in ("activity_type", "name", "unit", "days_per_week")}, **easier,
                    "notes": item.get("notes") or ""}
        return result(ex.activity_type, item["name"], f"One step easier for {item['name']}.", exercise)

    # replace, add: a new exercise, so every safety rule applies
    if facts.get("doctor_writes"):
        return _error("A doctor must write this patient's plan, so no new exercise is proposed: "
                      + "; ".join(facts["doctor_writes"]))
    ref = load_reference(db)
    found = list(dict.fromkeys(c for p in problems for c in issue_advice.note_codes(ref, p["note"])))
    refer = [ref.conditions[c]["name"] for c in found if ref.conditions[c]["bucket"] == "refer"]
    if refer:
        return _error(f"No new exercise is proposed: an open problem points to {', '.join(refer)}, which our rules "
                      "can't plan for. A doctor checks it first.")
    codes = facts["codes"]
    active = [c for c in crossed_store.active(codes, facts.get("crossed") or {}) if c != "none"]
    active = list(dict.fromkeys(active + [c for c in found if c != "none"])) or ["none"]
    cards = list(dict.fromkeys([*codes, *found]))
    who = (facts.get("age"), facts.get("bmi"), facts.get("readings") or {})
    allowed, _ = plan_store.candidates(db, active, *who, card_codes=cards)
    removed = {r["activity_type"]: r for r in facts.get("removed") or []}
    allowed = [e for e in allowed if e["activity_type"] not in removed]

    wanted = ex if action == "add" else new
    ranked = []
    if action == "replace":
        current = next((e for e in allowed if e["activity_type"] == ex.activity_type), None) or {
            "activity_type": ex.activity_type, "exercise_type": ex.exercise_type, "body_part": ex.body_part or ""}
        walking = any(k != ex.activity_type and (e := db.get(Exercise, k)) is not None and e.exercise_type == "aerobic"
                      for k in in_plan)
        ranked = switch.rank_options(allowed, current, set(in_plan), set(), facts.get("main") or [],
                                     facts.get("pipeline") or "balanced", walking)
    if wanted is None:
        if not ranked:
            return _error(f"No other exercise fits our rules in place of {item['name']}: propose lower_dose or remove.")
        pick = ranked[0]
    else:
        kind, name = wanted.activity_type, wanted.display_name
        if kind in in_plan:
            return _error(f"{name} is already in the plan.")
        if kind in removed:
            return _error(f"A doctor removed {name} for this patient on {removed[kind]['on']} "
                          f"({removed[kind]['reason'] or 'no reason given'}): it isn't proposed again.")
        pick = next((e for e in allowed if e["activity_type"] == kind), None)
        if pick is None:
            why = plan_store.left_out_reasons(db, kind, active, *who, card_codes=cards)
            return _error(f"{name} isn't allowed for this patient: {' '.join(why) or 'left out by our rules.'}"
                          + (f" Our rules would choose: {', '.join(e['name'] for e in ranked[:3])}." if ranked else ""))

    cautions = [pick["notes"]] if pick["verdict"] == "modify" and pick["notes"] else []
    if ranked and pick not in ranked:
        cautions.append("Allowed, but not what our rules would choose here (another kind of exercise, or no research "
                        "for the main condition).")
    if action == "add":
        return result(pick["activity_type"], pick["name"], f"{pick['name']} is allowed by our rules for this patient.",
                      switch._entry(pick), cautions)
    return result(ex.activity_type, item["name"], f"{pick['name']} is allowed by our rules in place of {item['name']}.",
                  switch._entry(pick), cautions)