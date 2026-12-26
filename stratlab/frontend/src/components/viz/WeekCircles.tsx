import { useEffect, useRef, type CSSProperties, type UIEvent } from "react";
import { Link } from "react-router-dom";
import { fmtDate } from "../../lib/format";
import { watchSize } from "../../lib/resize";
import type { SpreadTone } from "./Spread";
import "./weekCircles.css";

export interface CircleRow { id: string; name: string; /** under the name: what sizes the circle, in words */ sub?: string | null; size: number | null; tone: SpreadTone; href: string; /** its figures, a line each, for the pointer; on a phone the first stands under its name */ facts: string[]; mine?: boolean }
export interface CircleDay { date: string; count: number; rows: CircleRow[]; weekend: boolean }

const MOST = 17, LEAST = 4;
const wide = (r: number): CSSProperties => ({ width: r * 2, height: r * 2 });

/** Two weeks as a calendar, a circle a company, as large as the company (web246, the results calendar): the weeks one above the other, a day's companies the largest
 * first; a day with more than its cell holds scrolls inside it and reads the rest as it is scrolled. The pointer says a company's figures; a press opens it. */
export function WeekCircles({ days, today, onNear, none = "None", testId = "week-circles", label }: { days: CircleDay[]; today: string; onNear?: (day: string) => void; none?: string; testId?: string; label: string }) {
  const top = Math.max(0, ...days.flatMap((d) => d.rows.map((r) => r.size ?? 0)));
  return (
    <ol className="viz-week" data-testid={testId} aria-label={label}>
      {days.map((d) => <Day key={d.date} d={d} today={today} top={top} none={none} onNear={onNear} />)}
    </ol>
  );
}

function Day({ d, today, top, none, onNear }: { d: CircleDay; today: string; top: number; none: string; onNear?: (day: string) => void }) {
  const list = useRef<HTMLUListElement>(null), unread = d.count - d.rows.length;
  const look = () => { const b = list.current; if (b) b.toggleAttribute("data-cut", b.scrollHeight - b.scrollTop - b.clientHeight > 5); };
  useEffect(() => { look(); const b = list.current; return b ? watchSize(b, look) : undefined; });
  const near = (e: UIEvent<HTMLUListElement>) => { const b = e.currentTarget; if (b.scrollHeight - b.scrollTop - b.clientHeight < 90 && unread > 0) onNear?.(d.date); look(); };
  const long = d.count > 6;
  return (
    <li className="viz-week-day" data-day={d.date} data-none={d.count ? undefined : ""} data-today={d.date === today ? "" : undefined}>
      <div className="viz-week-top"><b>{fmtDate(d.date, { year: false })}</b><span>{d.date === today ? "Today" : new Date(`${d.date}T12:00:00Z`).toLocaleDateString("en-GB", { weekday: "short", timeZone: "UTC" })}{long && `, ${d.count.toLocaleString("en-IN")}`}</span></div>
      {d.count === 0 ? <span className="k-note">{d.weekend ? "Weekend" : none}</span> : (
        <ul ref={list} onScroll={near} tabIndex={long ? 0 : undefined} aria-label={long ? `${d.count} companies on ${fmtDate(d.date, { year: false })}` : undefined}>
          {d.rows.map((r) => (
            <li key={r.id} data-id={r.id} data-mine={r.mine ? "" : undefined}>
              <Link to={r.href} title={[...(r.mine ? ["Yours"] : []), ...r.facts].join("\n")}>
                <span className="viz-week-c"><i data-tone={r.tone} style={wide(r.size != null && top > 0 ? Math.max(LEAST, Math.sqrt(r.size / top) * MOST) : LEAST)} /></span>
                <span className="viz-week-n"><b>{r.name}</b>{r.sub && <span>{r.sub}</span>}</span>
              </Link>
              {r.facts[0] && <small>{r.facts[0]}{r.mine ? ". Yours" : ""}</small>}
            </li>))}
          {unread > 0 && <li className="viz-week-more">{unread.toLocaleString("en-IN")} more load as you scroll</li>}
        </ul>)}
    </li>
  );
}
