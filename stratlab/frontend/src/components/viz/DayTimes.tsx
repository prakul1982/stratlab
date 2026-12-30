import type { CSSProperties, ReactNode } from "react";
import { Link } from "react-router-dom";
import { dayColumns } from "../../lib/callsView";
import { fmtDate } from "../../lib/format";
import { evenRows } from "../kit/blocks";
import { useScrolls } from "../kit/blocks/parts";
import type { SpreadTone } from "./Spread";
import { useSize } from "./useSize";
import "./dayTimes.css";

export interface TimeChip { id: string; name: string; /** its time, at the right */ time?: string | null; tone: SpreadTone; href: string; /** a line each, for the pointer; a phone shows the first under the name */ facts: string[]; mine?: boolean }
export interface TimeDay { date: string; count: number; chips: TimeChip[] }
/** How many calls a day shows before it scrolls. */
const MOST = 9;
const tracks = (n: number) => ({ "--t": n } as CSSProperties), wide = (n: number) => ({ "--s": n } as CSSProperties);

/** A card a day, its companies in order of time (the redesign, picture 94): a busy day has a column of its own, short days share one. On a phone the days stand one under the other. */
export function DayTimes({ days, today, label, none = "None", testId = "day-times" }: { days: TimeDay[]; today: string; label: string; none?: ReactNode; testId?: string }) {
  const [box, { w }] = useSize<HTMLDivElement>(), across = w < 620 ? 1 : Math.max(2, Math.min(6, Math.floor(w / 180)));
  const cols = across === 1 ? days.map((d) => [d]) : dayColumns(days, MOST), g = evenRows(cols.length, across);
  return (
    <div className="viz-times" ref={box} data-testid={testId} role="group" aria-label={label} style={tracks(g.tracks)}>
      {w > 0 && cols.map((c, i) => <div key={c[0].date} style={wide(g.span[i])}>{c.map((d) => <Day key={d.date} d={d} today={d.date === today} none={none} />)}</div>)}
    </div>
  );
}

function Day({ d, today, none }: { d: TimeDay; today: boolean; none: ReactNode }) {
  const list = useScrolls<HTMLUListElement>(), name = fmtDate(d.date, { weekday: true, year: false }), many = d.chips.length > MOST;
  return (
    <section className="viz-times-day" data-day={d.date} data-today={today ? "" : undefined} data-none={d.count ? undefined : ""} aria-label={name}>
      <div className="viz-times-top"><b>{name}</b><span>{today ? "today, " : ""}{d.count ? d.count.toLocaleString("en-IN") : none}</span></div>
      {d.chips.length > 0 && <ul ref={list} data-scroll={many ? "" : undefined} tabIndex={many ? 0 : undefined} aria-label={many ? `${name}, every one` : undefined}>
        {d.chips.map((c) => (
          <li key={c.id} data-tone={c.tone} data-mine={c.mine ? "" : undefined}>
            <Link to={c.href} title={c.facts.join("\n")}><b>{c.name}</b>{c.time && <span>{c.time}</span>}{c.facts[0] && <small>{c.facts[0]}</small>}</Link>
          </li>))}
      </ul>}
      {d.count > d.chips.length && <p className="viz-times-more">{(d.count - d.chips.length).toLocaleString("en-IN")} smaller in the list</p>}
    </section>
  );
}
