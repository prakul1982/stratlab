import { useMemo, type ReactNode } from "react";
import { fall, fmtDate, money, pct } from "../../lib/format";
import { moneyCompact } from "../../lib/chartFormat";
import { USD_INR_FALLBACK } from "../../lib/currency";
import { HELP } from "../../lib/help";
import { averages, COLOUR, deepest, endedBy, ENDED, GROUP, keysOf, MEASURE, moveOf, moveSays, steps, toneOf, valueOf, type OptView, type Step } from "../../lib/optTest";
import { verdictLines } from "../../lib/tradeUi";
import type { OptBtResult, OptBtTrade } from "../../lib/types";
import type { Figure } from "../../lib/viz";
import { Card } from "../kit";
import { Info, VERDICT_FACT } from "../ui";
import { FigureStrip, Pick, RunBars, Scatter, ViewControls } from "../viz";
import { FourChecks } from "./FourChecks";
import "./optpicture.css";

const MONTH = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
/** what one bar stands for, in words */
export const stepName = (x: Step, by: string): string => (by === "month" ? `${MONTH[Number(x.id.slice(5, 7)) - 1]} ${x.id.slice(0, 4)}` : by === "quarter" ? `${x.id.slice(0, 4)}, quarter ${x.id.slice(6)}` : by === "trade" ? `Entered ${fmtDate(x.trades[0].entry_t)}` : `${fmtDate(x.id)} expiry`);
/** a rupee figure's dollars beside it (house rule): a steady working rate, a guide */
export const dollars = (v: number): string => (USD_INR_FALLBACK ? `about ${money(v / USD_INR_FALLBACK, "USD", 0)}` : "");

/** An options test's picture: the running profit with a bar for every expiry under it, six figures, the verdict and the four checks. */
export function OptPicture({ r, view: f, set, foot }: { r: OptBtResult; view: OptView; set: (p: Partial<OptView>) => void; foot?: ReactNode }) {
  const xs = useMemo(() => steps(r, f.group), [r, f.group]), byDay = !f.group || f.group === "trade", from = byDay ? xs.findIndex((x) => x.unseen) : -1;
  const fmt = (v: number) => (f.measure === "pct" ? pct(v, 1) : `${v > 0 ? "+" : ""}${money(v, "INR", 0)}`), st = r.stats, v = r.verdict, head = verdictLines(v.headline, v.verdict);
  const exp = useMemo(() => steps(r), [r]), worst = exp.reduce<Step | null>((a, x) => (!a || x.pnl < a.pnl ? x : a), null), deep = useMemo(() => deepest(r.series.equity), [r]), avg = averages(r.trades);
  const stopped = r.trades.filter((t) => endedBy(t.why) === "stop").length, wins = Math.round(st.win * st.n / 100);
  const figures: Figure[] = [
    { label: "After costs", value: money(st.net, "INR", 0), tone: st.net > 0 ? "up" : st.net < 0 ? "down" : undefined, note: `${pct(st.ret)} of ${money(r.capital, "INR", 0)}, ${dollars(st.net)}` },
    { label: "Made money", value: st.n ? `${st.win.toFixed(0)}%` : "–", note: `${wins} of ${st.n} trade${st.n === 1 ? "" : "s"}${st.open ? `, ${st.open} still open` : ""}` },
    { label: "Average win", value: avg.win == null ? "–" : money(avg.win, "INR", 0), note: avg.loss == null ? "no trade lost" : `average loss ${money(Math.abs(avg.loss), "INR", 0)}` },
    { label: "Worst expiry", value: worst ? money(worst.pnl, "INR", 0) : "–", tone: worst && worst.pnl < 0 ? "down" : undefined, note: worst ? fmtDate(worst.id) : undefined },
    { label: "Deepest fall", value: fall(st.mdd), note: `${money(deep.rs, "INR", 0)} from its high` },
    { label: "Stopped out", value: String(stopped), note: `of ${st.n}` }];
  return (
    <Card className="viz-card viz-hero rp" label="Running profit, and every expiry under it" testId="options-bt-result">
      <section className="viz-part" aria-label="Running profit">
        <div className="viz-headline"><h2>{f.group === "" ? "Running profit, and every expiry under it" : f.group === "trade" ? "Running profit, and every trade under it" : `Running profit, and every ${f.group} under it`}</h2>
          <ViewControls><Pick label="Measure" value={f.measure} fallback="" onChange={(x) => set({ measure: x })} options={MEASURE} testId="obt-measure" />
            <Pick label="Colour by" value={f.colour} fallback="" onChange={(x) => set({ colour: x })} options={COLOUR} testId="obt-colour" />
            <Pick label="A bar for each" value={f.group} fallback="" onChange={(x) => set({ group: x })} options={GROUP} testId="obt-group" /></ViewControls></div>
        {xs.length ? <RunBars bars={xs.map((x) => ({ id: x.id, day: x.day, value: valueOf(x, f.measure, r.capital), tone: toneOf(x, f.colour) }))} fmt={fmt} mark={f.measure === "pct" ? (n) => pct(n, 0) : (n) => moneyCompact(n, "INR")} testId="obt-bars"
          shade={from > 0 ? { from, label: "Kept unseen" } : undefined} label={`Running result over ${xs.length} ${f.group || "expirie"}s, a bar for each`}
          tip={(id, sum) => { const x = xs.find((q) => q.id === id)!; return <><b>{stepName(x, f.group)}</b><span>{f.measure === "gross" ? "Before costs" : "After costs"} <strong>{fmt(valueOf(x, f.measure, r.capital))}</strong></span>
            {x.trades.length > 1 ? <span>Trades <strong>{x.trades.length}</strong></span> : <span>Ended by <strong>{x.ended && ENDED[x.ended]}</strong></span>}{x.move != null && <span>{r.underlying} <strong>{pct(x.move, 1)}</strong></span>}<span>Running <strong>{fmt(sum)}</strong></span></>; }} />
          : <p className="k-note obt-none">No trade was made in this period, so there is nothing to draw. What kept it out is under Every figure.</p>}
        <ul className="viz-keys"><li><i className="s1" />Running result</li>{keysOf(xs, f.colour).map((k) => <li key={k.name}><i className={`${k.tone} rp-round`} />{k.name}</li>)}{from > 0 && <li><i className="obt-t" />Kept unseen</li>}</ul>
        {foot && <p className="k-note rp-foot">{foot}</p>}
      </section>
      <FigureStrip label="Figures of this test" figures={figures} />
      <section className="viz-part obt-says" aria-label="The verdict">
        <div className="k-card-titlerow"><h2 className={`verdict-head ${v.verdict}`} data-testid="options-bt-verdict">{/checks run/.test(head.main) ? VERDICT_FACT[v.verdict] : head.main}</h2><Info label="About the verdict: how it is decided">{HELP.verdict}</Info></div>
        {head.checks && <p className="k-note">{head.checks}</p>}
        <p>{v.summary}</p>
      </section>
      <FourChecks v={v} />
    </Card>
  );
}

/** Each trade by how far the underlying moved while it was held and what it made: whether the wide moves hurt or helped. */
export function MovePicture({ r }: { r: OptBtResult }) {
  const all = r.trades.filter((t) => moveOf(t) != null), says = useMemo(() => moveSays(r.trades, r.underlying), [r]), rs = (v: number) => money(v, "INR", 0);
  const dots = useMemo(() => all.map((t: OptBtTrade) => ({ id: `${t.entry_t}-${t.expiry}`, name: `${fmtDate(t.expiry)} expiry`, x: moveOf(t)!, y: t.pnl, tone: t.pnl > 0 ? "up" : "down",
    facts: [{ k: r.underlying, v: pct(moveOf(t)!, 1) }, { k: "After costs", v: rs(t.pnl) }, { k: "Ended by", v: ENDED[endedBy(t.why)] }] })), [all, r.underlying]);
  return (
    <div className="k-stack k-tight">
      <Scatter dots={dots} names={0} x={{ label: `${r.underlying}'s move while held`, fmt: (v) => `${v > 0 ? "+" : ""}${Number(v.toFixed(1))}%`, zero: true }} y={{ label: "Profit or loss", fmt: (v) => moneyCompact(v, "INR"), zero: true }} label={`${r.underlying}'s move and what each trade made`} testId="obt-moves" />
      <p className="k-note">{says ? `Where ${r.underlying} moved ${says.from.toFixed(1)}% or more, a trade ${says.wide < 0 ? "lost" : "made"} ${rs(Math.abs(says.wide))} on average; the rest ${says.rest < 0 ? "lost" : "made"} ${rs(Math.abs(says.rest))}.` : `Across: how far ${r.underlying} went while the trade was held. Up: what it made.`}
        {all.length < r.trades.length && ` ${all.length} of ${r.trades.length} trades are drawn: the sample holds no closing level for the others.`}</p>
    </div>);
}
