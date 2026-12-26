import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { fmtDate } from "../../lib/format";
import type { SpreadTone } from "./Spread";
import "./dayTimes.css";

export interface TimeChip { id: string; band: string; name: string; /** its time, at the right */ time?: string | null; tone: SpreadTone; href: string; /** a line each, for the pointer; a phone shows the first under the name */ facts: string[]; mine?: boolean }
export interface TimeDay { date: string; count: number; chips: TimeChip[] }

/** Days across, the time of day down, a chip a company (web246, Earnings calls): what clashes stands together. The rows are the hours someone calls in; many days scroll
 * sideways with the hours held at the left. On a phone the days stand one under the other, each in order of time. */
export function DayTimes({ days, bands, today, label, none = "None", testId = "day-times" }: { days: TimeDay[]; bands: { id: string; name: string }[]; today: string; label: string; none?: ReactNode; testId?: string }) {
  return (
    <div className="viz-times" data-testid={testId} style={{ ["--rows" as string]: bands.length, ["--days" as string]: days.length }} tabIndex={0} role="group" aria-label={label}>
      <div className="viz-times-in">
        <div className="viz-times-hours" aria-hidden="true"><span />{bands.map((b) => <span key={b.id}>{b.name}</span>)}</div>
        {days.map((d) => (
          <section key={d.date} className="viz-times-day" data-day={d.date} data-today={d.date === today ? "" : undefined} data-none={d.count ? undefined : ""} aria-label={fmtDate(d.date, { weekday: true, year: false })}>
            <div className="viz-times-top"><b>{fmtDate(d.date, { weekday: true, year: false })}</b> <span>{d.count ? d.count.toLocaleString("en-IN") : none}{d.date === today ? ", today" : ""}</span></div>
            {bands.map((b) => {
              const here = d.chips.filter((c) => c.band === b.id);
              return (
                <ul key={b.id} data-band={b.name} data-empty={here.length ? undefined : ""} aria-label={here.length ? b.name : undefined}>
                  {here.map((c) => (
                    <li key={c.id} data-tone={c.tone} data-mine={c.mine ? "" : undefined}>
                      <Link to={c.href} title={c.facts.join("\n")}><b>{c.name}</b>{c.time && <span>{c.time}</span>}{c.facts[0] && <small>{c.facts[0]}</small>}</Link>
                    </li>))}
                </ul>);
            })}
            {d.count > d.chips.length && <p className="viz-times-more">{(d.count - d.chips.length).toLocaleString("en-IN")} smaller in the list</p>}
          </section>))}
      </div>
    </div>
  );
}
