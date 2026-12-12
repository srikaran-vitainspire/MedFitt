# Phone view: what works and what to fix, 11 December 2026

Making the testbed UI work on a phone. Nothing is changed yet: this file
records the review of `frontend/src/styles.css` and the components that use it.
Target: a typical low-end Android phone, **about 360px wide**.

## Already in place

- **Viewport tag** is set in `frontend/index.html`, so phones don't show a
  zoomed-out desktop page.
- **Patient page** (`PatientPlan.jsx`): large text (19–26px), big buttons
  ("Mark as done", "Report a problem"), a week strip of 7 dots that fits
  360px, and exercise cards that shrink to 85% of the screen below 420px.
- **Doctor page:** the two-column workspace becomes one column below 900px;
  the chat window goes full screen below 600px.

## What breaks at about 360px

| Where | Problem | Fix |
|---|---|---|
| Top bar and patient picker (`.topbar`, `.pickers`) | The picker needs at least 320px and each control 220px, so the Patient/Doctor toggle and dropdowns get cramped or overflow. Same as `KNOWN_ISSUES.md` #11 | Stack them full width below about 600px |
| Weekly timetable (`WeekTable.jsx`) | Exercise name plus 7 day columns in one table is too wide: text squashes or the table scrolls sideways | On phones, show it as a list by day ("Mon: Walking, Calf Raise…"), or use short day letters |
| Patient exercise cards (`.ex-grid`) | Cards scroll **sideways** (swipe). Older patients often don't see there is more to the right | On phones, stack the cards **vertically** |
| Doctor plan editor (`.doctor-page .exercises`, `.add-exercise`) | Exercise boxes need at least 320px; dose boxes and the "add exercise" list (240px) are tight | Lower those minimums on small screens |
| Doctor tables (progress, details) | Wide tables | Already scroll sideways inside their box; fine for doctors |

## Plan

1. **Patient page first.** Patients use phones; doctors mostly use a laptop
   or tablet. The patient page has to be really good on a phone.
2. **CSS only**, with a couple of media queries in `styles.css`. The one
   exception: the timetable as a day list needs a small change in
   `WeekTable.jsx`.
3. **Doctor side:** "works on a tablet or laptop", plus the top bar fix.
4. **Test at 360px** in the browser's phone view, and once on a real
   low-end Android phone if possible.

Rough size: half a day.

## Decisions (11 Dec)

- **Exercise cards on phones: keep the swipe** (no change to `.ex-grid`).
- **Timetable on phones: keep the table, with short day letters** (W T F S S
  M T instead of Wed Thu…). Today the header comes from `weekdayShort()` in
  `WeekTable.jsx`, so this needs a small change there: render the full
  and the one-letter label, and show the letter only below about 600px
  (CSS). Drafts ("Day 1"…"Day 7") would show "1"…"7".

So the work is: the top bar and picker stacking, the timetable letters, and
the doctor editor's minimum widths.
