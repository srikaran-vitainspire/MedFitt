import { useEffect, useState } from "react";
import { api } from "./api.js";
import WeekTable, { daysText } from "./WeekTable.jsx";

// Patient tab: the plan a doctor approved, and the patient's progress on it.
// Patients don't chat with the agent and never see drafts. Large text, one
// column: many patients read it on a small, low-end phone.
//
// Progress (2026-12-09): a big "Done" button per exercise for the chosen day
// (today unless they pick another of the last 7 days).
//
// Weekly timetable (2026-12-10): the plan's week starts on the day the doctor
// approved it (Day 1), so each exercise has its own weekdays ("Wed · Fri ·
// Sun"). The strip shows this plan-week, Day 1 to Day 7; the chosen day lists
// its exercises first and the others under "Not planned for this day" (they
// can still be done: an extra day counts). Per exercise "This week: 2 of 3
// days". A missed day is missed; the last 7 days can still be marked.
//
// Missed yesterday (2026-12-10, P4): a card lists yesterday's planned
// exercises not marked done, each with "I did it, mark it now" (saved for yesterday).
//
// Problems (2026-12-09): under each exercise a small "How are you feeling?" link;
// the note goes to the doctor (Doctor tab) with the date and the exercise.

// The phone's own date as YYYY-MM-DD (not UTC: patients are in India).
const localDay = (d = new Date()) => d.toLocaleDateString("en-CA");
const WEEKDAY = (iso) => new Date(`${iso}T12:00:00`).toLocaleDateString(undefined, { weekday: "short" });
const DAY_NUM = (iso) => Number(iso.slice(8, 10));
const SHORT_DATE = (iso) => new Date(`${iso}T12:00:00`).toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short" });
const LONG_DAY = (iso) =>
  new Date(`${iso}T12:00:00`).toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long" });

export default function PatientPlan({ patientId }) {
  const [plan, setPlan] = useState(undefined);
  const [progress, setProgress] = useState(null);
  const [day, setDay] = useState(localDay());
  const [saving, setSaving] = useState("");
  const [error, setError] = useState("");
  // Problems reported with an exercise: the list, the exercise whose form is open, and its text.
  const [issues, setIssues] = useState([]);
  const [reportFor, setReportFor] = useState("");
  const [issueText, setIssueText] = useState("");
  const [sending, setSending] = useState(false);

  useEffect(() => {
    const today = localDay();
    api("GET", `/patients/${patientId}/plan`)
      .then((out) => {
        setPlan(out.plan);
        if (!out.plan) return;
        api("GET", `/patients/${patientId}/issues`).then((i) => setIssues(i.issues)).catch(() => {});
        return api("GET", `/patients/${patientId}/progress?today=${today}`).then((p) => setProgress(p.progress));
      })
      .catch((e) => setError(e.message));
  }, [patientId]);

  if (error && plan === undefined) return <p className="error pad">{error}</p>;
  if (plan === undefined) return <p className="patient-plan muted">Loading your plan…</p>;
  if (!plan) return <p className="patient-plan empty">Your doctor hasn't shared a plan yet.</p>;

  const today = progress?.today || localDay();
  const allDays = progress ? [...progress.earlier, ...progress.days] : [];
  const selected = allDays.some((d) => d.date === day) ? day : today;
  const dayRow = allDays.find((d) => d.date === selected);
  const doneToday = dayRow?.done || [];
  // 2026-12-10 (P1): a coming day of this plan-week can be opened to look, not to mark.
  const isFuture = !!dayRow?.future;
  // Without progress (it failed to load) every exercise is shown as planned.
  const planned = dayRow ? dayRow.scheduled : plan.exercises.map((e) => e.activity_type);
  const total = planned.length;
  const doneCount = planned.filter((k) => doneToday.includes(k)).length;
  const weekOf = (kind) => progress?.week.find((w) => w.activity_type === kind);
  // 2026-12-10 (P4): yesterday's planned exercises not marked done. Only
  // yesterday, only planned ones, never before the plan (no row then).
  const yesterday = localDay(new Date(new Date(`${today}T12:00:00`).getTime() - 864e5));
  const yRow = allDays.find((d) => d.date === yesterday && d.can_mark);
  const missed = yRow ? yRow.scheduled.filter((k) => !yRow.done.includes(k)) : [];
  const nameOf = (kind) => plan.exercises.find((e) => e.activity_type === kind)?.name || kind;
  const dayState = (d) => {
    if (d.future) return "future";
    const n = d.scheduled.filter((k) => d.done.includes(k)).length;
    if (!d.scheduled.length) return d.done.length ? "all" : "rest";
    return n === d.scheduled.length ? "all" : n > 0 || d.done.length ? "some" : "none";
  };
  const dayButton = (d) => {
    const state = dayState(d);
    const n = d.scheduled.filter((k) => d.done.includes(k)).length;
    return (
      <button key={d.date} type="button" disabled={!d.can_mark && !d.future}
              className={`week-day ${state} ${d.date === selected ? "on" : ""}`}
              onClick={() => setDay(d.date)}
              aria-label={`${LONG_DAY(d.date)}: ${n} of ${d.scheduled.length} done`}>
        <span className="wd">{d.date === today ? "Today" : WEEKDAY(d.date)}</span>
        <span className="dot">{state === "all" ? "✓" : DAY_NUM(d.date)}</span>
      </button>
    );
  };

  async function toggle(kind) {
    setSaving(kind);
    setError("");
    try {
      const out = await api("POST", `/patients/${patientId}/progress`, {
        plan_id: plan.id, activity_type: kind, day: selected, done: !doneToday.includes(kind), today: localDay(),
      });
      setProgress(out.progress);
    } catch (e) {
      setError(e.message);
    } finally {
      setSaving("");
    }
  }

  // P4: "I did it, mark it now" saves the tick for yesterday, not today.
  async function markYesterday(kind) {
    setSaving(`y:${kind}`);
    setError("");
    try {
      const out = await api("POST", `/patients/${patientId}/progress`, {
        plan_id: plan.id, activity_type: kind, day: yesterday, done: true, today: localDay(),
      });
      setProgress(out.progress);
    } catch (e) {
      setError(e.message);
    } finally {
      setSaving("");
    }
  }

  function openReport(kind) {
    setReportFor(kind);
    setIssueText("");
    setError("");
  }

  async function sendIssue(kind) {
    setSending(true);
    setError("");
    try {
      const out = await api("POST", `/patients/${patientId}/issues`, {
        plan_id: plan.id, activity_type: kind, note: issueText, today: localDay(),
      });
      setIssues(out.issues);
      setReportFor("");
      setIssueText("");
    } catch (e) {
      setError(e.message);
    } finally {
      setSending(false);
    }
  }

  function card(e, i, isPlanned) {
    const done = doneToday.includes(e.activity_type);
    const week = weekOf(e.activity_type);
    const reported = issues.filter((x) => x.plan_id === plan.id && x.activity_type === e.activity_type);
    const yourDays = daysText(e.plan_days, progress?.started_on || plan.given_on);
    return (
      <section key={e.activity_type} className={`ex-card ${done ? "done" : ""} ${isPlanned ? "" : "not-today"}`}>
        <div className="ex-head">
          <span className="ex-num" aria-hidden="true">{done ? "✓" : i + 1}</span>
          <h2>{e.name}</h2>
        </div>
        <p className="dose">
          <span className="dose-pill">{e.dose}</span>
          {e.how_often && <span className="how-often">{e.how_often}</span>}
        </p>
        {yourDays && <p className="your-days">Your days: {yourDays}</p>}
        {e.effort && <p className="rest">How hard: {e.effort}</p>}
        {e.rest_seconds && <p className="rest">Rest {e.rest_seconds} seconds between sets</p>}
        {e.notes && <p className="doc-note">Doctor's note: {e.notes}</p>}
        {e.steps.length > 0 && (
          <ol className="steps">
            {e.steps.map((s, j) => (
              <li key={j}>{s}</li>
            ))}
          </ol>
        )}
        {progress && !isFuture && (
          <div className="ex-progress">
            <button type="button" className={`done-btn ${done ? "on" : ""}`} disabled={saving === e.activity_type}
                    onClick={() => toggle(e.activity_type)}>
              <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6"
                   strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M20 6 9 17l-5-5" />
              </svg>
              {done ? "Done" : !isPlanned ? "Mark as done (extra)" : selected === today ? "Mark as done today" : "Mark as done"}
            </button>
            {week && week.target_days > 0 && (
              <span className="muted">
                This week: {week.counted} of {week.target_days} days
                {week.extra_days > 0 && ` (${week.extra_days} on another day)`}
              </span>
            )}
          </div>
        )}
        {reported.map((x) => (
          <div key={x.id}>
            <p className={`issue-sent ${x.resolved_on ? "resolved" : ""}`}>
              Sent to your doctor on {x.day}: {x.note}
              {x.resolved_on && <strong> · ✓ Your doctor marked this resolved</strong>}
            </p>
            {/* 2026-12-10: a warning sign in the note (rules, not the AI): a fixed message. */}
            {!x.resolved_on && x.warning?.length > 0 && (
              <p className="issue-warning-patient" role="alert">
                You wrote about {x.warning.join(", ").toLowerCase()}. Stop exercising now and contact your
                doctor. If it is severe or doesn't get better with rest, go to the nearest hospital.
              </p>
            )}
          </div>
        ))}
        {isFuture ? null : reportFor === e.activity_type ? (
          <div className="issue-form">
            <textarea rows={3} maxLength={500} value={issueText} autoFocus
                      onChange={(ev) => setIssueText(ev.target.value)}
                      placeholder="What is the problem? e.g. pain in the knee, too hard, dizzy" />
            <div className="issue-actions">
              <button type="button" className="issue-send" disabled={sending || !issueText.trim()}
                      onClick={() => sendIssue(e.activity_type)}>
                {sending ? "Sending…" : "Send to my doctor"}
              </button>
              <button type="button" className="link" onClick={() => setReportFor("")} disabled={sending}>
                Cancel
              </button>
            </div>
          </div>
        ) : (
          <button type="button" className="link issue-link" onClick={() => openReport(e.activity_type)}>
            How are you feeling?
          </button>
        )}
      </section>
    );
  }

  return (
    <main className="patient-plan">
      <header className="plan-hero">
        <h1>Your exercise plan</h1>
        <p className="from">
          From {plan.doctor_name ? `Dr. ${plan.doctor_name}` : "your doctor"} · {plan.given_on}
        </p>
      </header>

      {missed.length > 0 && (
        <section className="missed-card">
          <h2>Yesterday ({SHORT_DATE(yesterday)}) you missed:</h2>
          <ul>
            {missed.map((k) => (
              <li key={k}>
                <span>{nameOf(k)}</span>
                <button type="button" className="missed-btn" disabled={saving === `y:${k}`}
                        onClick={() => markYesterday(k)}>
                  {saving === `y:${k}` ? "Saving…" : "I did it, mark it now"}
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}

      {progress && (
        <section className="progress-card">
          {/* UI redesign (step 8): a ring for the chosen day's progress (was a bar). */}
          <div className="progress-head">
            {!isFuture && total > 0 && (
              <div className="ring" aria-hidden="true">
                <svg width="96" height="96" viewBox="0 0 96 96">
                  <circle cx="48" cy="48" r="40" className="ring-track" />
                  <circle cx="48" cy="48" r="40" className="ring-fill" transform="rotate(-90 48 48)"
                          style={{ opacity: doneCount ? 1 : 0 }}
                          strokeDasharray={`${(2 * Math.PI * 40 * doneCount) / total} ${2 * Math.PI * 40}`} />
                </svg>
                <span className="ring-text">{doneCount}/{total}</span>
              </div>
            )}
            <div className="progress-words">
              <strong>{selected === today ? "Today" : isFuture ? `Coming up: ${LONG_DAY(selected)}` : LONG_DAY(selected)}</strong>
              <span className={!isFuture && total && doneCount === total ? "good" : "muted"}>
                {!total ? "Rest day" : isFuture ? `${total} planned`
                  : `${doneCount} of ${total} done${doneCount === total ? " ✓" : ""}`}
              </span>
            </div>
          </div>
          <p className="small muted week-title">
            Week {progress.week_number} of your plan · {SHORT_DATE(progress.days[0].date)} – {SHORT_DATE(progress.days[6].date)}
          </p>
          {/* This plan-week, Day 1 to Day 7: tap a past day to mark it (patients forget a day). */}
          <div className="week-strip">{progress.days.map(dayButton)}</div>
          {progress.earlier.length > 0 && (
            <div className="earlier">
              <span className="small muted">Last week, you can still mark:</span>
              <div className="week-strip short">{progress.earlier.map(dayButton)}</div>
            </div>
          )}
          <p className="small muted">
            Days you exercised since your plan started: {progress.active_days}
          </p>
          <details className="whole-week">
            <summary>See your whole week</summary>
            <WeekTable rows={plan.exercises.map((e) => ({ name: e.name, days: e.plan_days }))}
                       startIso={progress.started_on}
                       todayNo={progress.days.find((d) => d.date === today)?.day_no} />
          </details>
        </section>
      )}
      {error && <p className="error">{error}</p>}

      {/* P2 (2026-12-10): one bullet per sentence, coloured by kind (warning red,
          caution orange, effort blue, plain). Older backend: the paragraph. */}
      {plan.instruction_lines?.length > 0 ? (
        <section className="tips-card">
          <h2>Things to remember</h2>
          <ul className="plan-bullets">
            {plan.instruction_lines.map((b, i) => (
              <li key={i} className={`pb-${b.kind}`}>{b.text}</li>
            ))}
          </ul>
        </section>
      ) : (
        plan.instructions && <p className="plan-note pre">{plan.instructions}</p>
      )}
      {plan.review_on && (
        <p className="from">Your doctor will review this plan on {plan.review_on}.</p>
      )}
      <h2 className="list-title">
        {selected === today ? "Today's exercises" : isFuture ? `Coming up on ${LONG_DAY(selected)}` : `Exercises for ${LONG_DAY(selected)}`}
      </h2>
      {isFuture && <p className="future-note">You can mark these on the day.</p>}
      {total === 0 && (
        <p className="muted">{isFuture ? "Nothing is planned for this day: a rest day." : "Nothing is planned for this day: rest, or do any exercise below."}</p>
      )}
      <div className="ex-grid">
        {plan.exercises.map((e, i) => (planned.includes(e.activity_type) ? card(e, i, true) : null))}
      </div>
      {plan.exercises.some((e) => !planned.includes(e.activity_type)) && (
        <>
          <h2 className="list-title other">Not planned for this day</h2>
          {!isFuture && <p className="muted small">You can still do them if you want: it counts as an extra day.</p>}
          <div className="ex-grid">
            {plan.exercises.map((e, i) => (planned.includes(e.activity_type) ? null : card(e, i, false)))}
          </div>
        </>
      )}
    </main>
  );
}
