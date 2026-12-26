import { useMemo, type ReactNode } from "react";
import { fall, fmtDate, money, monthYear, num, pct } from "../../lib/format";
import { moneyCompact } from "../../lib/chartFormat";
import { dotsNear, hasCosts, keepSteps, MARKS, runDots, runLines, SHOW, type RunView } from "../../lib/runView";
import { holdFall, runDays, SHARPE_MIN_DAYS } from "../../lib/tradeUi";
import type { Costs, Experiment } from "../../lib/types";
import type { Figure } from "../../lib/viz";
import { Card } from "../kit";
import { FigureStrip, Lines, Pick, ViewControls } from "../viz";
import { FourChecks } from "./FourChecks";
import "./runpicture.css";

const day = (iso: string) => fmtDate(iso.slice(0, 10));

const bar = (left: number, width: number) => ({ left: `${left}%`, width: `${Math.max(0.6, width)}%` });

/** What is left of the profit, a step at a time: before costs, less the charges, less the tax, what is kept. */
export function KeepSteps({ c, cur, note }: { c: Costs; cur: string; note?: ReactNode }) {
  const steps = keepSteps(c), lo = Math.min(0, ...steps.flatMap((s) => [s.from, s.to])), hi = Math.max(0, ...steps.flatMap((s) => [s.from, s.to])), x = (v: number) => (hi === lo ? 0 : (v - lo) / (hi - lo) * 100);
  return (
    <section className="viz-part" aria-label="What you would keep">
      <div className="viz-headline"><h2>What you would keep</h2><span className="k-note">{note}</span></div>
      <ul className="rp-steps" data-testid="keep-steps">{steps.map((s) => (
        <li key={s.id} data-kind={s.kind}><span>{s.name}</span><i aria-hidden="true"><em className={s.kind === "less" ? "down" : s.id === "kept" ? (s.value < 0 ? "down" : "up") : "ink"} style={bar(x(Math.min(s.from, s.to)), Math.abs(x(s.to) - x(s.from)))} /></i><b>{money(s.value, cur)}</b></li>))}</ul>
    </section>);
}
/** Each cost on one scale, the largest first. */
export function CostBars({ c, cur }: { c: Costs; cur: string }) {
  const rows = [...c.items].filter((x) => x.amount > 0).sort((a, b) => b.amount - a.amount), top = rows[0]?.amount ?? 1;
  return (
    <section className="viz-part" aria-label="Where the costs went">
      <div className="viz-headline"><h2>Where the costs went</h2><span className="k-note">{money(c.total, cur)}</span></div>
      {rows.length ? <ul className="rp-steps" data-testid="cost-bars">{rows.map((r) => <li key={r.label}><span>{r.label}</span><i aria-hidden="true"><em className="down" style={bar(0, r.amount / top * 100)} /></i><b>{money(r.amount, cur)}</b></li>)}</ul> : <p className="k-note">No costs were taken out of this run.</p>}
    </section>);
}

/** A backtest's picture: the rule's line against buying and holding with every closed trade on it and the part it had not seen on a tint, six figures, the four checks, and what is kept after costs and tax. */
export function RunPicture({ e, cur, view: f, set, foot }: { e: Experiment; cur: string; view: RunView; set: (p: Partial<RunView>) => void; foot?: ReactNode }) {
  const cap = e.strategy.risk.capital, st = e.stats, like = !!e.series.buy_hold_matched, vs = !like && (f.vs === "like" || f.vs === "both") ? "" : f.vs, gross = f.cost === "out" && hasCosts(e);
  const lines = useMemo(() => runLines(e, { ...f, vs }, cap), [e, f, vs, cap]);
  const dots = useMemo(() => runDots(e, f.marks), [e, f.marks]);
  const percent = f.show === "fall" || f.scale === "pct", fmt = (v: number) => (percent ? pct(v, 1) : money(v, cur, 0)), hf = holdFall(e), short = runDays(e) < SHARPE_MIN_DAYS, one = cur === "INR" ? "rupee" : cur === "USD" ? "dollar" : "unit";
  const unseen = e.verdict.checks.find((c) => c.id === "unseen")?.data, wins = Math.round(st.win * st.n / 100), ret = gross ? e.costs.gross_pnl / cap * 100 : st.ret;
  const figures: Figure[] = [
    { label: gross ? "The rule, before costs" : "The rule", value: pct(ret), tone: ret > 0 ? "up" : ret < 0 ? "down" : undefined, note: gross ? `${pct(st.ret)} after them` : st.cagr == null ? "after costs" : `${pct(st.cagr)} a year` },
    { label: "Buy and hold", value: pct(st.buy_hold_ret), note: `${monthYear(e.range.from.slice(0, 10))} to ${monthYear(e.range.to.slice(0, 10))}` },
    { label: "Won", value: st.n ? `${st.win.toFixed(0)}%` : "–", note: st.n ? `${wins} of ${st.n} trade${st.n === 1 ? "" : "s"}` : "no trade closed" },
    { label: "Worst fall", value: fall(st.mdd), note: hf ? `holding fell ${fall(hf.v)}` : "from its high" },
    { label: `Won for each ${one} lost`, value: !st.n ? "–" : st.pf == null ? "No losses" : st.pf > 100 ? "Over 100" : money(st.pf, cur, 2), note: "profit factor" },
    { label: "Reward for the swings", value: short ? "–" : num(st.sharpe, 2), note: short ? "too short a test" : "Sharpe ratio" }];
  return (
    <Card className="viz-card viz-hero rp" label="The rule against buying and holding" testId="run-picture">
      <section className="viz-part" aria-label="Account value">
        <div className="viz-headline"><h2>The rule against buying and holding</h2>
          <ViewControls>
            <Pick label="Show" value={f.show} fallback="" onChange={(x) => set({ show: x })} options={SHOW} testId="run-show" />
            <Pick label="Trades" value={f.marks} fallback="" onChange={(x) => set({ marks: x })} options={MARKS} disabled={!e.trades.length} testId="run-marks" />
            <Pick label="Scale" value={f.show === "fall" ? "pct" : f.scale} fallback="" onChange={(x) => set({ scale: x })} options={[{ value: "", label: cur === "INR" ? "Rupees" : cur === "USD" ? "Dollars" : "Money" }, { value: "pct", label: "Percent" }]} disabled={f.show === "fall"} testId="run-scale" />
            <Pick label="Compare with" value={vs} fallback="" onChange={(x) => set({ vs: x })} options={[{ value: "", label: "Buy and hold" }, ...(like ? [{ value: "like", label: "Buy and hold, same capital in use" }, { value: "both", label: "Both" }] : []), { value: "none", label: "Nothing" }]} testId="run-vs" />
          </ViewControls></div>
        <Lines days={e.series.t} lines={lines} fmt={fmt} mark={percent ? (v) => pct(v, 0) : (v) => moneyCompact(v, cur)} zero={percent} testId="run-lines" base={f.show === "fall" ? undefined : { value: percent ? 0 : cap }} dayText={day}
          shade={e.series.split != null ? { from: e.series.split, label: "Kept unseen while the rule was built", short: "Unseen" } : undefined} dots={{ line: "rule", at: dots }}
          facts={(i) => { const d = dotsNear(dots, i, e.series.t.length); return d && d.trades.slice(0, 3).map((t, k) => <span key={k}>{t.symbol && e.group ? `${t.symbol}: sold` : "Sold"} {day(t.exit_t!)} <strong>{money(t.pnl, cur, 0)}</strong></span>); }}
          label={`${f.show === "fall" ? "Fall from its high" : "Account value"}, the rule and what it is held against`} />
        <ul className="viz-keys"><li><i className="s1" />The rule</li>{vs !== "none" && vs !== "like" && <li><i className="muted" />Buy and hold</li>}{(vs === "like" || vs === "both") && <li><i className={vs === "both" ? "s4" : "muted"} />Same capital in use</li>}
          {dots.length > 0 && <>{f.marks !== "lost" && <li><i className="up rp-round" />Trade closed at a profit</li>}{f.marks !== "won" && <li><i className="down rp-round" />At a loss</li>}</>}</ul>
        <p className="k-note rp-foot"><span>Started with {money(cap, cur)}.</span>{unseen && <> <span>The part it was built on made {pct(unseen.built_ret)}, the unseen part {pct(unseen.unseen_ret)} of the start.</span></>} {foot}</p>
      </section>
      <FigureStrip label="Figures of this run" figures={figures} />
      <FourChecks v={e.verdict} trades={e.trades_trimmed || e.trades_omitted ? undefined : e.trades} />
      <div className="viz-sides even"><KeepSteps c={e.costs} cur={cur} note={`On ${money(cap, cur)}`} /><CostBars c={e.costs} cur={cur} /></div>
    </Card>
  );
}
