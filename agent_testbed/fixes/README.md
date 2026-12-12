# Fixes from the manager's review of 5 drafts (20 Nov 2026)

The manager reviewed the drafts of 5 patients (P1–P5) in
"Exercise plan pipeline fixes from five patient reviews". We checked every
point against the real records and the drafts (generated 19–20 Nov, AI
drafts, Claude Haiku). Each fix we accept has its own file. We review
them one by one; nothing is built until agreed.

| Patient | ID | |
|---|---|---|
| P1 | 6959e408 | 57 M, BP, BMI 31.2, tinea |
| P2 | 069d26fe | 57 M, asthma, tinea on feet and buttocks |
| P3 | 30ca6dbf | 66 M, asthma, one visit (cold, cough) |
| P4 | 03cf014c | 33 F, diabetes, BMI 31.2, melasma |
| P5 | 1123000d | 48 F, diabetes, allergic contact dermatitis |

## Fix files (suggested order: small and clear first)

| # | File | Manager's IDs | Size |
|---|---|---|---|
| 01 | [01_skin_split.md](01_skin_split.md) | B4, I4 | Small · **built** |
| 02 | [02_condition_advice.md](02_condition_advice.md) | B5, I1, I2, I4 | Medium · **built** |
| 03 | [03_control_not_known.md](03_control_not_known.md) | B2 | Small · **built** |
| 04 | [04_medicine_course_end.md](04_medicine_course_end.md) | B7 (our part) | Small · **built** |
| 05 | [05_spo2_window.md](05_spo2_window.md) | A8 | Small (bug) · **built** |
| 06 | [06_obesity_label.md](06_obesity_label.md) | A1 | Tiny · **built** |
| 07 | [07_provisional_diagnosis.md](07_provisional_diagnosis.md) | A2 | Tiny · **built** |
| 08 | [08_height_check.md](08_height_check.md) | R6 | Small · **built** |
| 09 | [09_evidence_lines.md](09_evidence_lines.md) | E2, E3, E4 | Small · **built** |
| 10 | [10_visit_limit.md](10_visit_limit.md) | B6 (missed complaint) | Medium · **built** |
| 11 | [11_ask_before_approving.md](11_ask_before_approving.md) | B6, A9 | Medium · **built** |
| 12 | [12_thin_record.md](12_thin_record.md) | B8 | Small · **built** |
| 13 | [13_skin_and_floor.md](13_skin_and_floor.md) | R4 | Small · **built** |
| 14 | [14_weekly_plan.md](14_weekly_plan.md) | B1, E1 | Large · **built** |
| 15 | [15_decisions.md](15_decisions.md) | R1, R2, R3, R5, I3, B3, I5 | Decisions · **decided and built 2026-11-21** |
| 16a | [16a_patient_profile.md](16a_patient_profile.md) | Step 0 of 16: one clean profile, a status per field | **built 2026-11-21** |
| 16 status | [16_CARDS_STATUS.md](16_CARDS_STATUS.md) | **Start here:** all cards, done and to do, the build process, test IDs | Last updated 2026-11-30 |
| 16 | [16_condition_cards.md](16_condition_cards.md) | Manager's vitals feedback (20 Nov) | **Diabetes card built (POC) 2026-11-21**; other cards to do |
| 17 | [17_readable_draft.md](17_readable_draft.md) | Our review of P1 (30 Nov): ask list (A), "Why this draft" (B), exercise why (C), dose line (D), effort colour (E), condition buttons (F) | **A–F built 2026-12-01** (E in part). F checked on screen 2 Dec (P1, P2: passed); full P1–P5 retest still to do |
| 18 | [18_agentic_chat.md](18_agentic_chat.md) | Ours (2 Dec): the doctor chat as an agent with read-only tools; where MCP fits | **Phase 1 built 2026-12-02; step 8 (clean-up, docs) done 2026-12-08.** Still to do: the P1–P5 question set, with the retest |
| 19 | [19_main_condition.md](19_main_condition.md) | Ours (3 Dec, P1): the main condition (from the record: doctor recorded, else health history, else the doctor chooses; the doctor can change it); every exercise's why starts with it | **Built 2026-12-03** (741 tests); on screen 3 Dec: P1, P2, P3 passed |
| 20 | [20_balance_slot.md](20_balance_slot.md) | Ours (3 Dec, P1): balance only at 60+, BMI < 18.5 or no main condition; otherwise that place goes to an exercise our research links to the main condition | **Built 2026-12-03** (753 tests); on screen 3 Dec: P1 (Side Leg Raise), P2, P3 (balance kept) passed |
| 21 | [21_research_only_whys.md](21_research_only_whys.md) | Ours (3 Dec, 882c28d0, P1): an AI "why" part only where our research has a line for that condition and exercise, else the slot's plain line; obesity research lines added | **Built 2026-12-03** (744 tests); on screen 3 Dec: P1, P2, P3 passed; 882c28d0 to check |
| 22 | [22_condition_research_gaps.md](22_condition_research_gaps.md) | Ours (3 Dec, P2 069d26fe): an asthma patient under 60 got balance and "not aimed at asthma" strength; every condition checked for missing research lines | **A (42 research lines), B (asthma: Pursed-lip Breathing in the balance place), C (age reason for balance) built 2026-12-03** (757 tests); on-screen check to do; D later |
| 18a | [18a_new_conversation.md](18a_new_conversation.md) | Ours (2 Dec): a "New conversation" button; old chats kept | **Built 2026-12-07; checked on screen 2026-12-08** |

## Testing

- [TEST_RUN_2026-11-20.md](TEST_RUN_2026-11-20.md): fixes 01–11, in memory.
- [TEST_RUN_2026-11-21.md](TEST_RUN_2026-11-21.md): fixes 01–14 on screen,
  all 5 patients: **all passed**. 8 open items found (sugar, repeat BP,
  pulse trend, hands before Wall Push-up, BP evidence in why lines,
  repeated lines, BMI cut-off, fix 15 decisions).
- [TEST_RUN_2026-11-30.md](TEST_RUN_2026-11-30.md): full retest of P1–P5
  with fixes 15, 16 and diabetes follow-ups 8–10: **all passed, no
  regressions**. P4's record changed (new vertigo visit: now severe).
  9 open items found ("reviewed" doses wording, provisional wording,
  vague severe reason, vertigo rule, BMI and feet questions, …).

## Points we don't take

| ID | Why |
|---|---|
| B3 | The exercise screening is the colleague's (her API). We only show her note. See 15 for how we show it. |
| B7 (brand names, weekly doses, "itranus") | Medicine rules: we decided not to build any. The "itranus" flag comes from the colleague's API. |
| B5 (eye note only in P5) | Not a defect: it is Glute Bridge's caution, and only P5 got Glute Bridge. |
| A3, A5, A6, A7 | The colleague's flags (her API): "recurring" from one visit, "72 → 72 kg", the weakness visit, "Type 2", the low temperature. A5 and A6 are medicine flags we already hide. |
| A4 | Wrong: the concern quotes the original word ("stikness"), it isn't hidden. |
| I5 (balance) | Wrong: Standing on One Leg's steps say "hold a wall or chair; don't let go". The armrest cue is in 15. |
| Per-patient medical questions (itraconazole liver tests, restarting BP medicine) | The doctor's call; the colleague's flags already show them. |
