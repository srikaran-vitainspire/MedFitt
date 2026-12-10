// The weekly timetable (2026-12-10): which exercise on which day of the plan's
// week. Day 1 is the day the doctor approves the plan, so the same plan day is
// always the same weekday. Built by the backend (store/schedule.py); this only
// shows it.

// The date of plan day n (1..7) of the week starting on startIso, as YYYY-MM-DD.
export function planDayIso(startIso, n) {
  const d = new Date(`${startIso}T12:00:00`);
  d.setDate(d.getDate() + n - 1);
  return d.toLocaleDateString("en-CA");
}

export const weekdayShort = (iso) => new Date(`${iso}T12:00:00`).toLocaleDateString(undefined, { weekday: "short" });

// "Wed · Fri · Sun" for plan days [1, 3, 5] of a plan given on a Wednesday; "Every day" for all 7.
export function daysText(planDays, startIso) {
  if (!planDays?.length) return "";
  if (planDays.length >= 7) return "Every day";
  if (!startIso) return planDays.map((n) => `Day ${n}`).join(" · ");
  return planDays.map((n) => weekdayShort(planDayIso(startIso, n))).join(" · ");
}

// rows: [{ name, days: [1..7] }]. startIso: the approval day (null for a draft: "Day 1".."Day 7").
// todayNo: the plan day to highlight (1..7), if any.
export default function WeekTable({ rows, startIso = null, todayNo = null, className = "" }) {
  if (!rows?.length) return null;
  const days = [1, 2, 3, 4, 5, 6, 7];
  const label = (n) => (startIso ? weekdayShort(planDayIso(startIso, n)) : `Day ${n}`);
  return (
    <div className={`week-table ${className}`}>
      <table>
        <thead>
          <tr>
            <th />
            {days.map((n) => (
              <th key={n} className={n === todayNo ? "today" : ""}>{label(n)}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.name}>
              <td className="name">{r.name}</td>
              {days.map((n) => (
                <td key={n} className={n === todayNo ? "today" : ""}>
                  {r.days?.includes(n) ? <span className="on" aria-label="planned">●</span> : ""}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
