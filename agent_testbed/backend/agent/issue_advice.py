"""A suggested change when the patient reports a problem with an exercise (2026-12-10).

Made automatically when the patient sends the problem, in the background, and
shown to the doctor under it. Rules first, the AI second, the doctor decides:

1. Rules, no AI:
   - a warning sign in the note (data/warning_complaints.csv: chest pain,
     breathlessness, dizziness, fainting…) → no exercise suggestion: "stop
     and be seen first". The patient also sees a fixed warning message.
   - a new problem in the note ("pain in the knee") → its condition code
     (data/condition_aliases.csv, plus a few body words below), added to the
     patient's conditions for this suggestion only, so the safety grid's
     rules for it apply. A "refer" problem (e.g. shoulder pain) → no
     suggestion: a doctor decides.
2. The AI picks one action for the exercise: lower the dose, replace it
   with an exercise the rules allow (not already in the plan), pause it, or
   keep it; a short reason (our research lines are its only health facts)
   and a question for the doctor to ask the patient.
3. Code checks the answer: a replacement must be one of the options, a lower
   dose must exist, keep / lower only while the exercise is still allowed.
   A wrong or failed answer → the rules' own suggestion.

Nothing changes for the patient: the doctor applies a suggestion in the plan
editor and saves it, or dismisses it.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Callable, Literal

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from agent.conditions import Reference, has_phrase, load_reference, longest_matches, words
from agent.draft import _numbers
from agent.llm import MODEL, ask_structured
from agent.prompts import ISSUE
from store import assessments as assessment_store
from store import crossed as crossed_store
from store import main_condition as main_store
from store import plans as plan_store
from store.models import Assessment, Exercise, ExerciseIssue, Plan
from store import removals as removal_store

log = logging.getLogger(__name__)

OPTIONS = 5  # replacement options the AI chooses from
# Patients write "pain in the knee", "my back hurts": the alias file has the
# clinic's wording ("knee pain"), so a body word next to a pain word counts
# too (POC, 2026-12-10, not clinically reviewed). Same codes as the aliases.
PAIN_WORDS = {"pain", "pains", "painful", "ache", "aches", "aching", "hurt", "hurts", "hurting", "sore",
              "swelling", "swollen", "stiff", "stiffness", "cramp", "cramps", "strain", "pulled"}
BODY_WORDS = {"knee": "arthritis_knee", "knees": "arthritis_knee", "back": "chronic_back_pain",
              "hip": "arthritis_hip", "hips": "arthritis_hip", "wrist": "hand_pain", "wrists": "hand_pain",
              "hand": "hand_pain", "hands": "hand_pain", "finger": "hand_pain", "fingers": "hand_pain",
              "neck": "spondylosis", "shoulder": "shoulder_pain", "shoulders": "shoulder_pain",
              "ankle": "other_unlisted", "foot": "other_unlisted", "feet": "other_unlisted",
              "heel": "heel_pain", "heels": "heel_pain"}
DEFAULT_ASK = "Where exactly is the problem, when does it start, and does it settle with rest?"


class AIIssueAdvice(BaseModel):
    action: Literal["lower_dose", "replace", "pause", "keep"]
    replacement: str | None = Field(default=None, description="activity_type of one of OPTIONS, only for replace")
    reason: str = Field(description="One or two short sentences for the doctor")
    ask: str = Field(description="One question for the doctor to ask the patient")


def warning_signs(ref: Reference, note: str) -> list[str]:
    """The warning complaints in the note that stop exercise (their labels, once each)."""
    note_words = words(note)
    out = []
    for w in ref.warnings:
        if w.stops is not False and has_phrase(note_words, words(w.phrase)) and w.label not in out:
            out.append(w.label)
    return out


def note_codes(ref: Reference, note: str) -> list[str]:
    """Condition codes the note points to: the alias phrases, and a body word next to a pain word."""
    note_words = words(note)
    phrases = [(words(a.phrase), a.code) for a in ref.aliases if a.source == "text"]
    codes = [code for _, code in longest_matches(note_words, phrases)]
    if PAIN_WORDS & set(note_words):
        codes += [BODY_WORDS[w] for w in note_words if w in BODY_WORDS]
    return [c for i, c in enumerate(codes) if c in ref.conditions and c not in codes[:i]]


def lower_dose(ex: Exercise, sets: int, amount: float) -> dict | None:
    """One step easier: the amount one step lower, else one set fewer; None at the lowest."""
    step = ex.progression_step or 0
    if step and amount - step >= step - 1e-9:
        return {"sets": sets, "amount": round(amount - step, 2)}
    if sets > 1:
        return {"sets": sets - 1, "amount": amount}
    return None


def _dose(sets: int, amount: float, unit: str) -> str:
    return f"{sets} × {amount:g} {unit}".strip()


def _rank_options(allowed: list[dict], current: Exercise | None, in_plan: set[str]) -> list[dict]:
    """Allowed exercises not already in the plan: the same type first, then the same body part, then usefulness."""
    pool = [e for e in allowed if e["activity_type"] not in in_plan]
    same_type = (lambda e: e["exercise_type"] != current.exercise_type) if current else (lambda e: False)
    same_part = (lambda e: e["body_part"] != (current.body_part or "")) if current else (lambda e: False)
    return sorted(pool, key=lambda e: (same_type(e), same_part(e), e["rank"]))[:OPTIONS]


def _ask_ai(about: dict) -> AIIssueAdvice:
    return ask_structured(ISSUE, json.dumps(about, ensure_ascii=False, default=str), AIIssueAdvice)


def suggest(db: Session, issue: ExerciseIssue, plan: Plan,
            ask_ai: Callable[[dict], AIIssueAdvice] = _ask_ai, ref: Reference | None = None) -> dict:
    """The suggestion for one reported problem (not saved: see run())."""
    ref = ref or load_reference(db)
    made = {"made_at": datetime.now(timezone.utc).isoformat(timespec="minutes")}
    item = next((x for x in plan.exercises if x["activity_type"] == issue.activity_type), None)
    name = (item or {}).get("name") or issue.exercise_name
    signs = warning_signs(ref, issue.note)
    if signs:
        return {**made, "status": "warning", "source": "rules", "action": "pause", "signs": signs,
                "reason": f"Warning sign reported ({', '.join(signs)}): the patient should stop exercising "
                          "and be seen before any exercise is changed. No exercise is suggested."}
    found = note_codes(ref, issue.note)
    names = {c: ref.conditions[c]["name"] for c in found}
    refer = [c for c in found if ref.conditions[c]["bucket"] == "refer"]
    if refer:
        return {**made, "status": "doctor", "source": "rules", "action": "pause", "found": [names[c] for c in found],
                "reason": f"The note points to a problem our rules can't plan for ({', '.join(names[c] for c in refer)}): "
                          f"pause {name} until a doctor has checked it. No exercise is suggested."}

    a = db.scalars(select(Assessment).where(Assessment.patient_id == plan.patient_id)
                   .order_by(Assessment.created_at.desc()).limit(1)).first()
    assessment = assessment_store.assessment_dict(a)
    codes = list(plan.conditions or (a.codes if a else []))
    crossed = crossed_store.state(db, plan.patient_id, assessment)
    ex_codes = [c for c in crossed_store.active(codes, crossed) if c != "none"] or ["none"]
    all_codes = ex_codes + [c for c in found if c not in ex_codes]
    if "none" in all_codes and len(all_codes) > 1:
        all_codes.remove("none")
    age, bmi = (a.age, a.bmi) if a else (None, None)
    readings = (a.readings or {}) if a else {}
    allowed, _ = plan_store.candidates(db, all_codes, age, bmi, readings, card_codes=codes + found)
    # Fix 24: never offer an exercise a doctor removed for this patient (unless it's back in their plan)
    gone = removal_store.for_patient(db, plan.patient_id, plan.exercises)
    allowed = [e for e in allowed if e["activity_type"] not in gone]
    current = db.get(Exercise, issue.activity_type)
    still_allowed = any(e["activity_type"] == issue.activity_type for e in allowed)
    in_plan = {x["activity_type"] for x in plan.exercises}
    options = _rank_options(allowed, current, in_plan)
    easier = lower_dose(current, item["sets"], item["amount"]) if current and item else None
    unit = (item or {}).get("unit") or (current.amount_unit if current else "")
    labels = plan_store.condition_labels(db, all_codes)

    def entry(e: dict) -> dict:
        return {k: e[k] for k in ("activity_type", "name", "unit", "sets", "amount", "days_per_week")} | {"notes": ""}

    def result(source: str, action: str, reason: str, ask: str, replacement: dict | None = None) -> dict:
        out = {**made, "status": "ok", "source": source, "action": action, "reason": reason, "ask": ask,
               "found": [names[c] for c in found]}
        if action == "replace" and replacement:
            out["exercise"] = entry(replacement)
        if action == "lower_dose" and easier and item:
            out["exercise"] = {**{k: item.get(k) for k in ("activity_type", "name", "unit", "days_per_week")},
                               **easier, "notes": item.get("notes") or ""}
            out["from"] = {"sets": item["sets"], "amount": item["amount"]}
        if source == "ai":
            out["model"] = MODEL
        return out

    def rules() -> dict:
        found_text = f" with the {', '.join(names.values()).lower()} in the note" if found else ""
        if not still_allowed and options:
            o = options[0]
            return result("rules", "replace", f"{name} is no longer allowed by our rules{found_text}: "
                          f"{o['name']} is the closest allowed exercise.", DEFAULT_ASK, o)
        if still_allowed and easier:
            return result("rules", "lower_dose", f"Lower {name} to {_dose(easier['sets'], easier['amount'], unit)}: "
                          "still allowed by our rules; an easier dose may settle the problem.", DEFAULT_ASK)
        if options:
            o = options[0]
            return result("rules", "replace", f"Replace {name} with {o['name']}: allowed by our rules for "
                          f"this patient{found_text}.", DEFAULT_ASK, o)
        return result("rules", "pause", f"Pause {name} until a doctor has checked the problem: "
                      "no other exercise fits our rules.", DEFAULT_ASK)

    main = main_store.choose(db, plan.patient_id, assessment, ex_codes)
    about = {
        "patient": {"age": age, "sex": a.sex if a else None,
                    "conditions": [labels.get(c, c) for c in ex_codes if c != "none"],
                    "main_condition": [labels.get(c, c) for c in main["codes"]]},
        "plan": [{"name": x.get("name"), "dose": _dose(x["sets"], x["amount"], x.get("unit") or ""),
                  "days_a_week": x.get("days_per_week")} for x in plan.exercises],
        "problem_exercise": {"name": name, "type": current.exercise_type if current else None,
                             "dose": _dose(item["sets"], item["amount"], unit) if item else None},
        "patient_note": issue.note,
        "new_problem_in_note": [names[c] for c in found],
        "problem_exercise_still_allowed": still_allowed,
        "lower_dose": _dose(easier["sets"], easier["amount"], unit) if easier and still_allowed else None,
        "options": [{"activity_type": o["activity_type"], "name": o["name"], "type": o["exercise_type"],
                     "body_part": o["body_part"], "dose": _dose(o["sets"], o["amount"], o["unit"]),
                     "research": o["benefits"]} for o in options],
    }
    try:
        answer = ask_ai(about)
    except Exception as exc:  # the rules' suggestion stands on its own
        log.error("Issue suggestion AI call failed for issue %s: %s", issue.id, exc)
        return rules()

    by_type = {o["activity_type"]: o for o in options}
    ok = {"replace": answer.replacement in by_type,
          "lower_dose": bool(easier) and still_allowed,
          "keep": still_allowed,
          "pause": True}[answer.action]
    if not ok:
        log.warning("Issue suggestion for %s broke the rules (%s %s): rules used", issue.id, answer.action,
                    answer.replacement)
        return rules()
    # Like the draft's whys (fix 21): a number the AI didn't get from us is made up.
    known = _numbers(json.dumps(about, ensure_ascii=False, default=str))
    reason = " ".join(answer.reason.split())[:400]
    if not reason or _numbers(reason) - known:
        reason = rules()["reason"] if answer.action != "keep" else f"Keep {name} as it is: still allowed by our rules."
    ask = " ".join(answer.ask.split())[:300] or DEFAULT_ASK
    return result("ai", answer.action, reason, ask, by_type.get(answer.replacement))


def run(db: Session, issue_id: str, ask_ai: Callable[[dict], AIIssueAdvice] = _ask_ai) -> dict | None:
    """Make and save the suggestion for one problem; None if the problem or its plan is gone."""
    issue = db.get(ExerciseIssue, issue_id)
    plan = db.get(Plan, issue.plan_id) if issue else None
    if issue is None or plan is None:
        return None
    try:
        issue.suggestion = suggest(db, issue, plan, ask_ai)
        issue.suggestion_status = "done"
    except Exception as exc:  # never lose the problem itself
        log.exception("Issue suggestion failed for issue %s: %s", issue_id, exc)
        issue.suggestion_status = "failed"
    db.flush()
    return issue.suggestion
