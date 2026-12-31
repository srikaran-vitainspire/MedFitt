import { useEffect, useRef, useState } from "react";
import { api } from "./api.js";
import AgentPanel from "./AgentPanel.jsx";
import PatientPlan from "./PatientPlan.jsx";
import Proposal from "./Proposal.jsx";
import RemovalReport from "./RemovalReport.jsx";

// No login. Patient tab: pick a patient and see the plan their doctor
// approved (patients don't chat with the agent). Doctor tab (the portal,
// 2026-12-09): enter a patient id; every doctor gets the same screen, with no
// doctor to choose. Ask the agent about the patient, generate and review plans.

const sexShort = (s) => ({ FEMALE: "F", MALE: "M", OTHER: "O" })[s] || "?";
const FULL_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const pretty = (s) => String(s || "").replace(/_/g, " ").toLowerCase();

const PATIENTS_ERROR = "Couldn't load patients: ";

function patientLabel(p) {
  const history = p.history.length ? ` · ${p.history.map(pretty).join(", ")}` : "";
  return `#${p.id.slice(0, 8)} · ${p.age ?? "?"} ${sexShort(p.sex)} · ${p.visits} visits · last ${p.last_visit}${history}`;
}

export default function App() {
  const [mode, setMode] = useState("patient");
  // The patient list; null while the first load is on its way.
  const [patientList, setPatientList] = useState(null);
  const [patientId, setPatientId] = useState("");
  const [search, setSearch] = useState("");
  const [error, setError] = useState("");
  // Bumped after each reply or review, so the side panels reload.
  const [version, setVersion] = useState(0);
  const bump = () => setVersion((v) => v + 1);
  // Fix 25, step 2: a change proposed in the chat, on its way to the plan editor.
  const [proposal, setProposal] = useState(null);

  // Patient list (the same in both tabs: no doctor is chosen).
  // Only the latest request counts: an older one finishing late (or failing)
  // never overwrites it, and a successful load clears an earlier failure.
  useEffect(() => {
    let live = true;
    const t = setTimeout(() => {
      const params = new URLSearchParams({ limit: "200" });
      if (search.trim()) params.set("search", search.trim());
      api("GET", `/patients?${params}`)
        .then((list) => {
          if (!live) return;
          setPatientList(list);
          setError((current) => (current.startsWith(PATIENTS_ERROR) ? "" : current));
        })
        .catch((e) => {
          if (!live) return;
          setPatientList([]);
          setError(`${PATIENTS_ERROR}${e.message}`);
        });
    }, 300);
    return () => {
      live = false;
      clearTimeout(t);
    };
  }, [search]);

  // A full patient id typed in: open that patient straight away.
  useEffect(() => {
    const id = search.trim().toLowerCase();
    if (FULL_ID.test(id)) setPatientId(id);
  }, [search]);

  function switchMode(next) {
    setMode(next);
    setPatientId("");
    setSearch("");
  }

  const patients = patientList || [];
  const listLoading = patientList === null;
  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2"
                 strokeLinecap="round" strokeLinejoin="round">
              <path d="M22 12h-4l-3 9L9 3l-3 9H2" />
            </svg>
          </span>
          <span>
            <span className="brand-name">MedFit</span>
            <span className="brand-sub">{mode === "doctor" ? "Clinician portal" : "Patient view"}</span>
          </span>
        </div>
        <div className="toggle" role="group" aria-label="View as">
          {["patient", "doctor"].map((m) => (
            <button key={m} className={mode === m ? "on" : ""} onClick={() => switchMode(m)}>
              {m === "patient" ? "Patient" : "Doctor"}
            </button>
          ))}
        </div>
        <span className="spacer" />
        <span className="live small muted"><span className="live-dot" aria-hidden="true" />Live clinic data · read-only · no login</span>
      </header>

      <div className="pickers card">
        <label className="grow">
          {mode === "doctor" ? "Patient to ask about" : "View as patient"}
          <select value={patientId} onChange={(e) => setPatientId(e.target.value)} disabled={!patients.length && !patientId}>
            <option value="">
              {listLoading ? "Loading patients…" : `Choose a patient… (${patients.length})`}
            </option>
            {patientId && !patients.some((p) => p.id === patientId) && (
              <option value={patientId}>#{patientId.slice(0, 8)} · found by id</option>
            )}
            {patients.length > 0 && (
              <optgroup label={`Patients (${patients.length})`}>
                {patients.map((p) => (
                  <option key={p.id} value={p.id}>
                    {patientLabel(p)}
                  </option>
                ))}
              </optgroup>
            )}
          </select>
        </label>
        <label className="search-field">
          Find by patient id
          <span className="search-box">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
                 strokeLinecap="round" aria-hidden="true">
              <circle cx="11" cy="11" r="7" />
              <path d="m20 20-3.5-3.5" />
            </svg>
            <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="first characters, or the full id" />
          </span>
        </label>
      </div>
      {error && <p className="error pad">{error}</p>}
      {mode === "doctor" ? (
        // The review queue as a sidebar (UI redesign, step 3); the plan fills the rest.
        <div className="doctor-layout">
          <ReviewQueue version={version} current={patientId} onOpen={setPatientId} />
          <div className="doctor-main">
            {!patientId ? (
              <>
                <p className="muted center">Paste the full patient id (or pick a patient) to chat or generate a plan.</p>
                {/* Fix 24: for the developers, the exercises doctors removed and why */}
                <details className="record removals">
                  <summary>Exercises doctors removed</summary>
                  <RemovalReport version={version} />
                </details>
              </>
            ) : (
              // The plan covers the page; the chat is a button fixed at the bottom right.
              <div className="doctor-page">
                {/* key: a new panel per patient, so a late reply for the previous patient can't land here */}
                <AgentPanel key={`panel-${patientId}`} patientId={patientId} version={version} onChanged={bump}
                            proposal={proposal} onProposalTaken={() => setProposal(null)} />
                <details className="record">
                  <summary>
                    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
                         strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
                      <path d="M14 2v6h6M8 13h8M8 17h5" />
                    </svg>
                    Patient record (what the agent sees)
                  </summary>
                  <ContextPanel key={patientId} patientId={patientId} />
                </details>
                <ChatWidget key={`chat-${patientId}`} patientId={patientId} onReply={bump} onApply={setProposal} />
              </div>
            )}
          </div>
        </div>
      ) : !patientId ? (
        <p className="muted center">Pick a patient to see the plan their doctor approved.</p>
      ) : (
        <PatientPlan key={patientId} patientId={patientId} />
      )}
    </div>
  );
}

// Drafts waiting for review, every patient's, oldest first (the portal: no doctor is chosen);
// then the approved plans due for a progress review (fix 25, step 3).
function ReviewQueue({ version, current, onOpen }) {
  const [items, setItems] = useState([]);
  const [due, setDue] = useState([]);

  useEffect(() => {
    api("GET", "/review-queue")
      .then(setItems)
      .catch(() => setItems([]));
    api("GET", "/reviews-due")
      .then(setDue)
      .catch(() => setDue([]));
  }, [version]);

  if (!items.length && !due.length) return null;
  return (
    <aside className="queue" aria-label="Drafts and progress reviews waiting">
      <div className="queue-head">
        <span className="queue-title">Review queue</span>
        <span className="queue-count">{items.length + due.length}</span>
      </div>
      <div className="queue-items">
        {items.map((q) => (
          <button key={q.proposal_id} className={`queue-item ${q.patient_id === current ? "on" : ""}`}
                  onClick={() => onOpen(q.patient_id)}>
            <span className="queue-row">
              <strong>#{q.patient_id.slice(0, 8)}</strong>
              <span className={`badge src-${q.source} sev-${q.severity}`}>
                {q.source === "doctor" ? "doctor must write" : q.severity}
              </span>
            </span>
            <span className="small">{q.age ?? "?"} {sexShort(q.sex)}</span>
            <span className="small muted ellipsis">{q.problem || "—"}</span>
          </button>
        ))}
        {due.map((q) => (
          <button key={q.plan_id} className={`queue-item ${q.patient_id === current ? "on" : ""}`}
                  onClick={() => onOpen(q.patient_id)}>
            <span className="queue-row">
              <strong>#{q.patient_id.slice(0, 8)}</strong>
              <span className="badge review-due-badge">Progress review due</span>
            </span>
            <span className="small">{q.age ?? "?"} {sexShort(q.sex)}</span>
            <span className="small muted">Due since {q.due_on}</span>
          </button>
        ))}
      </div>
    </aside>
  );
}

// When a chat was last used, e.g. "2 Dec, 17:41".
function chatWhen(iso) {
  return new Date(iso).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}

// The doctor chat as a small button fixed at the bottom right. Closing only
// hides the window: the chat stays mounted, so its messages, and an answer
// still on its way, are kept until the patient changes.
function ChatWidget({ patientId, onReply, onApply }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <div className={`chat-window ${open ? "open" : ""}`} aria-hidden={!open}>
        <Chat patientId={patientId} onReply={onReply} onClose={() => setOpen(false)}
              onApply={(p) => { setOpen(false); onApply(p); }} />
      </div>
      {!open && (
        <button type="button" className="chat-fab" onClick={() => setOpen(true)} title="Ask the AI about this patient">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
               strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M21 11.5a8.4 8.4 0 0 1-9 8.4 8.6 8.6 0 0 1-3.8-.9L3 21l1.9-5.2A8.4 8.4 0 1 1 21 11.5z" />
          </svg>
          Ask AI
        </button>
      )}
    </>
  );
}

function Chat({ patientId, onReply, onClose, onApply }) {
  const [messages, setMessages] = useState([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  // Fix 18a: the chat on screen (null: the one used last, as the server decides),
  // this patient's chats (shared by every doctor), and whether that list is open.
  const [threadId, setThreadId] = useState(null);
  const [chats, setChats] = useState([]);
  const [showChats, setShowChats] = useState(false);
  const [chatError, setChatError] = useState("");
  const endRef = useRef(null);
  const who = { patient_id: patientId };

  function loadChats() {
    return api("GET", `/chats?${new URLSearchParams(who)}`)
      .then((list) => {
        setChats(list);
        return list;
      })
      .catch(() => []);
  }

  // A chat's messages are saved on the server: show them again after a reload.
  function loadHistory(thread) {
    const query = new URLSearchParams(thread ? { ...who, thread_id: thread } : who);
    return api("GET", `/chat/history?${query}`)
      .then((saved) => setMessages(saved.map((m) => ({ role: m.role, content: m.content,
                                                       lookedUp: m.meta?.looked_up || [],
                                                       proposal: m.meta?.proposal }))))
      .catch((err) => setChatError(err.message));
  }

  // Opening a patient shows the chat used last; the list says which one that is.
  useEffect(() => {
    loadHistory(null);
    loadChats().then((list) => setThreadId(list[0]?.thread_id ?? null));
  }, [patientId]);

  async function newChat() {
    setChatError("");
    try {
      const chat = await api("POST", "/chats", who);
      setThreadId(chat.thread_id);
      setMessages([]);
      setShowChats(false);
      loadChats();
    } catch (err) {
      setChatError(err.message);
    }
  }

  function openChat(thread) {
    setChatError("");
    setShowChats(false);
    if (thread === threadId) return;
    setThreadId(thread);
    setMessages([]);
    loadHistory(thread);
  }

  useEffect(() => {
    // "nearest": scroll the messages box only, never the plan page behind the chat.
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [messages, busy]);

  async function send(e) {
    e.preventDefault();
    const message = text.trim();
    if (!message) return;
    setText("");
    setBusy(true);
    setMessages((m) => [...m, { role: "user", content: message }]);
    try {
      const out = await api("POST", "/chat", { ...who, message, thread_id: threadId });
      setMessages((m) => [
        ...m,
        { role: "assistant", content: out.reply, lookedUp: out.looked_up || [], proposal: out.proposal },
        // Bug #3: the answer came, but the chat log couldn't be saved.
        ...(out.saved === false
          ? [{ role: "error", content: "This answer couldn't be saved: it won't show after a reload." }]
          : []),
      ]);
      setThreadId(out.thread_id);
      loadChats(); // the title, question count and order have changed
      onReply();
    } catch (err) {
      setMessages((m) => [...m, { role: "error", content: err.message }]);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="chat card">
      <div className="chat-head">
        <span className="chat-who">
          <span className="chat-name">Ask AI</span>
          <span className="chat-sub">About patient #{patientId.slice(0, 8)}</span>
        </span>
        <span className="chat-actions">
          <button type="button" className="chat-btn" disabled={busy || chats.length === 0}
                  onClick={() => setShowChats((s) => !s)}>
            Previous chats ({chats.length}) {showChats ? "▴" : "▾"}
          </button>
          {/* An empty chat is already new: nothing to start. */}
          <button type="button" className="chat-btn" disabled={busy || messages.length === 0} onClick={newChat}>
            + New chat
          </button>
          {onClose && (
            <button type="button" className="chat-btn chat-close" onClick={onClose} title="Close the chat" aria-label="Close the chat">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
                   strokeLinecap="round" aria-hidden="true">
                <path d="M18 6 6 18M6 6l12 12" />
              </svg>
            </button>
          )}
        </span>
      </div>
      {showChats && (
        <ul className="chat-list">
          {chats.map((c) => (
            <li key={c.thread_id}>
              <button type="button" className={c.thread_id === threadId ? "on" : ""} onClick={() => openChat(c.thread_id)}>
                <span className="chat-title">{c.title || "New chat (no questions yet)"}</span>
                <span className="muted small">
                  {chatWhen(c.last_at)} · {c.questions} question{c.questions === 1 ? "" : "s"}
                  {c.thread_id === threadId ? " · open" : ""}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {chatError && <p className="error small">{chatError}</p>}
      <div className="messages">
        {messages.length === 0 && (
          <p className="muted">Ask about this patient, e.g. “What happened at the last visit?” or “Summarise their BP trend.”</p>
        )}
        {messages.map((m, i) => (
          <div key={i} className={`msg ${m.role}`}>
            <div className="content">{m.content}</div>
            {m.proposal && <Proposal p={m.proposal} onApply={() => onApply(m.proposal)} />}
            {/* What the agent checked for this answer (fix 18), built by the backend from its
                real tool calls, never from the AI's text. None: no line. */}
            {m.lookedUp?.length > 0 && (
              <div className="looked-up">
                <span>Looked up:</span>
                {m.lookedUp.map((t, j) => (
                  <span key={j} className="tool-tag">{t}</span>
                ))}
              </div>
            )}
          </div>
        ))}
        {busy && (
          <div className="msg assistant typing" aria-label="Thinking…">
            <span /><span /><span />
          </div>
        )}
        <div ref={endRef} />
      </div>
      <form className="composer" onSubmit={send}>
        <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Type a message" maxLength={2000}
               aria-label="Message" />
        <button className="primary send-btn" disabled={busy || !text.trim()} aria-label="Send" title="Send">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
               strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="m22 2-7 20-4-9-9-4z" />
            <path d="M22 2 11 13" />
          </svg>
        </button>
      </form>
    </section>
  );
}

function ContextPanel({ patientId }) {
  const [ctx, setCtx] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    setCtx(null);
    setError("");
    api("GET", `/patients/${patientId}/context`).then(setCtx).catch((e) => setError(e.message));
  }, [patientId]);

  if (error) return <p className="error">{error}</p>;
  if (!ctx) return <p className="muted">Loading what the agent sees…</p>;

  const { patient, body, conditions, vital_flags, vitals_recent, medicines, care, alerts, history_other } = ctx;
  const summary = ctx.clinical_summary;
  const labs = ctx.labs || [];
  return (
    // UI redesign (step 7): the record's sections in a grid of cards.
    <>
    {/* 2026-12-22: an age the agent doesn't cover: the record is shown, no plan or chat. */}
    {ctx.outside_ages && <p className="warning pad">⚠ {ctx.outside_ages}</p>}
    <div className="record-grid">
      <div className="card record-summary">
        <h3>What the agent sees</h3>
        <div className="small">
          {patient.age} y · {pretty(patient.sex)} · {patient.language || "language not recorded"}
        </div>
        <div className="small">
          {body.bmi
            ? `BMI ${body.bmi} (${body.weight_kg} kg, ${body.height_cm} cm, ${body.measured_on})`
            : body.weight_kg
              ? `Weight ${body.weight_kg} kg (${body.measured_on}) · no BMI: height ${body.height_cm ? `${body.height_cm} cm looks wrong` : "not recorded"}`
              : "No height/weight recorded"}
        </div>
        <div className="small muted">
          {care.visits} visits · {care.first_visit} → {care.last_visit}
        </div>
      </div>

      {(alerts.emergencies.length > 0 || alerts.referrals.length > 0) && (
        <Section title="Alerts" tone="alert">
          {alerts.emergencies.map((a, i) => (
            <Row key={`e${i}`}>Emergency on {a.date}: {a.diagnosis || "no diagnosis recorded"}</Row>
          ))}
          {alerts.referrals.map((a, i) => (
            <Row key={`r${i}`}>
              Referral on {a.date}
              {a.to ? ` to ${a.to}` : ""}
              {a.for ? ` for ${a.for}` : ""}
            </Row>
          ))}
        </Section>
      )}

      <Section title="Vital flags (last 5 visits)" empty="No abnormal vitals flagged">
        {vital_flags.map((f, i) => (
          <Row key={i}>
            <span className={`badge ${f.severity === "CRITICAL" ? "emergency" : "priority"}`}>{pretty(f.severity)}</span>{" "}
            {pretty(f.code)} = {f.value} · {f.date}
          </Row>
        ))}
      </Section>

      {summary && (
        <Section title="Clinical flags">
          <Row>
            Exercise:{" "}
            <span className={`badge ${summary.exercise_suitable === false ? "priority" : "routine"}`}>
              {summary.exercise_suitable === false ? "not suitable" : summary.exercise_suitable ? "suitable" : "not assessed"}
            </span>
            {summary.patient_type ? ` · main type ${summary.patient_type}` : ""}
            {summary.exercise_reason && <span className="muted"> · {summary.exercise_reason} (screening, not a safety check)</span>}
          </Row>
          {summary.flags.map((f, i) => (
            <Row key={i}>
              <span className={`badge ${f.level === "high" ? "emergency" : "priority"}`}>{f.level}</span> {f.title}
              {f.evidence && <div className="muted">{f.evidence}</div>}
            </Row>
          ))}
        </Section>
      )}

      {labs.length > 0 && (
        <Section title="Lab results">
          {labs.map((l, i) => (
            <Row key={i}>
              {l.date}: {l.name} {l.value}
              {l.status && (
                <>
                  {" "}
                  <span className={`badge ${labBadge(l.status)}`}>{l.status}</span>
                </>
              )}
            </Row>
          ))}
        </Section>
      )}

      <Section title="Conditions">
        {conditions.doctor_recorded.map((c, i) => (
          <Row key={`d${i}`}>
            {c.name} <span className="muted">· doctor recorded{c.severity ? `, ${pretty(c.severity)}` : ""}</span>
          </Row>
        ))}
        {conditions.health_history.map((h) => (
          <Row key={h.item}>
            {pretty(h.item)} <span className="muted">· health history{h.notes ? `: ${h.notes}` : ""}</span>
          </Row>
        ))}
        {conditions.long_term_conditions.map((c, i) => (
          <Row key={`l${i}`}>
            {typeof c === "string" ? c : c.name || JSON.stringify(c)} <span className="muted">· long-term list</span>
          </Row>
        ))}
        {!conditions.doctor_recorded.length && !conditions.health_history.length && !conditions.long_term_conditions.length && (
          <Row muted>No recorded conditions</Row>
        )}
        {conditions.recent_diagnoses.length > 0 && <div className="small muted sub">Recent diagnoses</div>}
        {conditions.recent_diagnoses.map((d, i) => (
          <Row key={`x${i}`}>
            {d.date}: {d.confirmed || d.provisional}
            {d.confirmed && d.provisional && d.confirmed !== d.provisional ? ` (provisional: ${d.provisional})` : ""}
          </Row>
        ))}
      </Section>

      <Section title={`Current medicines${medicines.from ? ` (${medicines.from})` : ""}`} empty="No medicines on the latest prescription">
        {medicines.items.map((m, i) => (
          <Row key={i}>
            {m.name} {[m.dosage, m.frequency, m.duration].filter(Boolean).join(" · ")}
          </Row>
        ))}
      </Section>
      {ctx.visits.some((v) => v.patient_instructions) && (
        <Section title="Doctor's notes (latest 3 visits)">
          {ctx.visits
            .filter((v) => v.patient_instructions)
            .slice(0, 3)
            .map((v, i) => (
              <Row key={i}>
                <span className="muted">
                  {v.date}
                  {v.doctor ? ` · Dr. ${v.doctor}` : ""}
                  {i === 0 ? " · latest" : ""}
                </span>
                <div className="pre">{v.patient_instructions}</div>
              </Row>
            ))}
        </Section>
      )}

      <VisitHistory patientId={patientId} />

      <Section title="Recent vitals" empty="No vitals recorded">
        {vitals_recent.length > 0 && <VitalsTable rows={vitals_recent.slice(0, 10)} />}
      </Section>

      <Section title="Care">
        {care.followups ? (
          <Row>
            Follow-ups: {care.followups.pending || 0} pending
            {care.followups.next_due ? ` (next ${care.followups.next_due})` : ""} · {care.followups.missed || 0} missed
            {care.followups.last_missed ? ` (last ${care.followups.last_missed})` : ""}
          </Row>
        ) : (
          <Row>Follow-ups: none recorded</Row>
        )}
        {care.open_episodes.map((e, i) => (
          <Row key={`ep${i}`}>
            Open episode since {e.since}: {e.chief_complaint || "—"}
          </Row>
        ))}
        {care.open_tasks.map((t, i) => (
          <Row key={`t${i}`}>
            Task: {pretty(t.task_type)} ({pretty(t.status)}
            {t.due_date ? `, due ${t.due_date}` : ""})
          </Row>
        ))}
        {care.recent_complaints.length > 0 && <div className="small muted sub">Recent complaints</div>}
        {care.recent_complaints.slice(0, 5).map((c, i) => (
          <Row key={`c${i}`}>
            {c.date}: {c.complaint}
            {c.duration ? ` (${c.duration})` : ""}
          </Row>
        ))}
      </Section>

      {history_other.length > 0 && (
        <Section title="Other history">
          {history_other.map((h) => (
            <Row key={h.item}>
              {pretty(h.item)}
              {h.notes ? `: ${h.notes}` : ""}
            </Row>
          ))}
        </Section>
      )}

      <details className="card raw">
        <summary className="small">Raw context (JSON)</summary>
        <pre>{JSON.stringify(ctx, null, 2)}</pre>
      </details>
    </div>
    </>
  );
}

// Every visit, picked by date: what was recorded at it. For the doctor only:
// the AI reads the latest visits from the context, not this.
function VisitHistory({ patientId }) {
  const [visits, setVisits] = useState(null);
  const [picked, setPicked] = useState(0);
  const [error, setError] = useState("");

  useEffect(() => {
    setVisits(null);
    setPicked(0);
    setError("");
    api("GET", `/patients/${patientId}/visits`)
      .then(setVisits)
      .catch((e) => setError(e.message));
  }, [patientId]);

  if (error) return <p className="error small pad">Couldn't load the visit history: {error}</p>;
  if (!visits?.length) return null;
  const v = visits[picked] || visits[0];
  const vitals = Object.entries(v.vitals || {});
  return (
    <Section title={`Visit history (${visits.length} visits)`}>
      <select value={picked} onChange={(e) => setPicked(Number(e.target.value))}>
        {visits.map((x, i) => (
          <option key={i} value={i}>
            {x.date}
            {x.doctor ? ` · Dr. ${x.doctor}` : ""}
            {x.complaint ? ` · ${x.complaint.slice(0, 40)}` : ""}
          </option>
        ))}
      </select>
      <Row>
        <span className="muted">Complaint: </span>
        {v.complaint || "—"}
        {v.duration ? ` (${v.duration})` : ""}
      </Row>
      {(v.diagnosis_confirmed || v.diagnosis_provisional) && (
        <Row>
          <span className="muted">Diagnosis: </span>
          {v.diagnosis_confirmed || `${v.diagnosis_provisional} (provisional)`}
        </Row>
      )}
      {vitals.length > 0 && (
        <Row>
          <span className="muted">Readings: </span>
          {vitals.map(([k, x]) => `${pretty(k)} ${x}`).join(" · ")}
        </Row>
      )}
      {v.labs?.length > 0 && (
        <Row>
          <span className="muted">Labs: </span>
          {v.labs.map((l) => `${l.name} ${l.value}${l.status ? ` (${l.status})` : ""}`).join(" · ")}
        </Row>
      )}
      {v.medicines?.length > 0 && (
        <Row>
          <span className="muted">Medicines: </span>
          {v.medicines.map((m) => m.name).join(", ")}
        </Row>
      )}
      {v.emergency && <Row>Emergency visit</Row>}
      {v.referral && (
        <Row>
          Referral{v.referral.to ? ` to ${v.referral.to}` : ""}
          {v.referral.for ? ` for ${v.referral.for}` : ""}
        </Row>
      )}
      <Row>
        <span className="muted">Doctor's note: </span>
        <span className="pre">{v.patient_instructions || "—"}</span>
      </Row>
    </Section>
  );
}

function Section({ title, children, empty, tone }) {
  const hasContent = Array.isArray(children) ? children.flat().some(Boolean) : Boolean(children);
  return (
    <div className={`card record-section ${tone === "alert" ? "notice emergency" : ""}`}>
      <h3>{title}</h3>
      {hasContent ? children : <div className="small muted">{empty || "—"}</div>}
    </div>
  );
}

function Row({ children, muted }) {
  return <div className={`small row-item ${muted ? "muted" : ""}`}>{children}</div>;
}

const VITAL_COLUMNS = [
  ["bp", "BP"],
  ["pulse", "Pulse"],
  ["spo2", "SpO₂"],
  ["sugar_mg_dl", "Sugar"],
  ["hb", "Hb"],
  ["weight_kg", "Wt"],
];

// A lab's status as the report gave it: "Critical (Low)", "High", "Normal", "Unverified (check source)".
function labBadge(status) {
  const s = status.toLowerCase();
  if (s.startsWith("critical")) return "emergency";
  if (s.startsWith("normal")) return "routine";
  if (s.startsWith("unverified")) return "";
  return "priority";
}

function VitalsTable({ rows }) {
  return (
    <table>
      <thead>
        <tr>
          <th>Date</th>
          {VITAL_COLUMNS.map(([, label]) => (
            <th key={label}>{label}</th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.slice(0, 6).map((r, i) => (
          <tr key={i}>
            <td>{r.date}</td>
            {VITAL_COLUMNS.map(([key]) => (
              <td key={key}>
                {r[key] ??
                  (key === "bp" && r.bp_sys
                    ? `${r.bp_sys}/${r.bp_dia}`
                    : key === "sugar_mg_dl"
                      ? r.fasting_sugar_mg_dl ?? r.nonfasting_sugar_mg_dl ?? "–"
                      : "–")}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
