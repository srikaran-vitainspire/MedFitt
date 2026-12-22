"""Age bands (2026-12-22, the client's 18-39, 40-59, 60+): the exercises are the
same in every band (60+ only loses floor and high-impact ones); the starting
dose moves. 18-39: one step above the defaults, only with a known BMI from
18.5 to under 30 and no reading rule or missing-reading card; 40-59: the
defaults; 60+: one step below. Ages covered: 18 to 84 (app/clinic.py)."""
from app.clinic import MAX_AGE, MIN_AGE, in_age_range
from store import plans

BP = ["bp_controlled"]
BP_OK = {"bp": {"sys": 120.0, "dia": 80.0, "date": "2026-12-20"}}
BP_HIGH = {"bp": {"sys": 150.0, "dia": 95.0, "date": "2026-12-20"}}


def dose(db, kind, age, bmi, readings, codes=BP):
    allowed, rules = plans.candidates(db, codes, age, bmi, readings, card_codes=codes)
    return next(e["amount"] for e in allowed if e["activity_type"] == kind), rules


def test_the_three_bands_start_walking_at_15_10_and_5_minutes(db):
    assert dose(db, "walk", 30, 24.0, BP_OK)[0] == 15   # 18-39: default 10 + one step of 5
    assert dose(db, "walk", 45, 24.0, BP_OK)[0] == 10   # 40-59: the default
    assert dose(db, "walk", 65, 24.0, BP_OK)[0] == 5    # 60+: one step below


def test_39_steps_up_and_40_does_not(db):
    assert dose(db, "sit_to_stand", 39, 24.0, BP_OK)[0] == 7
    assert dose(db, "sit_to_stand", 40, 24.0, BP_OK)[0] == 5


def test_the_step_up_says_so(db):
    _, rules = dose(db, "walk", 30, 24.0, BP_OK)
    assert any(r.startswith("Doses one step above the defaults: age 30") for r in rules)


def test_bmi_30_or_more_keeps_the_defaults_and_says_why(db):
    amount, rules = dose(db, "walk", 30, 31.0, BP_OK)
    assert amount == 10
    assert any("not one step above for age 30: BMI 31.0 >= 30" in r for r in rules)


def test_underweight_or_unknown_bmi_keeps_the_defaults(db):
    assert dose(db, "walk", 30, 17.5, BP_OK)[0] == 10
    assert dose(db, "walk", 30, None, BP_OK)[0] == 10


def test_bp_above_target_keeps_the_defaults(db):
    amount, rules = dose(db, "walk", 30, 24.0, BP_HIGH)
    assert amount == 10
    assert any("a reading rule applies" in r for r in rules)


def test_a_missing_reading_card_keeps_the_defaults(db):
    # BP with no BP reading: its card leaves holding and vigorous out, so no step up
    assert dose(db, "walk", 30, 24.0, {})[0] == 10
    # diabetes with no sugar or HbA1c reading: sugar not known
    assert dose(db, "walk", 30, 24.0, {}, ["diabetes_controlled"])[0] == 10


def test_only_18_to_39_gets_the_step_up():
    assert plans.younger_step_up(30, 24.0, []) == (True, None)
    assert plans.younger_step_up(45, 24.0, []) == (False, None)
    assert plans.younger_step_up(None, 24.0, []) == (False, None)


def test_every_younger_dose_is_within_the_limits(db):
    allowed, _ = plans.candidates(db, BP, 30, 24.0, BP_OK, card_codes=BP)
    for e in allowed:  # one at a time: a plan may hold at most 5
        x = {"activity_type": e["activity_type"], "sets": e["sets"], "amount": e["amount"]}
        assert plans.violations(db, [x], BP, BP_OK) == [], e["activity_type"]


def test_ages_covered():
    assert (MIN_AGE, MAX_AGE) == (18, 84)
    assert in_age_range(18) and in_age_range(84) and in_age_range(None)  # no age recorded: allowed
    assert not in_age_range(17) and not in_age_range(85)


def test_outside_ages_is_not_not_found():
    from app.clinic import NOT_FOUND, OutsideAges
    assert NOT_FOUND == "Patient not found"
    message = str(OutsideAges(90))
    assert message.startswith("This patient is 90: outside the ages the agent covers (18 to 84).")
    assert isinstance(OutsideAges(90), ValueError)  # the callers that catch "unknown patient" still stop
