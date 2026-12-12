"""The weekly timetable (2026-12-10): which exercise on which day of the plan's week.

The plan's week starts on the day the doctor approved it: Day 1 is the
approval day, Day 8 starts week 2, and so on. So the same plan day always
falls on the same weekday ("Sit to Stand: Wed, Fri, Sun"). The timetable is
built by code from each exercise's days a week, never by the AI, and is the
same every time for the same plan (nothing is stored: a doctor's edit
rebuilds it from the same Day 1).

Rules (research/HYPERTENSION.md, DIABETES.md, ASTHMA.md; POC, not clinically reviewed):
1. Every day (7 days a week): all 7 days.
2. Strength and holding exercises (up to 3 days a week): never on two days
   in a row, also across weeks (Day 7 and the next Day 1). 4 days a week:
   Day 1, 3, 5, 7. Different strength exercises may have different days.
3. Everything else: spread evenly over the week (rest days apart).
4. Within those rules the whole week is made as even as possible: every
   combination is tried and the one whose days have the most even number
   of exercises wins (2026-12-10, the user's choice: "everything should be
   even"). Ties go to the earliest days, so the result never changes.

Days are numbered 1 to 7 here and in the API.
"""
from __future__ import annotations

from itertools import combinations, product

from sqlalchemy import select
from sqlalchemy.orm import Session

from store.models import Exercise

WEEK = 7
STRENGTH_TYPES = {"strength", "isometric"}

# Everything that isn't strength: an even spread, turned to any start day (0-based day index).
SPREAD = {1: [0], 2: [0, 3], 3: [0, 2, 4], 4: [0, 1, 3, 5], 5: [0, 1, 2, 4, 5], 6: [0, 1, 2, 3, 4, 5]}
EXHAUSTIVE_LIMIT = 200_000  # combinations tried in full; a bigger plan is placed one exercise at a time


def _days(value) -> int:
    """Days a week, kept within 1..7 (a missing value means every day)."""
    try:
        n = int(value)
    except (TypeError, ValueError):
        return WEEK
    return min(max(n, 1), WEEK)


def _apart(days: tuple[int, ...]) -> bool:
    """No two days next to each other, Day 7 and the next Day 1 included."""
    s = set(days)
    return not any((d + 1) % WEEK in s for d in s)


def _options(n: int, kind_type: str | None) -> list[tuple[int, ...]]:
    """The day sets an exercise may take, earliest first."""
    if n == WEEK:
        return [tuple(range(WEEK))]
    if kind_type in STRENGTH_TYPES and n <= 3:
        return [c for c in combinations(range(WEEK), n) if _apart(c)]
    if kind_type in STRENGTH_TYPES and n == 4:
        return [(0, 2, 4, 6)]
    rotations = {tuple(sorted((d + start) % WEEK for d in SPREAD[n])) for start in range(WEEK)}
    return sorted(rotations)


def _score(load: list[int]) -> int:
    return sum(x * x for x in load)


def week_schedule(items: list[tuple[str, int, str | None]]) -> dict[str, list[int]]:
    """{activity_type: [plan days 1..7]} for [(activity_type, days a week, exercise type)].

    Deterministic: the same exercises give the same timetable."""
    names = [kind for kind, _, _ in items]
    options = [_options(_days(n), kind_type) for _, n, kind_type in items]
    total = 1
    for o in options:
        total *= len(o)

    if total <= EXHAUSTIVE_LIMIT:
        best = None
        for combo in product(*options):
            load = [0] * WEEK
            for days in combo:
                for d in days:
                    load[d] += 1
            score = _score(load)
            if best is None or score < best[0]:  # ties: the first, i.e. the earliest days
                best = (score, combo)
        chosen = list(best[1]) if best else []
    else:  # many exercises: the most days first, each where the week stays most even
        load = [0] * WEEK
        chosen = [()] * len(items)
        for i in sorted(range(len(items)), key=lambda i: (-_days(items[i][1]), i)):
            pick = min(options[i], key=lambda days: _score([x + (d in days) for d, x in enumerate(load)]))
            chosen[i] = pick
            for d in pick:
                load[d] += 1
    return {name: [d + 1 for d in days] for name, days in zip(names, chosen)}


def schedule_for(db: Session, exercises: list[dict]) -> dict[str, list[int]]:
    """The timetable of a plan's (or draft's) exercises: the doctor's days a
    week, else the exercise's default; the exercise's type from the table."""
    kinds = [x.get("activity_type") for x in exercises if x.get("activity_type")]
    table = {e.activity_type: e for e in db.scalars(select(Exercise).where(Exercise.activity_type.in_(kinds)))}
    items = []
    for x in exercises:
        kind = x.get("activity_type")
        if not kind:
            continue
        ex = table.get(kind)
        items.append((kind, x.get("days_per_week") or (ex.days_per_week if ex else None),
                      ex.exercise_type if ex else None))
    return week_schedule(items)
