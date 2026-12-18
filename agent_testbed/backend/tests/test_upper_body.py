"""Upper-body strength (research/UPPER_BODY_STRENGTH.md, 2026-12-18): with
main conditions, the upper-body place stays strength work when one is allowed;
a hand or shoulder exercise then gets no place (the doctor can add it), and
the options with the fewest cautions for that pain come first."""
from store import plans
from tests.test_balance_slot import slots

# bd8b445c: 50 M, diabetes and BP main, hand and shoulder pain, knee, hip, back, neck, BMI 30.8
P = ["arthritis_hip", "arthritis_knee", "bp_controlled", "chronic_back_pain", "diabetes_controlled",
     "hand_pain", "obesity", "shoulder_pain", "spondylosis"]
MAIN = ["bp_controlled", "diabetes_controlled"]
HAND = {"fist_open", "finger_spread", "thumb_touch", "towel_squeeze"}
SHOULDER = {"pendulum", "wall_climb", "cross_body_stretch", "shoulder_squeeze"}


def test_main_conditions_keep_the_upper_body_place(db):
    s = slots(db, P, MAIN, 50, 30.8)
    assert "hand" not in s and "shoulder" not in s
    assert s["upper-body strength"][0] == "bottle_curl"  # fewest hand/shoulder cautions
    assert "bottle_press" not in s["upper-body strength"]  # avoid for shoulder pain
    assert not (HAND | SHOULDER) & {k for v in s.values() for k in v}


def test_hand_as_main_still_takes_the_upper_body_place(db):
    s = slots(db, P, ["hand_pain"], 50, 30.8)
    assert set(s["hand"]) <= HAND and "upper-body strength" not in s


def test_no_main_condition_is_as_before(db):
    allowed, _ = plans.candidates(db, P, 50, 30.8, {}, card_codes=P)
    assert plans.body_places(allowed) == {"hand": "upper-body strength", "shoulder": "balance"}
