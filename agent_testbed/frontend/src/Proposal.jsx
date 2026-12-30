// Fix 25: a change to the approved plan proposed in the chat (step 2) or in a progress review
// (step 3), already checked by the rules. The button only opens the plan editor: nothing
// changes until the doctor saves.
const dose = (d) => `${d.sets} × ${d.amount}`;

export function proposalText(p) {
  const unit = p.exercise?.unit || "";
  const what = {
    lower_dose: () => `${p.name}: ${dose(p.from)} → ${dose(p.exercise)} ${unit}`,
    replace: () => `Replace ${p.name} with ${p.exercise.name}, ${dose(p.exercise)} ${unit}`,
    remove: () => `Remove ${p.name}`,
    add: () => `Add ${p.exercise.name}, ${dose(p.exercise)} ${unit}`,
  }[p.action];
  return what ? what() : "";
}

export default function Proposal({ p, onApply }) {
  const what = proposalText(p);
  if (!what) return null;
  return (
    <div className="proposal">
      <strong>Proposed: {what}</strong>
      <div>{p.reason}</div>
      {p.cautions?.map((c, i) => <div key={i} className="warning">⚠ {c}</div>)}
      <button type="button" className="primary small" onClick={onApply}>Apply in plan editor</button>
    </div>
  );
}
