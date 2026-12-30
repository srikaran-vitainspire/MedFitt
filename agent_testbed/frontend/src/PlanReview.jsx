import { useEffect, useState } from "react";
import { api } from "./api.js";
import Proposal, { proposalText } from "./Proposal.jsx";

// Fix 25, step 3: "Review progress" on the current plan. The AI looks at the ticks, the reported
// problems and new visits, and returns a short summary with 0 to 3 changes checked by the rules.
// Every review is saved; nothing in the plan changes until the doctor saves in the plan editor.
export default function PlanReview({ patientId, plan, version, onChanged, onApply }) {
  const [data, setData] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    api("GET", `/patients/${patientId}/reviews`)
      .then(setData)
      .catch((e) => setError(e.message));
  }, [patientId, plan.id, version]);

  async function review() {
    setBusy(true);
    setError("");
    try {
      setData(await api("POST", `/patients/${patientId}/reviews`));
      onChanged(); // the queue: this patient is no longer due
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  const reviews = data?.reviews || [];
  const latest = reviews[0]?.plan_id === plan.id ? reviews[0] : null;
  const earlier = latest ? reviews.slice(1) : reviews;
  return (
    <section className="plan-review" aria-label="Progress review">
      <div className="row-between">
        <span>
          <strong>Progress review</strong>
          {data?.due_on && (
            <span className={`small ${data.due ? "review-due" : "muted"}`}>
              {" "}· {data.due ? `due since ${data.due_on}` : `next due ${data.due_on}`}
            </span>
          )}
        </span>
        <button type="button" className="primary small" onClick={review} disabled={busy}>
          {busy ? "Reviewing…" : "Review progress"}
        </button>
      </div>
      {busy && (
        <p className="small muted busy-line">
          <span className="spinner" aria-hidden="true" />Looking at the ticks, problems and new visits…
        </p>
      )}
      {error && <p className="error small">{error}</p>}
      {latest ? <Review r={latest} onApply={onApply} />
              : data && !busy && <p className="small muted">This plan hasn't been reviewed yet.</p>}
      {earlier.length > 0 && (
        <details className="small">
          <summary>Earlier reviews ({earlier.length})</summary>
          {earlier.map((r) => <Review key={r.id} r={r} earlierPlan={r.plan_id !== plan.id} />)}
        </details>
      )}
    </section>
  );
}

const PARTS = [["going_well", "Going well"], ["not_going_well", "Not going well"], ["not_known", "Not known"]];

// onApply: only for the latest review of the current plan; an earlier one is read-only.
function Review({ r, onApply, earlierPlan }) {
  return (
    <div className="review-result small">
      <div className="muted">Reviewed {r.on}{earlierPlan ? " (earlier plan)" : ""}</div>
      {r.alerts.map((a, i) => <div key={i} className="warning">⚠ {a}</div>)}
      {PARTS.map(([key, title]) => r[key].length > 0 && (
        <div key={key}>
          <strong>{title}</strong>
          <ul>{r[key].map((line, i) => <li key={i}>{line}</li>)}</ul>
        </div>
      ))}
      {onApply ? r.proposals.map((p) => <Proposal key={p.activity_type} p={p} onApply={() => onApply(p)} />)
               : r.proposals.map((p) => <div key={p.activity_type} className="muted">Proposed: {proposalText(p)}</div>)}
      {r.proposals.length === 0 && <div className="muted">No change proposed.</div>}
      {r.looked_up.length > 0 && <div className="muted">Also looked up: {r.looked_up.join(", ")}</div>}
    </div>
  );
}
