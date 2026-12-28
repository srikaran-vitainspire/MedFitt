import { useEffect, useState } from "react";
import { api } from "./api.js";

// Fix 24 (2026-12-28): for us, the developers. Every exercise doctors removed with Remove, across all
// patients, with the reasons; removed `mark_at` times or more is marked, to change it or add an alternative.
const reasonsText = (x) =>
  [
    ...x.reasons.map((r) => `${r.reason}${r.count > 1 ? ` ×${r.count}` : ""}`),
    ...(x.no_reason ? [`no reason${x.no_reason > 1 ? ` ×${x.no_reason}` : ""}`] : []),
  ].join(", ");

export default function RemovalReport({ version }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api("GET", "/exercise-removals").then(setData).catch((e) => setError(e.message));
  }, [version]);

  if (error) return <p className="error small">{error}</p>;
  if (!data) return <p className="small muted">Loading…</p>;
  if (!data.exercises.length) return <p className="small muted">No exercise has been removed yet.</p>;
  return (
    <div className="removal-report">
      <p className="small muted">
        Every exercise doctors removed, across all patients. Removed {data.mark_at} or more times: marked ⚠, for us
        to change it or add an alternative.
      </p>
      <table className="small">
        <thead>
          <tr>
            <th>Exercise</th>
            <th>Removed</th>
            <th>Patients</th>
            <th>Reasons</th>
            <th>Last</th>
          </tr>
        </thead>
        <tbody>
          {data.exercises.map((x) => (
            <tr key={x.activity_type} className={x.marked ? "marked" : ""}>
              <td>{x.marked ? "⚠ " : ""}{x.name}</td>
              <td>{x.removals}</td>
              <td>{x.patients}</td>
              <td>{reasonsText(x)}</td>
              <td>{x.last}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
