import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { fmtDate, istToday } from "../lib/format";
import { dayTint } from "../lib/dayTint";
import { DATED, dateTint, DateTile, daysTo, IconSquare, inDays, Rows, Tag, type DatedKind, type IconName, type Tint } from "./kit/blocks";
import "./daylist.css";

/* Coming dates a day at a time (the owner's approval, 29 Dec 2026): one date tile, and that day's rows in one outlined box beside it, each with the drawing of its kind. My space,
 * Today's brief and the Calendar use it where a day has many things; a list of one thing a day is the shared DateList. */

const DRAW: Record<DatedKind, IconName> = { result: "doc", tax: "receipt", dividend: "coins", split: "split", ipo: "gift", market: "globe", call: "people", own: "wallet", expiry: "clock", holiday: "calendar" };
export interface DayRow { id: string; date: string; kind: DatedKind; title: ReactNode; line?: ReactNode; /** the whole of a line that is cut */ full?: string; to?: string; tag?: ReactNode; /** tax: said to a screen reader, as its colour says it */ due?: boolean; value?: ReactNode; tint?: Tint; icon?: IconName; testId?: string }

/** One day's things, a row each in one outlined box. `two`: in two columns where there is room (a day of many). */
export function DayRows({ rows, rowId, two, label }: { rows: DayRow[]; rowId?: string; two?: boolean; label?: string }) {
  return (
    <ul className="day-rows" data-two={two && rows.length > 1 ? "" : undefined} aria-label={label}>
      {rows.map((r) => (
        <li key={r.id} data-testid={r.testId ?? rowId} data-kind={r.kind} data-scroll-row="">
          <IconSquare icon={r.icon ?? DRAW[r.kind]} tint={r.tint ?? (r.kind === "tax" ? "orange" : DATED[r.kind])} size={34} />
          <span className="day-words">{r.to ? <Link to={r.to}><b>{r.title}</b></Link> : <b>{r.title}</b>}{r.line && <span title={r.full}>{r.line}</span>}</span>
          {r.value}{r.tag && <Tag tint="blue">{r.tag}</Tag>}{r.due && <span className="sr-only"> · Tax date</span>}
        </li>))}
    </ul>);
}

/** How many days stand in the first of two columns, so that both end as level as they can. */
export function firstColumn(counts: number[]): number {
  const all = counts.reduce((a, b) => a + b, 0); let at = 0, best = 0, off = Infinity;
  counts.forEach((c, i) => { at += c; if (Math.abs(all - 2 * at) < off) { off = Math.abs(all - 2 * at); best = i + 1; } });
  return best;
}

export function DayList({ rows, label, today = istToday(), scroll, testId, rowId, two }: { /** the days in two columns where there is room, read down the first and then the second */ two?: boolean; rows: DayRow[]; label: string; today?: string; /** taller than this scrolls inside */ scroll?: number; testId?: string; rowId?: string }) {
  const days = [...new Set(rows.map((r) => r.date))].sort(), left = two ? firstColumn(days.map((d) => rows.filter((r) => r.date === d).length)) : 0;
  const draw = (list: string[]) => list.map((d) => { const list = rows.filter((r) => r.date === d), n = daysTo(d, today), day = fmtDate(d, { weekday: true, year: false }); return (
        <section key={d} className="day" aria-label={day}>
          <div className="day-at"><DateTile date={d} tint={dayTint(list.map((r) => ({ kind: r.kind, tint: r.due ? "orange" : dateTint(r.kind, d, today) })))} /><span>{n >= 0 && n <= 1 ? inDays(d, today) : new Date(`${d}T12:00:00Z`).toLocaleDateString("en-GB", { weekday: "short", timeZone: "UTC" })}</span></div>
          <DayRows rows={list} rowId={rowId} />
        </section>); });
  return (
    <Rows label={label} scroll={scroll} testId={testId}>
      {left > 0 && left < days.length ? <div className="day-cols"><div>{draw(days.slice(0, left))}</div><div>{draw(days.slice(left))}</div></div> : draw(days)}
    </Rows>);
}
