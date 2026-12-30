import type { ReactNode } from "react";
import { istToday, minusNode } from "../../../lib/format";
import { DATED, type DatedKind } from "./colours";
import type { Tint } from "./icons";
import { BoxRow, Rows } from "./parts";
import { byGroup, daysTo, inDays } from "./sums";

const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
/** A day as a small tile, the month over the day. */
export function DateTile({ date, tint = "grey", size, year }: { /** a plain date: 2026-10-28 */ date: string; tint?: Tint; size?: "small"; /** the year under it, for a day long gone */ year?: boolean }) {
  return <time className="kb-date" dateTime={date.slice(0, 10)} data-tint={tint} data-size={size}><span>{MON[+date.slice(5, 7) - 1]}</span><b>{+date.slice(8, 10)}</b>{year && <span>{date.slice(0, 4)}</span>}</time>;
}

export interface DatedRow { id: string; date: string; kind: DatedKind; title: ReactNode; line?: ReactNode; tags?: ReactNode; amount?: ReactNode; /** the whole detail, opened in place */ detail?: ReactNode; to?: string; onOpen?: () => void; open?: boolean; actions?: ReactNode; testId?: string }
/** A tile's colour: orange inside a week, else its kind's own (the kind is always said in words too). */
export const dateTint = (kind: DatedKind, date: string, today: string): Tint => { const n = daysTo(date, today); return n >= 0 && n <= 7 && (kind === "tax" || kind === "own" || kind === "result" || kind === "dividend" || kind === "ipo") ? "orange" : DATED[kind]; };

/** Every list of coming dates on the site (the owner, 29 Dec: "what you did for calendar you have to do that everywhere"): under This week, Next week and then the month, a row
 * each with its date tile, what it is, its amount, and today, tomorrow or in how many days. */
export function DateList({ rows, label, today = istToday(), scroll, empty, testId, flat, newest }: { rows: DatedRow[]; label: string; today?: string; /** taller than this scrolls inside the card */ scroll?: number; empty?: ReactNode; testId?: string; /** no group names (a list of one company's dates) */ flat?: boolean; /** days gone by: the newest first */ newest?: boolean }) {
  if (!rows.length) return empty ? <>{empty}</> : null;
  const groups = byGroup(rows, today, newest);
  return (
    <Rows label={label} scroll={scroll} testId={testId ?? "date-list"}>
      {groups.map((g) => (
        <section key={g.name} className="kb-group" aria-label={g.name}>{!flat && <h3>{g.name}</h3>}
          <ul>{g.rows.map((r) => (
            <li key={r.id}><BoxRow lead={<DateTile date={r.date} tint={dateTint(r.kind, r.date, today)} />} name={r.title} tags={r.tags} value={minusNode(r.amount)} under={inDays(r.date, today)} to={r.to} onOpen={r.onOpen} open={r.open} actions={r.actions} below={r.open ? r.detail : undefined} testId={r.testId}>{r.line}</BoxRow></li>))}</ul>
        </section>))}
    </Rows>);
}

export interface Filing { id: string; date: string; who?: ReactNode; to?: string; kind: string; tint?: Tint; title: ReactNode; href?: string; onOpen?: () => void; actions?: ReactNode }
/** A company's filing as a row: its day, the company, what kind it is, its title, Open. */
export function FilingRow({ f }: { f: Filing }) {
  return (
    <BoxRow lead={<DateTile date={f.date} tint={f.tint ?? "grey"} />} name={f.who ?? f.title} to={f.to} tags={<span className="kb-tag" data-tint={f.tint ?? "grey"}>{f.kind}</span>}
      actions={<>{f.actions}{f.onOpen ? <button type="button" className="btn quiet sm" onClick={f.onOpen}>Open</button> : f.href && <a className="btn quiet sm" href={f.href} target="_blank" rel="noopener noreferrer">Open</a>}</>}>{f.who ? f.title : undefined}</BoxRow>);
}
