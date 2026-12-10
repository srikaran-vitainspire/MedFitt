"""The weekly timetable (store.schedule, 2026-12-10): which exercise on which
plan day (Day 1 = the approval day). Pure code: no database, no AI."""
import itertools
import random

import pytest

from store.schedule import week_schedule

# P1's plan: walking 5 days, two strength 3 days, balance 3 days, breathing every day.
P1 = [("walk", 5, "aerobic"), ("sit_to_stand", 3, "strength"), ("wall_pushup", 3, "strength"),
      ("single_leg_stand", 3, "balance"), ("slow_breathing", 7, "breathing")]


def next_to_each_other(days):
    """Two days in a row, within the week (Day 7 and the next Day 1 included)."""
    s = set(days)
    return any(d % 7 + 1 in s for d in s) and len(s) < 7


def loads(table):
    return [sum(d in days for days in table.values()) for d in range(1, 8)]


def test_p1():
    t = week_schedule(P1)
    assert not next_to_each_other(t["sit_to_stand"]) and not next_to_each_other(t["wall_pushup"])
    assert t["slow_breathing"] == [1, 2, 3, 4, 5, 6, 7]
    assert len(t["walk"]) == 5 and len(t["single_leg_stand"]) == 3
    assert loads(t) == [3] * 7  # 21 exercise-days: exactly 3 every day


def test_p1_current_plan_three_strength_exercises_are_split():
    # 9 Dec: three strength exercises 3 days a week, breathing every day.
    t = week_schedule([("sit_to_stand", 3, "strength"), ("wall_pushup", 3, "strength"),
                       ("standing_hip_abduction", 3, "strength"), ("slow_breathing", 7, "breathing")])
    assert max(loads(t)) - min(loads(t)) <= 1  # not 4 on three days and 1 on the others
    for k in ("sit_to_stand", "wall_pushup", "standing_hip_abduction"):
        assert not next_to_each_other(t[k])


def test_each_exercise_gets_its_number_of_days():
    t = week_schedule([(f"x{n}", n, kind) for n in range(1, 8)
                       for kind in ("aerobic", "strength", "balance", "mobility")])
    for kind, days in t.items():
        assert len(days) == int(kind[1]) and len(set(days)) == len(days)
        assert all(1 <= d <= 7 for d in days)


@pytest.mark.parametrize("n", [1, 2, 3])
def test_strength_never_on_two_days_in_a_row(n):
    days = week_schedule([("sit_to_stand", n, "strength"), ("wall_sit", n, "isometric")])
    assert not next_to_each_other(days["sit_to_stand"]) and not next_to_each_other(days["wall_sit"])


def test_four_strength_days_dont_touch_within_the_week():
    days = week_schedule([("sit_to_stand", 4, "strength")])["sit_to_stand"]
    assert days == [1, 3, 5, 7]  # Day 7 and the next Day 1 do touch: 4 days can't avoid it


def test_the_same_plan_always_gives_the_same_timetable():
    assert week_schedule(P1) == week_schedule(P1)


def test_missing_or_odd_days_mean_every_day_or_are_kept_in_range():
    t = week_schedule([("a", None, "aerobic"), ("b", 0, "mobility"), ("c", 12, "stretch")])
    assert t == {"a": [1, 2, 3, 4, 5, 6, 7], "b": [1], "c": [1, 2, 3, 4, 5, 6, 7]}


def test_random_plans_stay_valid():
    rng = random.Random(10)
    kinds = ["aerobic", "strength", "isometric", "balance", "mobility", "stretch", "breathing"]
    for _ in range(300):
        plan = [(f"e{i}", rng.randint(1, 7), rng.choice(kinds)) for i in range(rng.randint(1, 5))]
        t = week_schedule(plan)
        for name, n, kind in plan:
            assert len(t[name]) == n
            if kind in ("strength", "isometric") and n <= 3:
                assert not next_to_each_other(t[name])
        total = sum(n for _, n, _ in plan)
        assert max(loads(t)) - min(loads(t)) <= max(1, -(-total // 7))  # never lopsided


def test_the_spread_keeps_the_days_even():
    # Three 3-day mobility exercises: one each day except one, not all on the same days.
    t = week_schedule([(f"m{i}", 3, "mobility") for i in range(3)])
    assert max(loads(t)) <= 2
    assert len({tuple(d) for d in t.values()}) == 3
    assert list(itertools.chain(*t.values()))  # placed
