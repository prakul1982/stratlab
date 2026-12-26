import { useMemo, type ReactNode } from "react";
import { fmtDate, money } from "../../lib/format";
import { moneyCompact } from "../../lib/chartFormat";
import { barsOf, breakBy, COLOUR, GROUP, ORDER, topRows, valueOf, type JournalView, type JRow, type JSummary, type JTrade } from "../../lib/journalView";
import { Card } from "../kit";
import { AxisBars, FigureStrip, Pick, RunBars, ViewControls } from "../viz";
import "./journalpicture.css";

const day = (iso: string) => fmtDate(iso.slice(0, 10));
const LISTS: [string, string][] = [["instrument", "By company"], ["weekday", "By weekday bought"], ["hold", "By days held"]];

/** A figure of this market's money with its sign: "+₹1,240". */
export function signedMoney(v: number | null | undefined, cur: string, dp = 0): string { if (v == null) return "–"; const s = money(v, cur, dp); return v > 0 && /[1-9]/.test(s) ? `+${s}` : s; }

/** The journal's picture: the running result after charges with every trade as a bar under it, the figures, and where the result came from. `ts`: the trades shown,
 * oldest sale first; `s`: their figures; `rows`: the server's breakdowns when they are of exactly these trades; `locked`: what stands in the lists' place when the plan has none. */
export function JournalPicture({ ts, s, cur, view: f, set, rows, locked, foot }: { ts: JTrade[]; s: JSummary; cur: string; view: JournalView; set: (p: Partial<JournalView>) => void; rows: Record<string, JRow[]> | null; locked: ReactNode; foot?: ReactNode }) {
  const signed = (v: number | null | undefined) => signedMoney(v, cur), m = (v: number | null | undefined) => money(v, cur);
  const planned = ts.some((t) => t.r != null), measure = f.measure === "r" && !planned ? "" : f.measure, colour = f.group ? "" : f.colour;   // a week or a company holds trades of several kinds: its bar is coloured by its result
  const { bars, left, key } = useMemo(() => barsOf(ts, { order: f.order, measure, colour, group: f.group }), [ts, f.order, measure, colour, f.group]);
  const byId = useMemo(() => new Map(bars.map((b) => [b.id, b])), [bars]);
  const say = (v: number) => (measure === "pct" ? `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(1)}%` : measure === "r" ? `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(1)}R` : signed(v));
  // a journal longer than the list sent: the line starts at what the older trades made, so it still ends at the whole result
  const before = !measure && ts.length < s.n ? s.net - ts.reduce((a, t) => a + t.net, 0) : 0;
  const money1 = cur === "INR" ? "rupee" : "dollar", st = s.streaks, each = f.group === "week" ? "week" : f.group === "month" ? "month" : f.group === "company" ? "company" : "trade";
  const ends = bars.reduce((a, b) => a + b.value, before);
  return (
    <Card className="viz-card viz-hero jp" label="Running profit" testId="journal-picture">
      <div className="viz-part">
        <div className="viz-headline"><h2>Running profit, and every {each} under it</h2>
          <ViewControls>
            <Pick label="Order" value={f.order} fallback="" onChange={(x) => set({ order: x })} options={ORDER} />
            <Pick label="Measure" value={measure} fallback="" onChange={(x) => set({ measure: x })} options={[{ value: "", label: cur === "INR" ? "Rupees" : "Dollars" }, { value: "pct", label: "Percent of the cost" }, ...(planned ? [{ value: "r", label: "Against the risk" }] : [])]} />
            <Pick label="Colour by" value={colour} fallback="" onChange={(x) => set({ colour: x })} options={COLOUR} disabled={!!f.group} />
            <Pick label="Group by" value={f.group} fallback="" onChange={(x) => set({ group: x })} options={GROUP} />
          </ViewControls></div>
        {bars.length > 0 && <RunBars bars={bars} before={before} dated={f.order !== "size" && f.group !== "company"} fmt={say} mark={measure ? (v) => (measure === "pct" ? `${v}%` : `${v}R`) : (v) => moneyCompact(v, cur)} testId="journal-curve"
          label={`Running P&L after charges over ${s.n} trades, ending at ${say(ends)}`}
          tip={(id, sum) => { const b = byId.get(id)!, t = b.ts[0]; return b.ts.length > 1 || f.group
            ? <><b>{f.group === "week" ? `Week of ${day(id)}` : f.group === "month" ? new Date(`${id}-01T00:00:00Z`).toLocaleString("en-GB", { month: "long", year: "numeric", timeZone: "UTC" }) : id}</b><span>{b.ts.length} trade{b.ts.length === 1 ? "" : "s"} <strong>{say(b.value)}</strong></span><span>Running <strong>{say(sum)}</strong></span></>
            : <><b>{t.symbol}</b><span>{day(t.entry_t)} to {day(t.exit_t)}</span><span>{t.net >= 0 ? "Made" : "Lost"} <strong>{say(valueOf(t, measure) ?? 0)}</strong></span><span>Running <strong>{say(sum)}</strong></span></>; }} />}
        {key.length > 0 && <ul className="viz-keys">{key.map((k) => <li key={k.text}><i className={k.tone} />{k.text}</li>)}</ul>}
        <p className="k-note jp-foot">
          <span>Deepest fall {s.max_dd ? m(-s.max_dd) : "none"}{s.max_dd && s.max_dd_pct != null ? ` (${s.max_dd_pct}% of capital)` : ""}.</span> <span>A trade made {signed(s.expectancy)} on average.</span>
          {left > 0 && <> <span>{left} trade{left === 1 ? " has" : "s have"} no planned stop, so {left === 1 ? "it isn't" : "they aren't"} drawn here.</span></>}
          {before !== 0 && <> <span>The line starts at what the {(s.n - ts.length).toLocaleString("en-IN")} older trades made.</span></>} {foot}
        </p>
      </div>
      <FigureStrip label="Figures of these trades" figures={[
        { label: "After charges", value: signed(s.net), tone: s.net > 0 ? "up" : s.net < 0 ? "down" : undefined, note: `${signed(s.gross)} before charges` },
        { label: "Won", value: s.win_rate == null ? "–" : `${s.win_rate}%`, note: `${s.wins} of ${s.n}` },
        { label: "Average win", value: m(s.avg_win), note: `average loss ${m(s.avg_loss == null ? null : Math.abs(s.avg_loss))}` },
        { label: "Losses in a row", value: String(st.longest_loss), note: st.current.kind === "loss" ? `now ${st.current.n}` : "the longest run" },
        { label: `Won for each ${money1} lost`, value: s.profit_factor == null ? (s.wins ? "No losses" : "–") : money(s.profit_factor, cur, 2), note: "profit factor" },
        { label: "Charges", value: m(s.charges), note: s.charges_pct != null ? `${s.charges_pct}% of the profit before them` : "all of them" }]} />
      {locked ? <div className="viz-part">{locked}</div> : (
        <div className="jp-lists">{LISTS.map(([by, name]) => { const list = by === "instrument" ? topRows(rows?.[by] ?? breakBy(ts, by)) : rows?.[by] ?? breakBy(ts, by); const at = new Map(list.map((r) => [r.key, r])); return (
          <div className="viz-part" key={by}><div className="viz-headline"><h3>{by === "instrument" && cur === "INR" && ts.some((t) => ["fut", "opt", "com", "cur"].includes(t.segment)) ? "By instrument" : name}</h3><span className="k-note">Profit or loss</span></div>
            <AxisBars label={`Profit or loss ${name.toLowerCase()}`} testId={`j-by-${by}`} rows={list.map((r) => ({ id: r.key, name: r.label ?? r.key, value: r.net, text: signed(r.net) }))}
              tip={(id) => { const r = at.get(id)!; return <><b>{r.label ?? r.key}</b><span>{r.n} trade{r.n === 1 ? "" : "s"}, {r.win_rate}% won</span><span>Average {signed(r.avg)}</span><span>Charges {m(r.charges)}</span></>; }} /></div>); })}</div>)}
    </Card>
  );
}
