import type { CSSProperties } from "react";
import { endLabel, fmtDate, pct } from "../../lib/format";
import { briefDays, briefWeeks } from "../../lib/briefCal";
import { briefDay, type IssueRow, type NewsTab } from "../../lib/news";
import { FigureTiles } from "../kit/blocks";
import { useScrolls } from "../kit/blocks/parts";

/* The briefs before this one, a week to a row (the approved picture 25): a tile a day tinted by how far its lead index moved, the whole week's own brief at the end. A day without
 * one says why: to come, the market was closed (only when the exchange's own calendar says so), or no brief. */

// how strong a tile's tint is: the size of the move is the data itself
const tint = (move: number) => ({ "--k": `${Math.round(18 + Math.min(1, Math.abs(move) / 2) * 46)}%` }) as CSSProperties;
const short = (d: string) => fmtDate(d, { year: false });
const LEAD = { IN: "NIFTY 50", US: "S&P 500", mine: null } as const;
const WHY = { come: "to come", closed: "market closed", none: "no brief" };

function Tile({ r, on, date, faded, onPick }: { r: IssueRow; on: boolean; date: string; faded: boolean; onPick: () => void }) {
  const m = r.move, words = <><span className="brief-cal-d">{date}</span><b>{m == null ? (r.weekly ? "The week" : "Brief") : pct(m, 2)}</b></>;
  if (faded) return <span className="brief-cal-t" data-faded="" aria-hidden="true">{words}</span>;
  return (
    <button type="button" className="brief-cal-t" aria-current={on ? "true" : undefined} aria-label={`${briefDay(r)}, ${m == null ? "" : `${pct(m, 2)}, `}${r.subject}`} data-tone={m == null || !m ? undefined : m > 0 ? "up" : "down"} style={m ? tint(m) : undefined}
      title={[r.subject, r.preview].filter(Boolean).join(". ")} onClick={onPick}>{words}</button>);
}

export function PastBriefs({ rows, past, tab, shown, today, holidays, onPick }: { rows: IssueRow[]; /** the ones the filters leave */ past: IssueRow[]; tab: NewsTab; shown: string | null; today: string; holidays: string[]; onPick: (id: string) => void }) {
  const all = past.length === rows.length, weeks = briefWeeks(rows, today, holidays, all ? undefined : new Set(past.map((r) => r.id))), days = briefDays(past), lead = LEAD[tab], scroll = useScrolls<HTMLDivElement>();
  const weekly = rows.some((r) => r.weekly) || weeks.some((w) => w.week.length > 0), tile = (r: IssueRow, date: string, faded: Set<string>) => <Tile key={r.id} r={r} date={date} on={r.id === shown} faded={faded.has(r.id)} onPick={() => onPick(r.id)} />;
  return (
    <>
      {lead && days && <FigureTiles label={`${lead} on the days kept here`} cols={3} testId="news-past-sum" tiles={[
        { label: `${lead} rose on`, icon: "calendar", tint: "blue", value: `${days.rose} of ${days.of} days`, note: all ? "of the daily briefs kept here" : "of the daily briefs left by the filters" },
        { label: endLabel("Best", "day", days.best.move, "in a day", "move"), icon: "bars", tint: "green", value: pct(days.best.move, 2), tone: days.best.move! > 0 ? "up" : undefined, note: briefDay(days.best) },
        { label: endLabel("Worst", "day", days.worst.move, "in a day", "move"), icon: "line", tint: "red", value: pct(days.worst.move, 2), tone: days.worst.move! < 0 ? "down" : undefined, note: briefDay(days.worst) }]} />}
      <div className="brief-cal" ref={scroll} tabIndex={0} role="group" aria-label="Past briefs by week, newest first" data-testid="news-past" data-week={weekly ? "" : undefined}>
        <div className="brief-cal-head" aria-hidden="true"><span />{["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"].map((d) => <span key={d}><i>{d.slice(0, 3)}</i><s>{d.slice(3)}</s></span>)}{weekly && <span className="brief-cal-w">The whole week</span>}</div>
        {weeks.map((w) => (
          <div key={w.monday} className="brief-cal-row" role="group" aria-label={`The week of ${short(w.monday)}`}>
            <span className="brief-cal-m">{w.month}</span>
            {w.days.map((d) => (d.row ? tile(d.row, short(d.day), w.faded)
              : <span key={d.day} className="brief-cal-t" data-none=""><span className="brief-cal-d">{short(d.day)}</span><em>{WHY[d.why!]}</em></span>))}
            {weekly && <div className="brief-cal-w">{w.week.length ? w.week.map((r) => tile(r, r.weekly ? `${short(w.monday)} to ${short(r.close_day || r.day)}` : fmtDate(r.day, { weekday: true, year: false }), w.faded))
              : <span className="brief-cal-t" data-none=""><span className="brief-cal-d">{short(w.monday)} to {short(w.days[4].day)}</span><em>{w.open ? "comes at the weekend" : "no weekly brief"}</em></span>}</div>}
          </div>))}
      </div>
      <p className="k-note brief-cal-key">{lead && <span className="brief-cal-legend" aria-hidden="true">{lead} fell<i data-tone="down" style={tint(2)} /><i data-tone="down" style={tint(1)} /><i data-tone="down" style={tint(0.2)} /><i data-tone="up" style={tint(0.2)} /><i data-tone="up" style={tint(1)} /><i data-tone="up" style={tint(2)} />rose</span>}
        <span>Press a day to open its brief.{weeks.length > 6 ? " Older weeks: scroll here." : ""}</span></p>
    </>);
}
