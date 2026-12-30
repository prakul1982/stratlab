import { useMemo, type ReactNode } from "react";
import { fmtDate, money } from "../../lib/format";
import { moneyCompact } from "../../lib/chartFormat";
import { barsOf, breakBy, COLOUR, GROUP, ORDER, topRows, valueOf, type JournalView, type JRow, type JSummary, type JTrade } from "../../lib/journalView";
import { Box, GainBars, IconSquare, type IconName, type Tint } from "../kit/blocks";
import { PairLines } from "../trade/PickBoxes";
import { Pick, RunBars, ViewControls } from "../viz";
import "./journalpicture.css";

const day = (iso: string) => fmtDate(iso.slice(0, 10));
const LISTS: [string, string, IconName, Tint][] = [["instrument", "By company", "building", "blue"], ["weekday", "By the day you bought", "calendar", "purple"], ["hold", "By how long you held", "clock", "orange"]];
const SHORT: Record<string, string> = { m15: "Under 15 min", h1: "15 min to 1 hour", day: "Over an hour", sameday: "Same day" };
/** One line under a breakdown: which part did best, or lost the most. A fact about these trades. */
function listSays(by: string, rows: JRow[]): string {
  const said = rows.filter((r) => r.key !== "Others"), top = [...said].sort((a, b) => b.net - a.net)[0], low = [...said].sort((a, b) => a.net - b.net)[0];
  const name = (r: JRow) => SHORT[r.key] ?? r.label ?? r.key;
  if (said.length < 2) return "";
  return by === "hold" && low.net < 0 ? `${name(low)} lost the most` : top.net > 0 ? `${name(top)} did best` : `${name(low)} lost the most`;
}

/** A figure of this market's money with its sign: "+₹1,240". */
export function signedMoney(v: number | null | undefined, cur: string, dp = 0): string { if (v == null) return "–"; const s = money(v, cur, dp); return v > 0 && /[1-9]/.test(s) ? `+${s}` : s; }

/** The journal's picture: the running result after charges with every trade as a bar under it, the figures, and where the result came from. `ts`: the trades shown,
 * oldest sale first; `s`: their figures; `rows`: the server's breakdowns when they are of exactly these trades; `locked`: what stands in the lists' place when the plan has none. */
export function JournalPicture({ ts, s, cur, view: f, set, rows, locked, foot, onBreak }: { ts: JTrade[]; s: JSummary; cur: string; view: JournalView; set: (p: Partial<JournalView>) => void; rows: Record<string, JRow[]> | null; locked: ReactNode; foot?: ReactNode; /** break the trades' table down the same way, where every line stands */ onBreak: (by: string) => void }) {
  const signed = (v: number | null | undefined) => signedMoney(v, cur), m = (v: number | null | undefined) => money(v, cur);
  const planned = ts.some((t) => t.r != null), measure = f.measure === "r" && !planned ? "" : f.measure, colour = f.group ? "" : f.colour;   // a week or a company holds trades of several kinds: its bar is coloured by its result
  const { bars, left, key } = useMemo(() => barsOf(ts, { order: f.order, measure, colour, group: f.group }), [ts, f.order, measure, colour, f.group]);
  const byId = useMemo(() => new Map(bars.map((b) => [b.id, b])), [bars]);
  const say = (v: number) => (measure === "pct" ? `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(1)}%` : measure === "r" ? `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(1)}R` : signed(v));
  // a journal longer than the list sent: the line starts at what the older trades made, so it still ends at the whole result
  const before = !measure && ts.length < s.n ? s.net - ts.reduce((a, t) => a + t.net, 0) : 0;
  const st = s.streaks, each = f.group === "week" ? "week" : f.group === "month" ? "month" : f.group === "company" ? "company" : "trade";
  const ends = bars.reduce((a, b) => a + b.value, before);
  return (
    <>
    <Box label="Running profit" testId="journal-picture"><div className="jp">
      <section className="jp-sum" aria-label="Figures of these trades" data-testid="j-figures">
        <span className="k-small k-muted">After every charge</span>
        <b className={`jp-big ${s.net > 0 ? "up" : s.net < 0 ? "down" : ""}`}>{signed(s.net)}</b>
        <span className="k-small k-muted">{signed(s.gross)} before {m(s.charges)} of charges{s.charges_pct != null ? ` (${s.charges_pct}%)` : ""}</span>
        <PairLines rows={[["Won", `${s.wins} of ${s.n}${s.win_rate == null ? "" : `, ${s.win_rate}%`}`], ["Average win", <span className={s.avg_win ? "up" : undefined}>{m(s.avg_win)}</span>], ["Average loss", <span className={s.avg_loss ? "down" : undefined}>{m(s.avg_loss == null ? null : Math.abs(s.avg_loss))}</span>],
          [`Won for ${cur === "INR" ? "₹" : "$"}1 lost`, s.profit_factor == null ? (s.wins ? "No losses" : "–") : money(s.profit_factor, cur, 2)], ["Losses in a row", `${st.longest_loss}${st.current.kind === "loss" ? `, now ${st.current.n}` : ""}`],
          ["A trade on average", signed(s.expectancy)], ["Deepest fall", <>{s.max_dd ? m(-s.max_dd) : "none"}{s.max_dd && s.max_dd_pct != null ? `, ${s.max_dd_pct}% of capital` : ""}</>]]} />
      </section>
      <div className="jp-draw">
        <div className="viz-headline"><h2>Running profit</h2>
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
          <span>The line is the sum so far, and each {each} is a bar under it.</span>
          {left > 0 && <> <span>{left} trade{left === 1 ? " has" : "s have"} no planned stop, so {left === 1 ? "it isn't" : "they aren't"} drawn here.</span></>}
          {before !== 0 && <> <span>The line starts at what the {(s.n - ts.length).toLocaleString("en-IN")} older trades made.</span></>} {foot}
        </p>
      </div>
    </div></Box>
    {locked ?? (
      <div className="jp-lists">{LISTS.map(([by, named, icon, tint]) => {
        const all = rows?.[by] ?? breakBy(ts, by), list = by === "instrument" ? topRows(all, 6) : all, name = by === "instrument" && cur === "INR" && ts.some((t) => ["fut", "opt", "com", "cur"].includes(t.segment)) ? "By instrument" : named, says = listSays(by, all);
        return (
          <Box key={by} label={name} title={<><IconSquare icon={icon} tint={tint} size={34} />{name}</>}>
            <GainBars label={`Profit or loss ${name.toLowerCase()}`} testId={`j-by-${by}`} rows={list.map((r) => ({ id: r.key, value: r.net, text: signed(r.net),
              name: <span title={`${r.label ?? r.key}: ${r.n} trade${r.n === 1 ? "" : "s"}, ${r.win_rate}% won, ${signed(r.avg)} on average, ${m(r.charges)} of charges`}>{SHORT[r.key] ?? r.label ?? r.key}</span> }))} />
            <p className="k-note jp-says">{says && <span>{says}</span>}<button type="button" className="link" onClick={() => onBreak(by)}>{by === "instrument" && all.length > list.length ? `All ${all.length}, with trades won` : "Trades won and charges"}</button></p>
          </Box>); })}</div>)}
    </>
  );
}
