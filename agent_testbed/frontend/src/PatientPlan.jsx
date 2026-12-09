import { useEffect, useState } from "react";
import { api } from "./api.js";

// Patient tab: the plan a doctor approved, and the patient's progress on it.
// Patients don't chat with the agent and never see drafts. Large text, one
// column: many patients read it on a small, low-end phone.
//
// Progress (2026-12-09): a big "Done" button per exercise for the chosen day
// (today unless they pick another of the last 7 days), a 7-day strip, and per
// exercise "this week: 3 of 5 days".
//
// Problems (2026-12-09): under each exercise a small "Report a problem" link;
// the note goes to the doctor (Doctor tab) with the date and the exercise.

// The phone's own date as YYYY-MM-DD (not UTC: patients are in India).
const localDay = (d = new Date()) => d.toLocaleDateString("en-CA");
const WEEKDAY = (iso) => new Date(`${iso}T12:00:00`).toLocaleDateString(undefined, { weekday: "short" });
const DAY_NUM = (iso) => Number(iso.slice(8, 10));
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
  const doneOn = (iso) => progress?.days.find((d) => d.date === iso)?.done || [];
  const doneToday = doneOn(day);
  const total = plan.exercises.length;
  const weekOf = (kind) => progress?.week.find((w) => w.activity_type === kind);

  async function toggle(kind) {
    setSaving(kind);
    setError("");
    try {
      const out = await api("POST", `/patients/${patientId}/progress`, {
        plan_id: plan.id, activity_type: kind, day, done: !doneToday.includes(kind), today: localDay(),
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

  return (
    <main className="patient-plan">
      <h1>Your exercise plan</h1>
      <p className="from">
        From {plan.doctor_name ? `Dr. ${plan.doctor_name}` : "your doctor"} · {plan.given_on}
      </p>

      {progress && (
        <section className="progress-card">
          <div className="progress-head">
            <strong>{day === today ? "Today" : LONG_DAY(day)}</strong>
            <span className={doneToday.length === total ? "good" : "muted"}>
              {doneToday.length} of {total} done{doneToday.length === total ? " ✓" : ""}
            </span>
          </div>
          <div className="progress-bar">
            <span style={{ width: `${(100 * doneToday.length) / total}%` }} />
          </div>
          {/* The last 7 days: tap one to mark it (patients forget a day). */}
          <div className="week-strip">
            {progress.days.map((d) => {
              const n = d.done.length;
              const state = !d.in_plan ? "before" : n === total ? "all" : n > 0 ? "some" : "none";
              return (
                <button key={d.date} type="button" disabled={!d.in_plan}
                        className={`week-day ${state} ${d.date === day ? "on" : ""}`}
                        onClick={() => setDay(d.date)}
                        aria-label={`${LONG_DAY(d.date)}: ${n} of ${total} done`}>
                  <span className="wd">{d.date === today ? "Today" : WEEKDAY(d.date)}</span>
                  <span className="dot">{state === "all" ? "✓" : DAY_NUM(d.date)}</span>
                </button>
              );
            })}
          </div>
          <p className="small muted">
            Days you exercised since your plan started: {progress.active_days}
          </p>
        </section>
      )}
      {error && <p className="error">{error}</p>}

      {plan.instructions && <p className="plan-note pre">{plan.instructions}</p>}
      {plan.review_on && (
        <p className="from">Your doctor will review this plan on {plan.review_on}.</p>
      )}
      <div className="ex-grid">
      {plan.exercises.map((e, i) => {
        const done = doneToday.includes(e.activity_type);
        const week = weekOf(e.activity_type);
        const reported = issues.filter((x) => x.plan_id === plan.id && x.activity_type === e.activity_type);
        return (
          <section key={i} className={`ex-card ${done ? "done" : ""}`}>
            <h2>
              {i + 1}. {e.name}
            </h2>
            <p className="dose">
              {e.dose}
              {e.how_often && ` · ${e.how_often}`}
            </p>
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
            {progress && (
              <div className="ex-progress">
                <button type="button" className={`done-btn ${done ? "on" : ""}`} disabled={saving === e.activity_type}
                        onClick={() => toggle(e.activity_type)}>
                  {done ? "✓ Done" : day === today ? "Mark as done today" : "Mark as done"}
                </button>
                {week && (
                  <span className="muted">
                    Last 7 days: {week.done_days} of {Math.min(week.target_days, 7)} days
                  </span>
                )}
              </div>
            )}
            {reported.map((x) => (
              <p key={x.id} className={`issue-sent ${x.resolved_on ? "resolved" : ""}`}>
                Sent to your doctor on {x.day}: {x.note}
                {x.resolved_on && <strong> · ✓ Your doctor marked this resolved</strong>}
              </p>
            ))}
            {reportFor === e.activity_type ? (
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
                Report a problem
              </button>
            )}
          </section>
        );
      })}
      </div>
    </main>
  );
}
