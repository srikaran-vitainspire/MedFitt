"""The chat agent's tools (fix 18, phase 1): read-only, one patient, no AI."""
import json

from agent import tools
from agent.prompts import DOCTOR_CHAT, core_block, status_block

from contextlib import contextmanager

import pytest

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from agent import main as agent_main
from agent import nodes

def context():
    """069d26fe-like: tinea, BP and pulse at two visits, nothing at the third."""
    return {"patient": {"age": 57, "sex": "M"}, "body": {"bmi": 21},
            "visits": [{"date": "2026-10-19", "diagnosis_provisional": "Tinea", "vitals": {"bp": "121/85", "pulse": 79}},
                       {"date": "2026-09-08", "diagnosis_provisional": "Tinea", "vitals": {"bp": "118/80", "pulse": 98}},
                       {"date": "2026-08-10", "complaint": "itching", "vitals": {}}]}


def test_visits_between_two_dates():
    out = tools.get_visits(context(), from_date="2026-09-01", to_date="2026-10-31")
    assert [v["date"] for v in out["visits"]] == ["2026-10-19", "2026-09-08"]


def test_last_n_visits():
    assert [v["date"] for v in tools.get_visits(context(), last_n=1)["visits"]] == ["2026-10-19"]


def test_no_visit_in_the_range_says_so():
    out = tools.get_visits(context(), from_date="2025-01-01", to_date="2025-12-31")
    assert out["visits"] == [] and out["note"].startswith("No visit found")


def test_a_bad_date_is_an_error_not_a_crash():
    assert "error" in tools.get_visits(context(), from_date="Sept 2026")


def test_bp_keeps_both_numbers_newest_first():
    out = tools.get_readings(context(), "BP")
    assert out["readings"] == [{"date": "2026-10-19", "value": "121/85"}, {"date": "2026-09-08", "value": "118/80"}]


def test_pulse_with_its_status():
    out = tools.get_readings(context(), "pulse")
    assert [r["value"] for r in out["readings"]] == [79, 98]
    assert out["status"].startswith("Pulse:")


def test_a_missing_reading_is_not_known():
    out = tools.get_readings(context(), "sugar")
    assert out["readings"] == [] and "not known" in out["note"]


def test_an_unknown_reading_is_an_error():
    assert "error" in tools.get_readings(context(), "cholesterol")



# ── Step 2: exercises (the in-memory reference data: the `db` fixture) ──────

CROSSED = {"skin_fungal": {"by": "d1", "at": "2026-12-02", "note": None}}


def p2(**more):
    """069d26fe-like: asthma and tinea, 57, BMI 21, no recent SpO2."""
    return {"codes": ["asthma_controlled", "skin_fungal"], "age": 57, "bmi": 21,
            "readings": {"bmi": {"value": 21, "date": "2026-10-19"}}, **more}


def p1(**more):
    """6959e408-like: BP, obesity and tinea, 57, BMI 31.2."""
    return {"codes": ["bp_controlled", "obesity", "skin_fungal"], "age": 57, "bmi": 31.2,
            "readings": {"bmi": {"value": 31.2, "date": "2026-10-27"}}, **more}


def test_tinea_leaves_glute_bridge_out(db):
    out = tools.check_exercise(db, p2(), "glute bridge")
    assert out["allowed"] is False and "Not advised for Fungal skin infection" in out["why"][0]


def test_crossed_out_tinea_allows_glute_bridge(db):
    out = tools.check_exercise(db, p2(crossed=CROSSED), "Glute Bridge")
    assert out["allowed"] is True and out["position"] == "floor"
    assert out["crossed_out"] == ["Fungal skin infection (tinea) (crossed out on 2026-12-02: not counted)"]


def test_bmi_30_still_leaves_glute_bridge_out_after_the_cross_out(db):
    out = tools.check_exercise(db, p1(crossed=CROSSED), "Glute Bridge")
    assert out["allowed"] is False and "BMI 31.2 >= 30" in out["why"][0]


def test_every_rule_is_named_with_its_reason(db):
    """P1 retest 2026-12-08: tinea and BMI 31.2 both leave Glute Bridge out; the chat named only
    tinea, with no reason, and then said his weight played no part."""
    why = tools.check_exercise(db, p1(), "Glute Bridge")["why"]
    assert len(why) == 2
    assert why[0].startswith("Not advised for Fungal skin infection") and "mat" in why[0]  # the grid's own reason
    assert "BMI 31.2 >= 30" in why[1] and "getting down to the floor" in why[1]


def test_one_rule_only_when_only_one_applies(db):
    why = tools.check_exercise(db, p2(), "Glute Bridge")["why"]
    assert len(why) == 1 and "mat" in why[0]


def test_left_out_reasons_is_empty_for_an_allowed_exercise(db):
    from store import plans as plan_store
    assert plan_store.left_out_reasons(db, "wall_pushup", p1()["codes"], 57, 31.2, p1()["readings"]) == []


def test_the_prompt_asks_for_every_reason():
    assert "give every reason check_exercise lists" in DOCTOR_CHAT


def test_a_reading_rule_says_why(db):
    out = tools.check_exercise(db, p2(), "Running")
    assert out["allowed"] is False and out["why"][0].startswith("SpO2 not known")


def test_a_doctor_writes_the_plan(db):
    out = tools.check_exercise(db, p2(doctor_writes=["Chest pain (visit 2026-10-19)"]), "Walking")
    assert out["allowed"] is False and out["why"][0].startswith("A doctor writes")


def test_a_misspelt_exercise_gets_a_suggestion(db):
    assert "Did you mean: Glute Bridge?" in tools.check_exercise(db, p2(), "glute brige")["error"]


def test_the_programme_by_type(db):
    out = tools.list_programme(db, p2(), "balance")
    names = [e["name"] for e in out["exercises"]]
    assert "Standing on One Leg" in names and all(e["type"] == "balance" for e in out["exercises"])
    assert any(line.startswith("Not advised for Fungal skin infection") for line in out["left_out"])


def test_an_unknown_type_is_an_error(db):
    assert "error" in tools.list_programme(db, p2(), "yoga")

    # ── Step 3: the draft, the plan, our research ───────────────────────────────

def test_no_draft_and_no_plan_say_so():
    assert tools.get_draft({})["note"] == "No draft is waiting for review."
    assert tools.get_plan({})["note"] == "No plan has been approved for this patient yet."


def test_the_draft_without_ids_or_empty_fields():
    draft = {"id": "p1", "status": "pending", "source": "ai", "exercises": [{"name": "Walking"}],
             "reason": "Why this draft …", "ask_first": [], "review_note": None}
    assert tools.get_draft({"pending_plan": draft}) == {
        "balanced": {"source": "ai", "exercises": [{"name": "Walking"}], "reason": "Why this draft …"},
        "main": None, "note": tools.NO_MAIN}


def test_a_doctor_must_write_draft_says_so():
    out = tools.get_draft({"pending_plan": {"source": "doctor", "reason": "A doctor must write this plan"}})
    assert out["balanced"]["note"].startswith("No AI or rules draft")
    assert out["main"] is None and out["note"] == tools.NO_MAIN_SEVERE


def test_both_drafts_are_given():
    # 2026-12-23 (KNOWN_ISSUES #15): the chat sees the main-condition draft too
    main = {"id": "p2", "source": "rules", "exercises": [{"name": "Arm Curl"}],
            "main_condition": {"codes": ["diabetes_controlled"], "by": "doctor recorded", "note": None}}
    out = tools.get_draft({"pending_plan": {"source": "ai", "exercises": [{"name": "Walking"}]}, "pending_main": main})
    assert out["balanced"]["exercises"] == [{"name": "Walking"}]
    assert out["main"] == {"source": "rules", "exercises": [{"name": "Arm Curl"}],
                           "main_condition": main["main_condition"]}
    assert out["note"] == tools.BOTH_DRAFTS


def test_research_for_one_exercise(db):
    out = tools.get_research(db, {"codes": ["bp_controlled", "obesity", "skin_fungal"]}, "walking")
    by_condition = {line["condition"]: line["evidence"] for line in out["research"]}
    assert "4-5 mmHg" in by_condition["BP"] and "cool time of day" in by_condition["Tinea"]


def test_no_research_line_says_so(db):
    out = tools.get_research(db, {"codes": ["skin_fungal"]}, "Glute Bridge")
    assert out["research"] == [] and out["note"].startswith("No research line")

    # ── Step 4: the tools as the AI sees them ───────────────────────────────────

@pytest.fixture
def ai_tools(db, monkeypatch):
    """The AI's tools, reading the in-memory reference data."""
    @contextmanager
    def same_db():
        yield db
    monkeypatch.setattr(tools, "_session", same_db)
    return {t.name: t for t in tools.TOOLS}


def graph_state():
    return {"context": context(), "facts": p2()}


def test_every_tool_is_offered(ai_tools):
    assert set(ai_tools) == {"get_visits", "get_readings", "check_exercise", "list_programme",
                             "get_draft", "get_plan", "get_progress", "get_problems", "get_research", "propose_change"}


def test_the_ai_never_sees_or_passes_the_patient(ai_tools):
    for t in ai_tools.values():
        assert "state" not in t.tool_call_schema.model_json_schema().get("properties", {})


def test_a_tool_reads_the_patient_from_the_graph_state(ai_tools):
    out = ai_tools["check_exercise"].invoke({"name": "Glute Bridge", "state": graph_state()})
    assert out["allowed"] is False


def test_a_record_tool(ai_tools):
    out = ai_tools["get_visits"].invoke({"last_n": 1, "state": graph_state()})
    assert out["visits"][0]["date"] == "2026-10-19"


def test_a_failing_tool_is_an_error_for_the_ai_not_a_crash(ai_tools, monkeypatch):
    def broken(*args):
        raise RuntimeError("database down")
    monkeypatch.setattr(tools, "check_exercise", broken)
    out = ai_tools["check_exercise"].invoke({"name": "Glute Bridge", "state": graph_state()})
    assert out["error"].startswith("The tool failed (RuntimeError)")




# ── Step 5b: the agent node (a fake model, no AI) ───────────────────────────

CALL = {"name": "check_exercise", "args": {"name": "Glute Bridge"}, "id": "c1"}


@pytest.fixture
def fake_model(monkeypatch):
    """The model asks for check_exercise, or answers when it may not call a tool."""
    seen = {}

    def ask(system, messages, tools_, answer_now=False):
        seen.update(messages=messages, answer_now=answer_now, tools=[t.name for t in tools_])
        if answer_now:
            return AIMessage(content=[{"type": "text", "text": "**Glute Bridge** is left out for tinea."}])
        return AIMessage(content="", tool_calls=[CALL])

    monkeypatch.setattr(nodes, "ask_with_tools", ask)
    monkeypatch.setattr(nodes, "_system", lambda state: "SYSTEM")
    return seen


def test_the_agent_asks_for_a_tool_and_counts_it(fake_model):
    out = nodes.agent({"messages": [HumanMessage("Can he do Glute Bridge?")], "tool_calls": 0})
    assert out["tool_calls"] == 1 and out["messages"][0].tool_calls[0]["name"] == "check_exercise"
    assert fake_model["answer_now"] is False and "check_exercise" in fake_model["tools"]


def test_after_five_tool_calls_it_must_answer(fake_model):
    out = nodes.agent({"messages": [HumanMessage("Can he do Glute Bridge?")], "tool_calls": 5})
    assert fake_model["answer_now"] is True and "tool_calls" not in out
    assert out["messages"][0].content == "Glute Bridge is left out for tinea."  # plain text


def test_earlier_turns_are_sent_as_they_happened(fake_model):
    """P2, 2 Dec: with old tool calls left out, or their results shrunk to a stub, the model
    saw answers its visible results didn't support and told the doctor they were "not verified"."""
    result = '{"allowed": false, "why": ["Not advised for Fungal skin infection (tinea): Glute Bridge."]}'
    old = [HumanMessage("Can he do Glute Bridge?"), AIMessage(content="", tool_calls=[{**CALL, "id": "o1"}]),
           ToolMessage(content=result, tool_call_id="o1"), AIMessage(content="No: tinea.")]
    nodes.agent({"messages": [*old, HumanMessage("What was his pulse?")], "tool_calls": 0})
    sent = fake_model["messages"]
    assert [type(m).__name__ for m in sent] == ["HumanMessage", "AIMessage", "ToolMessage", "AIMessage", "HumanMessage"]
    assert sent[1].tool_calls[0]["name"] == "check_exercise"
    assert sent[2].content == result  # the full result, not a stub
    assert sent[3].content == "No: tinea."  # the answer as given: nothing added


def test_only_the_last_turns_are_sent(fake_model, monkeypatch):
    monkeypatch.setattr(nodes, "HISTORY_TURNS", 1)
    old = [HumanMessage("q1"), AIMessage(content="", tool_calls=[{**CALL, "id": "o1"}]),
           ToolMessage(content="{}", tool_call_id="o1"), AIMessage(content="a1"),
           HumanMessage("q2"), AIMessage(content="", tool_calls=[{**CALL, "id": "o2"}]),
           ToolMessage(content="{}", tool_call_id="o2"), AIMessage(content="a2")]
    nodes.agent({"messages": [*old, HumanMessage("q3")], "tool_calls": 0})
    sent = fake_model["messages"]
    assert sent[0].content == "q2" and sent[2].tool_call_id == "o2" and sent[-1].content == "q3"
    assert len(sent) == 5  # q2, its call, its result, a2, q3: never a result cut off from its call


def test_the_prompt_says_not_to_correct_earlier_answers():
    assert "Don't re-check or correct earlier answers" in DOCTOR_CHAT
    assert "Looked up for this answer" not in DOCTOR_CHAT


def test_this_turns_tool_results_are_sent(fake_model):
    turn = [HumanMessage("Can he do Glute Bridge?"), AIMessage(content="", tool_calls=[CALL]),
            ToolMessage(content='{"allowed": false}', tool_call_id="c1")]
    nodes.agent({"messages": turn, "tool_calls": 1})
    assert isinstance(fake_model["messages"][-1], ToolMessage)


def test_an_ai_failure_is_unavailable(monkeypatch):
    def down(*args, **kwargs):
        raise RuntimeError("no key")
    monkeypatch.setattr(nodes, "ask_with_tools", down)
    monkeypatch.setattr(nodes, "_system", lambda state: "SYSTEM")
    with pytest.raises(nodes.AgentUnavailable):
        nodes.agent({"messages": [HumanMessage("Hi")], "tool_calls": 0})

# ── Step 5b: the whole loop (a fake model, no database) ─────────────────────

@pytest.fixture
def loop(monkeypatch):
    """The real graph, with the record and the prompt faked and no checkpointer."""
    monkeypatch.setattr(nodes, "load_context",
                        lambda state: {"context": context(), "facts": p2(), "conditions": [], "tool_calls": 0})
    monkeypatch.setattr(nodes, "_system", lambda state: "SYSTEM")
    return agent_main.build_graph(checkpointer=None)


def test_the_loop_looks_up_then_answers(loop, monkeypatch):
    def ask(system, messages, tools_, answer_now=False):
        if isinstance(messages[-1], ToolMessage):  # the tool's result is back: answer from it
            return AIMessage(content=f"From the record: {messages[-1].content[:60]}")
        return AIMessage(content="", tool_calls=[{"name": "get_visits", "args": {"last_n": 1}, "id": "c1"}])
    monkeypatch.setattr(nodes, "ask_with_tools", ask)
    out = loop.invoke({"messages": [HumanMessage("When was the last visit?")]})
    assert [type(m).__name__ for m in out["messages"]] == ["HumanMessage", "AIMessage", "ToolMessage", "AIMessage"]
    assert "2026-10-19" in out["messages"][-1].content
    assert nodes.looked_up(out["messages"]) == ["the last visit"]


def test_the_loop_stops_after_five_tool_calls(loop, monkeypatch):
    def ask(system, messages, tools_, answer_now=False):
        if answer_now:
            return AIMessage(content="Here is what I found.")
        return AIMessage(content="", tool_calls=[{"name": "get_visits", "args": {}, "id": f"c{len(messages)}"}])
    monkeypatch.setattr(nodes, "ask_with_tools", ask)
    out = loop.invoke({"messages": [HumanMessage("Tell me everything")]})
    assert out["tool_calls"] == 5 and out["messages"][-1].content == "Here is what I found."
    assert sum(isinstance(m, ToolMessage) for m in out["messages"]) == 5


def test_looked_up_in_plain_words():
    calls = [{"name": "get_readings", "args": {"metric": "bp"}, "id": "1"},
             {"name": "check_exercise", "args": {"name": "Glute Bridge"}, "id": "2"},
             {"name": "get_visits", "args": {"from_date": "2026-08-01", "to_date": "2026-09-30"}, "id": "3"},
             {"name": "check_exercise", "args": {"name": "Glute Bridge"}, "id": "4"},
             {"name": "get_draft", "args": {}, "id": "5"}]
    messages = [HumanMessage("old"), AIMessage(content="", tool_calls=[{**calls[4], "id": "0"}]),
                HumanMessage("now"), AIMessage(content="", tool_calls=calls)]
    assert nodes.looked_up(messages) == ["BP readings", "Glute Bridge check", "visits 2026-08-01 to 2026-09-30",
                                         "the drafts"]

# ── Step 6: the prompt and the short core ───────────────────────────────────

def full_context():
    return {**context(), "vital_flags": [], "medicines": [], "alerts": {}, "history_other": [],
            "conditions": {"doctor_recorded": ["Asthma"], "recent_diagnoses": ["Tinea"]},
            "care": {"visit_count": 3, "recent_complaints": ["itching"]},
            "pending_plan": {"source": "ai", "requested_on": "2026-12-02", "exercises": [{"name": "Walking"}]},
            "doctor_plan": None, "assessment": {"codes": ["skin_fungal"]}, "chat_conditions": "- Tinea"}


def test_the_prompt_names_every_tool():
    assert all(t.name in DOCTOR_CHAT for t in tools.TOOLS)


def test_the_core_leaves_out_what_the_tools_give():
    core = json.loads(core_block({"context": full_context()}))
    assert core["patient"]["age"] == 57 and core["conditions"] == {"doctor_recorded": ["Asthma"]}
    assert not {"visits", "pending_plan", "doctor_plan", "assessment"} & set(core)


def test_the_status_lines():
    ctx = full_context()
    assert status_block(ctx) == ("- A draft is waiting for review (ai draft, 2026-12-02): get_draft.\n"
                                 "- No approved plan yet.")
    ctx |= {"pending_plan": {"source": "doctor", "requested_on": "2026-12-01"}, "doctor_plan": {"given_on": "2026-11-20"},
            "open_case": {"urgency": "high", "opened_on": "2026-11-02", "reason": "Chest pain"}}
    lines = status_block(ctx).splitlines()
    assert lines[0].startswith("- Waiting since 2026-12-01: a doctor must write this plan")
    assert lines[1:] == ["- An approved plan, given on 2026-11-20: get_plan.",
                         "- An open concern (high, 2026-11-02): Chest pain"]


def test_the_status_line_names_both_drafts():
    ctx = full_context() | {"pending_main": {"source": "rules", "requested_on": "2026-12-02"}}
    assert status_block(ctx).splitlines()[0] == (
        "- Two drafts are waiting for review (2026-12-02): the balanced plan (ai draft) and the "
        "main-condition plan (rules draft): get_draft.")


def test_the_system_prompt_is_the_short_core():
    system = nodes._system({"context": full_context()})
    assert "\nSTATUS\n" in system and "\nPATIENT\n" in system and "\nCONDITIONS\n- Tinea" in system
    assert "\nEXERCISES\n" not in system and '"visits"' not in system


# ── 2026-12-08, P2 retest: a condition crossed out mid-chat ─────────────────

TINEA_OUT = {"skin_fungal": {"by": "d1", "at": "2026-12-08", "note": None}}


def test_no_note_on_a_chats_first_question(db):
    assert nodes.conditions_changed(db, None, TINEA_OUT) == ""


def test_no_note_when_nothing_changed(db):
    assert nodes.conditions_changed(db, ["skin_fungal"], TINEA_OUT) == ""
    assert nodes.conditions_changed(db, [], {}) == ""


def test_a_cross_out_since_the_last_answer_is_told(db):
    note = nodes.conditions_changed(db, [], TINEA_OUT)
    assert "Fungal skin infection (tinea) crossed out" in note and "out of date" in note


def test_a_condition_back_in_is_told(db):
    note = nodes.conditions_changed(db, ["skin_fungal"], {})
    assert "Fungal skin infection (tinea) back in" in note


def test_the_note_goes_into_the_system_prompt():
    state = {"context": {"chat_conditions": "Asthma", "conditions_changed": "Since your last answer: X."},
             "conditions": []}
    assert "CHANGED\nSince your last answer: X." in nodes._system(state)
    state["context"]["conditions_changed"] = ""
    assert "CHANGED" not in nodes._system(state)


def test_the_prompt_says_to_check_again_every_time():
    assert "every time, even for an exercise you checked earlier in this chat" in DOCTOR_CHAT


# ── 2026-12-08: after a change, the first step must look something up ───────

def _agent_state(changed="", used=0):
    return {"context": {"chat_conditions": "Asthma", "conditions_changed": changed}, "conditions": [],
            "messages": [HumanMessage(content="Can he do Glute Bridge?")], "tool_calls": used}


def _fake(monkeypatch, fail_forced=False):
    calls = []

    def ask(system, messages, tools, answer_now=False, must_use_tool=False):
        calls.append(must_use_tool)
        if must_use_tool and fail_forced:
            raise RuntimeError("tool_choice not supported")
        return AIMessage(content="An answer.")
    monkeypatch.setattr(nodes, "ask_with_tools", ask)
    return calls


def test_a_change_requires_a_tool_call_first(monkeypatch):
    calls = _fake(monkeypatch)
    nodes.agent(_agent_state(changed="Since your last answer: tinea back in."))
    assert calls == [True]


def test_no_change_no_required_tool_call(monkeypatch):
    calls = _fake(monkeypatch)
    nodes.agent(_agent_state())
    assert calls == [False]


def test_only_the_first_step_is_forced(monkeypatch):
    calls = _fake(monkeypatch)
    nodes.agent(_agent_state(changed="Since your last answer: tinea back in.", used=1))
    assert calls == [False]


def test_a_refused_forced_call_is_asked_again_without_it(monkeypatch):
    calls = _fake(monkeypatch, fail_forced=True)
    out = nodes.agent(_agent_state(changed="Since your last answer: tinea back in."))
    assert calls == [True, False] and out["messages"][0].content == "An answer."


def test_the_exercise_tools_say_a_doctor_removed_it(db):
    """Fix 24: the rules may allow it, but the chat must know a doctor took it out."""
    removed = [{"activity_type": "walk", "name": "Walking", "reason": "knee pain", "on": "2026-12-28"}]
    out = tools.check_exercise(db, p2(removed=removed), "Walking")
    assert out["allowed"] and out["removed_by_doctor"]["reason"] == "knee pain"
    assert tools.list_programme(db, p2(removed=removed))["removed_by_doctor"] == removed
    assert "removed_by_doctor" not in tools.check_exercise(db, p2(), "Walking")


# ── Fix 25: progress and reported problems ──────────────────────────────────

def progress_context(**more):
    return {"plan_given_on": "2026-12-01", "today": "2026-12-09", "weeks": [], "active_days": 3,
            "last_tick": "2026-12-08", "last_edit": None, **more}


def problem(**more):
    return {"id": "i1", "plan_id": "plan-1", "activity_type": "walk", "exercise": "Walking", "day": "2026-12-08",
            "note": "knee pain", "resolved_on": None, "warning": [], "suggestion": None, **more}


def test_progress_without_a_plan_or_without_ticks():
    assert tools.get_progress({})["progress"] is None
    assert tools.get_progress({"progress": progress_context(active_days=0)})["note"] == tools.NO_TICKS


def test_progress_says_when_the_plan_was_edited():
    out = tools.get_progress({"progress": progress_context(last_edit={"on": "2026-12-05", "by": None})})
    assert "edited on 2026-12-05" in out["note"] and "last_edit" not in out["progress"]


def test_problems_show_state_signs_and_suggestion():
    ctx = {"doctor_plan": {"id": "plan-1"}, "problems": [
        problem(warning=["Chest pain"], suggestion={"action": "pause", "reason": "Be seen first."}),
        problem(plan_id="old", resolved_on="2026-12-07")]}
    first, second = tools.get_problems(ctx)["problems"]
    assert first["state"] == "open" and first["warning_signs"] == ["Chest pain"]
    assert first["suggested_change"]["action"] == "pause" and first["from_current_plan"]
    assert second["state"] == "marked resolved by the doctor on 2026-12-07" and not second["from_current_plan"]
    assert tools.get_problems({})["problems"] == []


def test_status_names_open_problems():
    text = status_block({"problems": [problem(warning=["Chest pain"]), problem(resolved_on="2026-12-07")]})
    assert "Open problems the patient reported: 1 (1 with a warning sign): get_problems." in text
