import { useEffect, useMemo, useRef, type UIEvent } from "react";
import { Link } from "react-router-dom";
import { TYPE_NAME, type CalRow } from "../../lib/calendarRows";
import { CAL_ORDER, KIND, weeksGrid, type DayCell } from "../../lib/calendarWeeks";
import { fmtDate } from "../../lib/format";
import { shortName } from "../../lib/ipoView";
import { watchSize } from "../../lib/resize";
import { Key, Pick, type SpreadTone } from "./index";
import "./weeksPicture.css";

export const KIND_TONE: Record<CalRow["type"], SpreadTone> = { event: "gold", action: "pink", results: "blue", ipo: "up", call: "flat", money: "orange" };
const KIND_KEY: Record<CalRow["type"], string> = { event: "Market events", action: "Dividends and splits", results: "Results", ipo: "IPO dates", call: "Company calls and meets", money: "My money dates" };
const DOTS = 36;                                                    // more dates than this in a day are a bar of their kinds, not a dot each

/** The Calendar as a picture (Release 241): a cell a day, a dot a date in its kind's colour, and every date by name; a day with more than its cell holds
 * scrolls inside it. The pointer says a date's facts (on a phone they stand under its name); a press opens it. */
export function WeeksPicture({ rows, today, span, order, onOrder, types, waiting, onNear }: { rows: CalRow[]; today: string; span: string; order: string; onOrder: (v: string) => void; /** the kinds this view can hold, for the legend */ types: CalRow["type"][];
  /** how many of a day's dates are still to be read */ waiting: Record<string, number>; /** a day whose list has been scrolled near its end */ onNear: (day: string) => void }) {
  const grid = useMemo(() => weeksGrid(rows, today, span, order, waiting), [rows, today, span, order, waiting]);
  return (
    <div className="cal-weeks" data-testid="cal-weeks">
      <div className="cal-top"><Key items={KIND.filter((k) => types.includes(k)).map((k) => ({ tone: KIND_TONE[k], text: KIND_KEY[k] }))} />
        <Pick label="Order in a day" value={order} fallback="kind" onChange={onOrder} options={CAL_ORDER} /></div>
      {grid.lead.length > 0 && <ol className="cal-lead">{grid.lead.map((c) => <Day key={c.date} c={c} today={today} onNear={onNear} />)}</ol>}
      <ol className="cal-grid" data-long={grid.cells.length > grid.cols * 2 ? "" : undefined} style={{ ["--cols" as string]: grid.cols }}>{grid.cells.map((c) => <Day key={c.date} c={c} today={today} onNear={onNear} />)}</ol>
      {grid.left > 0 && <p className="k-note cal-left">{grid.left} week{grid.left === 1 ? "" : "s"} with nothing on file {grid.left === 1 ? "is" : "are"} left out.</p>}
    </div>
  );
}

function Day({ c, today, onNear }: { c: DayCell; today: string; onNear: (day: string) => void }) {
  const unread = c.count - c.rows.length;
  const list = useRef<HTMLUListElement>(null);
  // Measured, since a name of two lines counts for two: the list fades at the foot while there is more below, and one that would hide fewer than three dates shows them all.
  const look = () => {
    const b = list.current;
    if (!b) return;
    if (b.scrollTop === 0) {
      b.removeAttribute("data-full");
      const foot = b.getBoundingClientRect().bottom, under = [...b.children].filter((x) => x.getBoundingClientRect().bottom > foot + 4).length;
      b.toggleAttribute("data-full", under > 0 && under < 3 && unread <= 0);
    }
    b.toggleAttribute("data-cut", b.scrollHeight - b.scrollTop - b.clientHeight > 5);
  };
  useEffect(() => { look(); const b = list.current; return b ? watchSize(b, look) : undefined; });
  const near = (e: UIEvent<HTMLUListElement>) => { const b = e.currentTarget; if (b.scrollHeight - b.scrollTop - b.clientHeight < 80 && unread > 0) onNear(c.date); look(); };
  const dots: { tone: SpreadTone; n: number }[] = KIND.map((k) => ({ tone: KIND_TONE[k], n: c.rows.filter((r) => r.type === k).length + (k === "results" ? unread : 0) })).filter((d) => d.n > 0);
  return (
    <li className="cal-day" data-day={c.date} data-none={c.count ? undefined : ""} data-today={c.date === today ? "" : undefined}>
      <div className="cal-day-top"><b>{fmtDate(c.date, { weekday: true, year: false })}{c.date === today ? ", today" : ""}</b>{c.count > 0 && <span>{c.count.toLocaleString("en-IN")}</span>}</div>
      {c.count > 0 && (c.count <= DOTS
        ? <div className="cal-dots" aria-hidden="true">{dots.flatMap((d) => Array.from({ length: d.n }, (_, i) => <i key={`${d.tone}${i}`} data-tone={d.tone} />))}</div>
        : <div className="cal-dots bar" aria-hidden="true">{dots.map((d) => <i key={d.tone} data-tone={d.tone} style={{ flexGrow: d.n }} />)}</div>)}
      {c.count > 0 ? (
        <ul ref={list} onScroll={near}>
          {c.rows.map((r) => (
            <li key={r.id} data-tone={KIND_TONE[r.type]} data-mine={r.mine ? "" : undefined}>
              <Link to={r.to} title={`${r.name}${r.mine ? " (yours)" : ""}\n${TYPE_NAME[r.type]}${r.detail ? `: ${r.detail}` : ""}`}>
                <span className="n">{shortName(r.name).replace(/^Index changes take effect:/, "Index changes:")}</span>{r.tag && <span className="t">{r.tag}</span>}
              </Link>
              <small>{TYPE_NAME[r.type]}{r.detail ? `: ${r.detail}` : ""}{r.mine ? ". Yours" : ""}</small>
            </li>))}
          {unread > 0 && <li className="cal-unread">{unread.toLocaleString("en-IN")} more load as you scroll</li>}
        </ul>
      ) : <span className="k-note">Nothing on file yet</span>}
    </li>
  );
}
