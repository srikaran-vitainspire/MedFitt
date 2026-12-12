"""The plan's instructions as bullets, each with a kind for its colour (P2, 2026-12-10).

The patient tab shows one bullet per sentence:
  warning  red     warning signs ("Stop and phone your doctor if you get chest pain…")
  caution  orange  advice from a condition or a missing reading ("Carry your inhaler")
  effort   blue    how hard to exercise ("Walk at a pace where you can talk but not sing.")
  plain            everything else (the opening, the doctor's own lines)

Exact match with the fixed lines we write first (EFFORT, WARNING, the
conditions' patient_advice, the condition cards' advice); a sentence the doctor
edited or wrote gets its kind from key words. Warning words win over
everything: a condition's "Stop and tell your doctor if…" is red too. Nothing
is saved: worked out each time the plan is read, so old plans work as well.
Not clinically reviewed.
"""

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from store import cards as condition_cards
from store.models import Condition

# The fixed lines (agent/draft.py imports them from here).
EFFORT = "Walk at a pace where you can talk but not sing."
WARNING = ("Some puffing and mild muscle ache are normal. Stop and phone your doctor if you get chest pain or "
           "tightness, feel faint or dizzy, or are breathless and it doesn't settle with rest.")

SENTENCE_END = re.compile(r"(?<=[.!?])\s+")

# Key words, matched as whole words or phrases, case ignored.
WARNING_WORDS = ["stop and", "stop exercising", "stop the exercise", "chest pain", "chest tightness", "tightness",
                 "faint", "fainting", "dizzy", "dizziness", "breathless", "breathlessness", "palpitations",
                 "go to the hospital", "nearest hospital", "emergency"]
CAUTION_WORDS = ["inhaler", "sugar", "glucose", "insulin", "bp", "blood pressure", "bp machine", "sugar meter",
                 "medicine", "medicines", "medication", "tablet", "tablets", "don't exercise", "do not exercise",
                 "avoid", "careful", "caution"]
EFFORT_WORDS = ["talk but not sing", "pace", "breathe faster", "breathing faster", "warm up", "cool down",
                "how hard", "effort"]


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().rstrip(".!?").strip().lower()


def _words(words: list[str]) -> re.Pattern:
    return re.compile(r"\b(" + "|".join(re.escape(w) for w in words) + r")\b", re.I)


_WARN, _CAUTION, _EFFORT = _words(WARNING_WORDS), _words(CAUTION_WORDS), _words(EFFORT_WORDS)


def sentences(text: str | None) -> list[str]:
    """One per sentence, lines kept apart; empty ones dropped."""
    out = []
    for line in (text or "").splitlines():
        out += [s.strip() for s in SENTENCE_END.split(line) if s.strip()]
    return out


def fixed(db: Session) -> dict[str, str]:
    """Our own sentences, normalised, with their kind."""
    kinds = {}
    for c in db.scalars(select(Condition)):
        for s in sentences(c.patient_advice):
            kinds[_norm(s)] = "caution"
    for card in condition_cards.load(db):
        for s in sentences(card.advice):
            kinds[_norm(s)] = "caution"
    kinds[_norm(EFFORT)] = "effort"
    first, *rest = sentences(WARNING)
    kinds[_norm(first)] = "plain"  # "Some puffing and mild muscle ache are normal."
    for s in rest:
        kinds[_norm(s)] = "warning"
    return kinds


def kind_of(sentence: str, known: dict[str, str]) -> str:
    if _WARN.search(sentence):
        return "warning"
    exact = known.get(_norm(sentence))
    if exact:
        return exact
    if _CAUTION.search(sentence):
        return "caution"
    if _EFFORT.search(sentence):
        return "effort"
    return "plain"


def bullets(db: Session, text: str | None) -> list[dict]:
    known = fixed(db)
    return [{"text": s, "kind": kind_of(s, known)} for s in sentences(text)]
