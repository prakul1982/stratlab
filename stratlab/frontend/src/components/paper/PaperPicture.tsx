import type { ReactNode } from "react";
import { endLabel, fmtDate, fmtDateTime, money, num, pct } from "../../lib/format";
import { moneyCompact } from "../../lib/chartFormat";
import type { Figure } from "../../lib/viz";
import { clockOf, gainText, inWord, KIND, type CurTotals, type Drawing, type PaperRow, type Together } from "../../lib/paperView";
import { Tag } from "../kit/blocks";
import { PairLines } from "../trade/PickBoxes";
import { Lines, type LineOf } from "../viz";

/* The paper trading page's picture (62): all sessions added together, or one of them, against the money started with or the same money held in the shares. */

const day = (d: string) => fmtDate(d, { year: false });
const tone = (n: number | null | undefined) => (n == null || n === 0 ? undefined : n > 0 ? ("up" as const) : ("down" as const));
/** What the day figure is called: "Today" on a trading day, "Last session (Fri 16 Oct)" when today has no session, so a
 * weekend's zero is not read as an empty day (R41A). */
export const dayLabel = (c?: Pick<CurTotals, "session" | "session_pnl"> | null) => (c?.session && c.session_pnl != null ? `Last session (${fmtDate(c.session, { weekday: true, year: false })})` : "Today");

/** LIVE10B-029: the line under Open value: its share of the capital with a decimal under 1% (not "0%" beside ₹4,420), and for sold positions
 * (a minus) what the figure is. */
function openNote(open: number, capital: number, fmt: (v: number) => string): string {
  if (!open) return "No open positions";
  if (!capital) return open < 0 ? "sold positions: what buying them back would cost now" : "";
  const p = Math.abs(open / capital) * 100;
  const share = `${p < 1 ? p.toFixed(1) : Math.round(p)}% of ${fmt(capital)}`;
  return open < 0 ? `${share}: sold positions, what buying them back would cost now` : share;
}

/** The figures under the picture. `c`: the totals of every running session in the currency, for exactly the sessions shown (their worst day and worst fall are read from every
 * point of their history, not from the day closes the picture draws); left out when the filters leave other sessions, whose figures come from the days drawn. */
export function paperFigures(c: CurTotals | null, t: Together, cur: string, drawn: { worst: { date: string; pnl: number } | null; best: { date: string; pnl: number } | null; fall: { date: string; pnl: number; pct: number } | null }, label: string): Figure[] {
  const m = (v: number) => money(v, cur), g = (v: number) => gainText(v, cur), worst = c ? c.worst_day : drawn.worst, best = c ? (c.best_day && c.best_day.pnl > 0 ? c.best_day : null) : drawn.best, today = c ? c.session_pnl ?? c.today : t.today;
  const f = c?.deepest_fall, p = c ? c.max_drawdown_pct : drawn.fall?.pct ?? 0;
  return [
    // a figure in the figure's style, the words beside it (DB-023: "No open positions" in the big type)
    { label: "Open value", value: m(t.open), note: openNote(t.open, t.capital, m) },
    ...(today == null ? [] : [{ label, value: g(today), tone: tone(today), note: t.capital ? pct(today / t.capital * 100, 2) : undefined }]),
    { label: endLabel("Best", "day", best?.pnl, "in a day"), value: best ? g(best.pnl) : "–", tone: tone(best?.pnl), note: best ? day(best.date) : "None yet" },
    { label: endLabel("Worst", "day", worst?.pnl, "in a day"), value: worst ? m(worst.pnl) : "–", tone: tone(worst?.pnl), note: worst ? day(worst.date) : "None yet" },
    // a fall under a tenth of a percent keeps its digits (LIVE10A-013 / LIVE10B-029: "0.0%" beside "−₹392 at the lowest point")
    { label: "Worst fall", value: `${num(p, p && Math.abs(p) < 0.1 ? 2 : 1)}%`,
      note: f ? (f.intraday && (f.held ?? f.day_close === f.pnl)
        // the low held to the close: one figure, not "-3,94,147 ... the day closed at -3,94,147" (R77-007)
        ? `${m(f.pnl)} on ${day(f.date)}${f.at ? `, reached at ${f.at} ${f.zone ?? "IST"}` : ""} and held to the close`
        : f.intraday
        ? `${m(f.pnl)} at the lowest point on ${day(f.date)}${f.at ? ` (${f.at} ${f.zone ?? "IST"})` : ""}, during the day${f.day_close != null ? `; the day closed at ${m(f.day_close)}` : ""}. The chart draws each day's close, so this low is not on it`
        : `${m(f.pnl)} from the high point to the low on ${day(f.date)}`)
        : drawn.fall && !c ? `${m(drawn.fall.pnl)} from the high point to the close on ${day(drawn.fall.date)}` : "from the high point" },
  ];
}

const TONES = ["s1", "s2", "s3", "s4"];
/** The lines: all together against the money started with or the shares held, or each session as its return. */
export function PaperLines({ d, rows, each, vs, cur, base, name }: { d: Drawing; rows: PaperRow[]; each: boolean; vs: string; cur: string; base: number; name: string }) {
  // a line within one day is on its market's clock, as the session's own page is; sessions of several markets share the reader's, named
  const clock = clockOf(rows), tz = clock ?? undefined, m = (v: number) => money(v, cur), show = (t: string) => (d.intraday ? fmtDateTime(t, { tz, year: false, zone: true }) : fmtDate(t));
  if (each) {
    const own = rows.filter((r) => d.each.has(r.id) && r.capital), order = [...own].sort((a, b) => Math.abs((b.pnl ?? 0) / b.capital!) - Math.abs((a.pnl ?? 0) / a.capital!));
    const lines: LineOf[] = own.map((r) => { const k = order.indexOf(r); return { id: r.id, name: r.name, text: k < 4 ? r.name.length > 26 ? `${r.name.slice(0, 25)}…` : r.name : undefined, tone: TONES[k] ?? "muted", values: d.each.get(r.id)!.map((v) => (v == null ? null : (v / r.capital! - 1) * 100)) }; });
    return <Lines days={d.at} dayText={show} tz={tz} lines={lines} base={{ value: 0 }} fmt={(v) => pct(v, 2)} mark={(v) => pct(v, 1)} label={`Each session's return in ${cur}`} testId="paper-lines" />;
  }
  const held = vs === "hold" ? d.held : null;
  return <Lines days={d.at} dayText={show} tz={tz} fmt={m} mark={(v) => moneyCompact(v, cur, 2)} label={name} testId="paper-lines" base={vs === "" || (vs === "hold" && !held) ? { value: base, label: "Started with" } : undefined}
    lines={[...(held ? [{ id: "hold", name: "Held in the shares", text: "Held in the shares", values: held, tone: "muted" }] : []), { id: "all", name, text: held ? "Paper trading" : undefined, values: d.total, tone: "s1" }]}
    facts={(i) => <span>Since the start <strong>{gainText(d.total[i] - base, cur)}</strong></span>} />;
}

/** The side of the picture: the value now, what it gained, and what stands behind it. */
export function PaperSide({ title, t, cur, children }: { title: ReactNode; t: Together; cur: string; children?: ReactNode }) {
  const m = (v: number) => money(v, cur), rows: [string, ReactNode][] = [["Started with", m(t.capital)], ["Holding now", t.n === 1 ? (t.holding ? "Yes" : "No") : `${t.holding} of ${t.n}`], ["Closed trades", t.trades ? `${t.trades.toLocaleString("en-IN")}, and ${t.wins} made money` : "0"], ["Charges so far", t.charges == null ? "–" : m(t.charges)]];
  return (
    <div className="pp-side">
      <div><p className="pp-k">{title}</p><p className="pp-big" data-testid="paper-value">{m(t.equity)}</p>
        <p className="pp-ch" data-testid="paper-gain"><Tag tint={t.pnl > 0 ? "green" : t.pnl < 0 ? "red" : "grey"}>{gainText(t.pnl, cur)}{t.capital ? ` (${pct(t.pnl / t.capital * 100, 2)})` : ""}</Tag></p></div>
      <PairLines rows={rows} />
      {children}
    </div>);
}
export const kindName = (k: string) => KIND[k] ?? k;
export const several = (n: number, one: string) => `${inWord(n)} ${one}${n === 1 ? "" : "s"}`;
