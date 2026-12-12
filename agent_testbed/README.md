# Agent testbed

A place to build and try the agent on real clinic data, without touching the
live website. No login: toggle **Patient** or **Doctor** and pick from the
dropdowns. The plan for what we are building is in `BUILD_PLAN.md`, open bugs and decisions in `KNOWN_ISSUES.md`, patients to test by hand in `MANUAL_TESTING.md`, the next phase (the right exercises per patient) in `EXERCISE_FIT_PLAN.md`, and the clinic data we read in `CLINIC_DATA_WE_USE.md`; where every
piece of data comes from (clinic DB, reference DB, CSVs, aliases, what the AI
sees) is in `DATA_FLOW.md`.

- **Patient tab:** pick a patient and see the exercise plan their doctor
  approved: each exercise's sets and repetitions (or hold time), rest and
  steps, in large text for small phones. Patients don't chat with the agent.
  Since 2026-12-10 the plan has a **weekly timetable**: the plan's week starts
  on the day it was approved, each exercise has its own days ("Your days: Wed ·
  Fri · Sun"), and the page lists today's exercises first. The patient ticks
  what they did ("This week: 2 of 3 days") and can **How are you feeling?** with
  an exercise; a warning sign in the note (chest pain, dizziness…) shows a
  fixed "stop and contact your doctor" message.
- **Doctor tab (the portal, 2026-12-09):** no doctor is chosen. Paste the
  patient ID (or pick a patient); every doctor gets the same screen. Ask the
  agent about that patient, click **Generate plan**, then edit and approve or
  reject the draft (the doctor may type their name, optional). Every patient's
  drafts waiting for review are listed at the top. The right-hand panel shows
  exactly what the agent knows about the patient (listed in `FEATURES.txt`).
  The current plan shows the patient's progress this plan-week and the
  problems they reported, each with a **suggested change** (2026-12-10: rules
  first, then one AI call; **Apply in plan editor**, Dismiss, Suggest again).

The doctor's questions are answered by the agent in `backend/agent/` (LangGraph):

```
load_context (clinic record, no AI) → agent ⇄ tools (looks things up, then answers)
```

| File | Job |
| --- | --- |
| `agent/state.py` | `AgentState` |
| `agent/main.py` | Builds the graph and its memory; `run_turn()` is what `POST /chat` calls; saves the turn (retried, bug #3) and keeps only the latest copy of the chat's memory (`prune_memory()`, bug #4) |
| `agent/nodes.py` | One function per node: `load_context`, `agent` (the AI: asks for tools or answers, at most 5 tool calls a question, sees the last 6 questions) |
| `agent/tools.py` | The chat's read-only tools (fix 18): `get_visits`, `get_readings`, `check_exercise`, `list_programme`, `get_draft`, `get_plan`, `get_research`. The patient always comes from the server, never from the AI |
| `agent/assess.py` | The assessment: rules + AI find the patient's conditions; `run_assessment()` |
| `agent/draft.py` | The plan draft: severe → a doctor writes it; otherwise a balanced plan (walking, leg and upper-body strength, balance, breathing), the AI picking one of each part's best options, and the rules check it; `generate_plan()` |
| `agent/routing.py` | Safety rules: merge the findings and decide whether a doctor must write the plan |
| `agent/conditions.py` | Matches the record against `data/condition_aliases.csv` and `data/warning_complaints.csv` (both need clinical review) |
| `agent/issue_advice.py` | The suggested change for a problem the patient reported (2026-12-10): warning signs and the note's body problem by rules, then the AI picks easier dose / replace / pause / keep from what the rules allow, and code checks it; `run()` |
| `agent/prompts.py`, `agent/llm.py` | The prompts; the model, built with LangChain's `init_chat_model` from `LLM_MODEL` in `backend/.env` as `provider:model` (e.g. `anthropic:claude-haiku-5-5`, `openai:gpt-4o-mini`): switching provider is a `.env` change. Traced in LangSmith. Anthropic-only options: `LLM_EFFORT`, `ANTHROPIC_WORKSPACE_ID` |

Conversations are saved in the temporary database, so they survive a backend
restart and show again after a page reload. **New chat** (fix 18a) starts an
empty chat; older chats stay listed and can be opened again. Nothing is deleted.
The chat's answers are plain text, with a "Looked up: …" line naming the tools it used.

## The agent's own data (temporary database)

Everything the agent owns is saved in a temporary database
(`TEMP_DATABASE_URL`), in its own schema `agent_tmp`, so nothing else there is
touched. Tables are created on start.

| Code | Job |
| --- | --- |
| `store/models.py` | Tables: reference data (conditions, exercises, safety rules) + `messages`, `chat_threads`, `cases`, `plan_proposals`, `plans`, `assessments`, `main_conditions`, `crossed_conditions`, `exercise_log`, `exercise_issues`, `plan_edits` |
| `store/seed.py` | Creates the schema and tables; rebuilds the reference data from `data/*.csv` merged with the reference DB |
| `store/reference.py` | Reads the reference DB (`REFERENCE_DATABASE_URL`, read-only) |
| `store/plans.py` | The plan safety rules: allowed exercises, the rule-only starter plan, `violations()`; approve / reject |
| `store/messages.py` | Saved chat turns (what the screen shows) |
| `store/chats.py` | The chats of a doctor and a patient (fix 18a): the current one, New chat, the list, whose chat it is |
| `store/cases.py` | Doctor cases: one open case per patient |
| `store/schedule.py` | The weekly timetable (2026-12-10): which exercise on which plan day (Day 1 = approval day); strength never two days in a row; the week as even as possible; worked out each time, not stored |
| `store/progress.py` | The patient's ticks, counted per plan-week against the timetable; reported problems; the doctor's resolve |

LangGraph's checkpointer keeps its own tables (`checkpoint*`) in the same schema:
the AI's memory of each chat. Only the latest copy of each chat is kept (bug #4,
after every question and on start).

Every plan is a draft until a doctor approves it. In the **Doctor** tab the side
panel shows the assessment and the draft. The doctor can change exercises and
doses freely: the safety grid only shows a small warning there (it blocks only
AI drafts). Approve / Reject (with a reason) / Close case.

## Data

Where patient records come from is set by `CLINIC_SOURCE` in `backend/.env`:
`db` reads the clinic database directly (production, `app/clinic.py`); `api`
reads the colleague's Patient Intelligence API (`app/clinic_api.py`, with
`PATIENT_API_URL` and `PATIENT_API_KEY`), while the database is suspended.
Both return the same record, so nothing else changes. `GET /health` says
which one is in use.

- **Clinic database** (the one `dataanalysis/` uses), **read-only**: every
  transaction is opened READ ONLY, so the database refuses any write. Only
  adults (18+) are listed; deleted, test and merged records are left out.
  Patient names, phones, addresses and IDs are never read.
- **Reference database** (a colleague's): **switched off since 2026-11-04**.
  Our `data/*.csv` hold everything it gave us (the 10 older exercises' steps
  and picture links were copied in). Setting `REFERENCE_DATABASE_URL` again
  would merge it back in at startup, read-only.

## Run

Backend (port 8001):

```powershell
cd agent_testbed\backend
python -m venv venv
venv\Scripts\pip install -r requirements.txt
copy .env.example .env      # then fill in the database URLs, LLM_MODEL and that provider's key
venv\Scripts\python -m uvicorn app.main:app --port 8001 --reload --reload-dir app --reload-dir agent --reload-dir store
```

Frontend (port 5175):

```powershell
cd agent_testbed\frontend
npm install
npm run dev
```

Open http://localhost:5175.

## Tests

```powershell
cd agent_testbed\backend
venv\Scripts\python -m pytest
```

The plan and severity rules, on an in-memory copy of `data/*.csv`: no database or AI is used.

Dry run on real patients (reads the clinic DB, writes only to the temp DB; about one AI call per patient):

```powershell
cd agent_testbed\backend
venv\Scripts\python -m scripts.dry_run --n 50 --out dry_run.json
```

## API

| Route | What it returns |
| --- | --- |
| `GET /doctors` | Doctors who have seen patients, busiest first |
| `GET /patients?doctor_id=&search=&limit=` | Adult patients, most recently seen first; with `doctor_id`, only that doctor's |
| `GET /patients/{id}/context` | Everything the agent knows about the patient |
| `POST /patients/{id}/assess` | `{reading_days?}` → "Generate plan": runs the assessment (conditions, severity, reasons) and drafts a plan for review → `{assessment, draft}` |
| `GET /patients/{id}/assessment` | The latest assessment |
| `GET /patients/{id}/plan` | The patient's latest approved plan (what the Patient tab shows): doctor's name, date, instructions (also as `instruction_lines`: one per sentence with a kind for its colour: warning, caution, effort, plain), and each exercise's dose in plain words, rest, steps and the doctor's note |
| `GET /patients/{id}/progress?today=` | This plan-week (Day 1 = the approval day, 2026-12-10): the timetable, each day's planned and ticked exercises, last week's days that can still be marked, and per exercise days done vs. planned (an extra day counts, up to the plan) |
| `POST /patients/{id}/progress` | `{plan_id, activity_type, day, done, today}` → tick or untick one exercise on one day (last 7 days only; a changed plan → 409) |
| `POST /patients/{id}/issues` | `{plan_id, activity_type, note, today}` → the patient reports a problem; warning signs found at once; the suggested change made in the background |
| `GET /patients/{id}/issues` | Every reported problem, newest first, with its warning signs and suggestion |
| `POST /patients/{id}/issues/{issue_id}/resolve` | `{resolved}` → the doctor marks it resolved, or open again |
| `POST /patients/{id}/issues/{issue_id}/suggest` | Make the suggested change again |
| `POST /patients/{id}/issues/{issue_id}/suggestion/dismiss` | The doctor dismisses the suggestion |
| `POST /plans/{plan_id}/edit` | `{reviewer_name?, instructions, exercises}` → the doctor edits the current plan in place (ticks carry on; every edit kept in `plan_edits`) |
| `GET /patients/{id}/agent` | Approved plan, pending draft with its assessment, open case (Doctor tab) |
| `GET /review-queue` | Every patient's drafts waiting for review, oldest first (the portal: no doctor is chosen) |
| `GET /review-summary?doctor_id=` | How doctors handled the drafts: approved as drafted, edited or rejected, and what they changed |
| `GET /exercises?conditions=` | All exercises (33) for the doctor's picker, with the grid's verdict for those conditions |
| `POST /plans/check` | `{conditions, exercises}` → small warnings per exercise (never blocks); crossed-out conditions don't count; and the weekly timetable of those exercises (2026-12-10) |
| `GET /patients/{id}/conditions?conditions=` | The condition buttons: per condition what the grid leaves out, whether it can be crossed out, its state; what the readings leave out (fix 17 F) |
| `POST /patients/{id}/crossed` | `{code, crossed}` → cross out (no longer active) or uncross a condition; saved in `crossed_conditions` |
| `POST /patients/{id}/main` | `{codes}` → the doctor chooses the main condition(s), first in every exercise's why from the next draft; `[]` goes back to the record's (doctor recorded, else health history); saved in `main_conditions` (fix 19) |
| `POST /chat` | `{patient_id, message, thread_id?}` → `{reply, thread_id, saved, conditions, looked_up}`; no `thread_id` = the chat used last; `saved: false` = the answer couldn't be saved (bug #3) |
| `GET /chat/history?patient_id=&thread_id=` | A chat's messages, oldest first (no `thread_id` = the chat used last) |
| `GET /chats?patient_id=` | The patient's chats (shared by every doctor), the one used last first: title, questions, started and last used (fix 18a) |
| `POST /chats` | `{patient_id}` → "New chat": a new empty chat, now the current one (fix 18a) |
| `POST /proposals/{id}/approve` / `reject` | `{reviewer_name?, instructions?, exercises?, note?}`; `exercises` is the doctor's edit (reject needs a note) |
| `POST /cases/{id}/close` | `{note?}` |
