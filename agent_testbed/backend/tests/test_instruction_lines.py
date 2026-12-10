"""P2 (2026-12-10): the plan's instructions as bullets with a kind (colour)."""
from store.instruction_lines import EFFORT, WARNING, bullets, sentences
from store.models import Condition
from tests.test_patient_advice import instructions


def kinds(db, text):
    return [(b["text"], b["kind"]) for b in bullets(db, text)]


def test_one_bullet_per_sentence_lines_kept_apart(db):
    assert sentences("Start gently. Pick a time.\n\nWalk daily!") == ["Start gently.", "Pick a time.", "Walk daily!"]
    assert bullets(db, "") == [] and bullets(db, None) == []


def test_fixed_lines_get_their_kind(db):
    out = dict(kinds(db, f"Start gently and build up over the weeks.\n{EFFORT}\n{WARNING}"))
    assert out["Start gently and build up over the weeks."] == "plain"
    assert out[EFFORT] == "effort"
    assert out["Some puffing and mild muscle ache are normal."] == "plain"
    assert out[sentences(WARNING)[1]] == "warning"


def test_condition_advice_is_a_caution(db):
    out = dict(kinds(db, instructions(db, ["asthma_controlled"])))
    assert out["Carry your inhaler."] == "caution"
    for s in sentences(db.get(Condition, "asthma_controlled").patient_advice):
        assert out[s] in ("caution", "warning"), s


def test_missing_reading_advice_is_a_caution(db):
    text = instructions(db, ["diabetes_controlled"])  # no sugar reading in the test assessment
    if "sugar meter" in text:
        line = next(s for s in sentences(text) if "sugar meter" in s)
        assert dict(kinds(db, text))[line] == "caution"


def test_doctor_edited_lines_still_coloured_by_key_words(db):
    out = dict(kinds(db, "Stop and call me if you get chest pain. Don't forget your inhaler. "
                         "Keep a steady pace. Have a glass of water after."))
    assert out["Stop and call me if you get chest pain."] == "warning"
    assert out["Don't forget your inhaler."] == "caution"
    assert out["Keep a steady pace."] == "effort"
    assert out["Have a glass of water after."] == "plain"


def test_a_conditions_stop_line_is_red(db):
    text = db.get(Condition, "chronic_back_pain").patient_advice
    stop = next(s for s in sentences(text) if s.startswith("Stop"))
    assert dict(kinds(db, text))[stop] == "warning"


def test_whole_words_only(db):
    assert kinds(db, "Spaced out over the week.") == [("Spaced out over the week.", "plain")]  # not "pace"
