import type { ReactNode } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { fmtDate, money, monthYear, num, pct, TF_NAME } from "../lib/format";
import { changes, apart as differ, BOLD_NOTE, compareLine, longestWait, onDates } from "../lib/compare";
import { runLabel } from "../lib/runView";
import type { Experiment } from "../lib/types";
import { XYChart } from "../components/Charts";
import { pctTick } from "../lib/chartFormat";
import { VERDICT_NAME, VerdictBadge } from "../components/ui";
import { badgeLabel, checksCell, holdFall, runDays, SHARPE_MIN_DAYS } from "../lib/tradeUi";
import { compareGap, isLegacyEmptied, legacyNote, splitLegacy } from "../lib/legacyRun";
import { Card, CsvButton, DataTable, EmptyState, Notice, PageHeader, Signed, Skeleton, type Column } from "../components/kit";
import { Box, BoxRow, FigureTiles, Rows } from "../components/kit/blocks";
import { TradeBoxes } from "../components/trade/TradeBoxes";
import { BehindPart } from "../components/viz";
import { NotebookProblem, useNotebook } from "./NotebookPage";
import { DemergerNote } from "../components/DemergerNote";
import "./trade/trade.css";
import "./compareTests.css";

type Line = { label: string; a: string; b: string; winA: boolean; winB: boolean; va: number | null; vb: number | null };

/* /n/:id/compare (the overhaul, picture 108): two tests of one notebook side by side: which two, the return of each against holding, what moved between them in eight figures, and
 * the notebook's other tests to compare with. What each test found and every number are boxes under them. */
export function CompareExperiments() {
  const { id } = useParams();
  const [params] = useSearchParams();
  const nav = useNavigate();
  const { nb, problem, reload } = useNotebook(id, "Compare runs");
  if (!nb && problem) return <NotebookProblem problem={problem} retry={reload} />;
  if (!nb) return <div className="k-page"><PageHeader eyebrow="Trade · Strategies" title="Compare two tests" /><Card><Skeleton label="Opening the notebook" /></Card></div>;
  // a run whose figures contradict each other is never charted or compared: it is listed with the reason (R38-001)
  const { shown: exps, legacy } = splitLegacy(nb.experiments);
  const va = Number(params.get("a")), vb = Number(params.get("b"));
  const a = exps.find((e) => e.v === va) ?? exps[exps.length - 2], b = exps.find((e) => e.v === vb) ?? exps[exps.length - 1];
  const to = (e: Experiment) => `/n/${nb.id}/e/${e.v}`, nameOf = (e: Experiment) => `Test ${e.v}${e.label && runLabel(e.label) !== `Test ${e.v}` ? `: ${runLabel(e.label)}` : ""}`, pair = (x: Experiment, y: Experiment) => { const [p, q] = x.v < y.v ? [x, y] : [y, x]; nav(`?a=${p.v}&b=${q.v}`); window.scrollTo({ top: 0 }); };
  // the notebook's other tests, each to put beside one of the two; a run whose figures contradict each other says why it can't be
  const rest = nb.experiments.filter((e) => e !== a && e !== b).sort((x, y) => y.v - x.v);
  const notShown = rest.length > 0 && (
    <Box title="Runs not compared" note={`${rest.length} more in this notebook`} testId="not-compared"><Rows label="Runs not compared" scroll={520}>
      {rest.map((e) => (isLegacyEmptied(e) ? <BoxRow key={e.v} icon="warn" tint="orange" name={<Link className="link" to={to(e)}>{nameOf(e)}</Link>}>{legacyNote(e)}</BoxRow>
        : <BoxRow key={e.v} icon="list" tint="grey" name={<Link className="link" to={to(e)}>{nameOf(e)}</Link>} actions={a && b && a !== b ? [a, b].map((x) => <button key={x.v} type="button" className="btn outline sm" onClick={() => pair(x, e)}>Compare with test {x.v}</button>) : undefined}>
          {pct(e.stats.ret)}, {checksCell(e.verdict.passed, e.verdict.total)} checks passed</BoxRow>))}
    </Rows></Box>
  );
  if (!a || !b) return (
    <div className="k-page">
      <PageHeader eyebrow="Trade · Strategies" title="Compare two tests" lede={<Link to={`/n/${nb.id}`} className="link">← {nb.name}</Link>} />
      <EmptyState title="Nothing to compare yet" action={{ label: exps.length ? "Change the rules and run again" : "Run the first test", to: `/n/${nb.id}` }}>
        {compareGap(exps.length, legacy.length)}
      </EmptyState>
      {notShown}
    </div>
  );
  const pick = (k: "a" | "b", v: number) => { const p = new URLSearchParams(params); p.set(k, String(v)); nav(`?${p}`, { replace: true }); };
  const opts = exps.map((e) => ({ value: e.v, label: nameOf(e) }));
  const back = <>Two tests of <Link to={`/n/${nb.id}`} className="link">{nb.name}</Link>, side by side</>;
  const years = (e: Experiment) => `${e.instrument?.symbol ?? "uploaded data"}, ${(TF_NAME[e.strategy.tf] ?? e.strategy.tf).toLowerCase()}, ${monthYear(e.range.from.slice(0, 10))} to ${monthYear(e.range.to.slice(0, 10))}`;
  // the run's whole name on its box, and the list of them all under "Change"
  const side = (k: "a" | "b", label: string, e: Experiment, more?: ReactNode) => (
    <BoxRow lead={<i className="cmp-bar" data-side={k} aria-hidden="true" />} name={<><small>{label}</small><Link className="link" to={to(e)}>{nameOf(e)}</Link></>} below={more || undefined}
      actions={<label className="btn outline sm cmp-change"><span aria-hidden="true">Change</span><select aria-label={label} value={e.v} onChange={(x) => pick(k, Number(x.target.value))}>{opts.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}</select></label>}>{years(e)}</BoxRow>);
  const pickers = (more?: (e: Experiment) => ReactNode) => <section className="cmp-two" aria-label="Pick two runs">{side("a", "Before", a, more?.(a))}{side("b", "After", b, more?.(b))}</section>;
  // the same run on both sides: the pickers stay, so either side can be changed
  if (a.v === b.v) return (
    <div className="k-page">
      <PageHeader eyebrow="Trade · Strategies" title="Compare two tests" lede={back} />
      {pickers()}
      <Notice tone="warn" role="status">Pick two different runs: test {a.v} is on both sides.</Notice>
      {notShown}
    </div>
  );

  // both equity curves as % return, on one date axis
  const ret = (e: Experiment, of: (e: Experiment) => (number | null)[] = (x) => x.series.equity) => {
    const m = new Map<string, number>();
    const start = e.strategy.risk.capital;
    of(e).forEach((v, i) => { if (v != null) m.set(e.series.t[i].slice(0, 10), (v / start - 1) * 100); });
    return m;
  };
  const ra = ret(a), rb = ret(b);
  const dates = Array.from(new Set([...ra.keys(), ...rb.keys()])).sort();
  const lbl = dates.map((d) => monthYear(d));
  // on a time axis by date (each day its own distance, not each point: 2025→2026 was three times as wide as 2022→2023),
  // each run's line drawn across its own window (DA-031)
  const xs = dates.map((d) => Date.parse(`${d}T00:00:00Z`));
  const lineA = onDates(ra, dates), lineB = onDates(rb, dates);
  const span = (m: Map<string, number>) => { const k = [...m.keys()].sort(); return k.length ? `${fmtDate(k[0])} to ${fmtDate(k[k.length - 1])}` : ""; };
  const spanA = span(ra), spanB = span(rb);
  // said when the windows differ by month, not for runs a day or two apart
  const months = (m: Map<string, number>) => { const k = [...m.keys()].sort(); return k.length ? `${monthYear(k[0])}|${monthYear(k[k.length - 1])}` : ""; };
  const apart = months(ra) !== months(rb);
  // holding is one line when both tests ran on one thing: the longer test's, over its own dates
  const same = (a.instrument?.symbol ?? "") === (b.instrument?.symbol ?? ""), long = ra.size >= rb.size ? a : b, hold = same ? onDates(ret(long, (e) => e.series.buy_hold), dates) : null;
  const diff = changes(a, b);
  // the last flag is true for a gain or loss, which is green or red like everywhere else
  const days = (n: number) => `${n.toLocaleString("en-IN")}\u00a0day${n === 1 ? "" : "s"}`, wait = (e: Experiment) => longestWait(e.series.t, e.series.equity);
  const defs: [string, (e: Experiment) => string, (e: Experiment) => number | null, boolean, boolean?][] = [
    ["Return after costs", (e) => pct(e.stats.ret), (e) => e.stats.ret, true, true],
    ["Yearly return", (e) => pct(e.stats.cagr), (e) => e.stats.cagr, true, true],
    // the verdict's own name for it (DA-031: "Worst drop" here, "Worst fall" there)
    ["Worst fall", (e) => pct(-Math.abs(e.stats.mdd)), (e) => -Math.abs(e.stats.mdd), true, true],
    ["Trades", (e) => String(e.stats.n), () => null, false],
    ["Win rate", (e) => e.stats.n ? `${e.stats.win.toFixed(0)}%` : "–", (e) => e.stats.win, true],
    ["Sharpe", (e) => (runDays(e) < SHARPE_MIN_DAYS ? "–" : num(e.stats.sharpe, 2)), (e) => (runDays(e) < SHARPE_MIN_DAYS ? null : e.stats.sharpe), true],
    // each run's costs in its own currency (v1 on NIFTY in rupees beside v2 on AAPL in dollars)
    // ...and never marked the smaller of two currencies
    // the figures of the picture that had no line here
    ["Average trade", (e) => (e.stats.n ? money(e.stats.avg, e.instrument?.currency) : "–"), () => null, false],
    ["Longest wait to recover", (e) => { const d = wait(e); return d == null ? "–" : days(d); }, (e) => { const d = wait(e); return d == null ? null : -d; }, true],
    ["Costs paid", (e) => money(e.costs.total, e.instrument?.currency), (e) => -e.costs.total, (a.instrument?.currency || "") === (b.instrument?.currency || "")],
    // a count in a cell, "2 of 4", not the verdict's sentence "4 of 4 checks run · 2 passed" (DA-031)
    ["Checks passed", (e) => checksCell(e.verdict.passed, e.verdict.total), (e) => e.verdict.passed, true],
    ["Buy and hold", (e) => pct(e.stats.buy_hold_ret), () => null, false],
    ["Buy and hold's worst fall", (e) => { const f = holdFall(e); return f ? `${f.near ? "about " : ""}${pct(f.v)}` : "–"; }, () => null, false],
  ];
  const lines: Line[] = defs.map(([label, show, score, better, gain]) => {
    const x = score(a), y = score(b);
    const buyHold = label === "Buy and hold";
    return { label, a: show(a), b: show(b), va: gain ? x : buyHold ? a.stats.buy_hold_ret : null, vb: gain ? y : buyHold ? b.stats.buy_hold_ret : null, winA: better && x != null && y != null && x > y, winB: better && x != null && y != null && y > x };
  });
  const cols: Column<Line>[] = [
    { key: "m", header: "Measure", rowHeader: true, cell: (l) => l.label },
    { key: "a", header: `Test ${a.v}`, numeric: true, cell: (l) => { const t = <Signed value={l.va}>{l.a}</Signed>; return l.winA ? <b>{t}</b> : t; } },
    { key: "b", header: `Test ${b.v}`, numeric: true, cell: (l) => { const t = <Signed value={l.vb}>{l.b}</Signed>; return l.winB ? <b>{t}</b> : t; } },
  ];
  // the eight figures of the picture: each side's own, and how the second stands to the first; only a move that is better or worse by itself is coloured
  const cur = a.instrument?.currency, oneCur = (cur || "") === (b.instrument?.currency || ""), cash = (v: number) => money(v, cur), text = (l: string) => lines.find((x) => x.label === l)!;
  const tile = (label: string, line: string, d: ReturnType<typeof differ>, good: 1 | -1 | 0) => { const l = text(line); return { label, value: <><i className="cmp-a">{/\u00a0days?$/.test(l.b) ? l.a.replace(/\u00a0days?$/, "") : l.a}</i><small> to </small><i className="cmp-b">{l.b}</i></>, note: d && <span className={!d.more || !good ? undefined : d.more === good ? "cmp-good" : "cmp-bad"}>{d.text}</span> }; };
  const found = (e: Experiment) => badgeLabel(e.verdict) ?? VERDICT_NAME[e.verdict.verdict];
  const last = (v: (number | null)[]) => [...v].reverse().find((x) => x != null) ?? null;
  const moved = [
    tile("Return", "Return after costs", differ("points", a.stats.ret, b.stats.ret), 1), tile("Worst fall", "Worst fall", differ("fall", Math.abs(a.stats.mdd), Math.abs(b.stats.mdd)), -1),
    tile("Trades", "Trades", differ("count", a.stats.n, b.stats.n), 0), tile("Made money", "Win rate", a.stats.n && b.stats.n ? differ("points", a.stats.win, b.stats.win) : null, 1),
    tile("Average trade", "Average trade", oneCur && a.stats.n && b.stats.n ? differ("money", a.stats.avg, b.stats.avg, cash) : null, 1), tile("Costs paid", "Costs paid", oneCur ? differ("money", a.costs.total, b.costs.total, cash) : null, -1),
    tile("Longest wait to recover", "Longest wait to recover", differ("days", wait(a), wait(b), (n) => n.toLocaleString("en-IN")), -1), tile("Checks passed", "Checks passed", differ("count", a.verdict.passed, b.verdict.passed), 1)];
  return (
    <div className="k-page cmp-page">
      <PageHeader eyebrow="Trade · Strategies" title={compareLine(a, b, same && !apart)} lede={back} />
      {pickers((e) => (e.demerger_note ? <DemergerNote note={e.demerger_note} /> : undefined))}
      <BoxRow icon="sliders" tint="purple" testId="what-changed" name="What you changed">
        {diff.length === 0 ? "Same setup. The results differ only if the prices did (a later run includes newer candles)." : <>{diff.join("; ")}.</>}
        {diff.length > 2 && <> Several things changed at once, so it's hard to say which one mattered. Change one thing at a time to tell.</>}</BoxRow>
      <Box title="Return over the test" note="after costs">
        <XYChart ariaLabel="Both tests' return over time" height={260} times={dates} x={xs} labels={lbl}
          series={[...(hold ? [{ id: "hold", values: hold, color: "var(--muted)", width: 1.5, label: `Just holding, ${pct(last(hold) ?? 0)}`, short: "Holding" }] : []),
            { id: "a", values: lineA, color: "var(--series-1)", label: `Test ${a.v}, ${pct(a.stats.ret)}`, short: `Test ${a.v}` },
            { id: "b", values: lineB, color: "var(--cmp-b)", label: `Test ${b.v}, ${pct(b.stats.ret)}`, short: `Test ${b.v}` }]}
          format={(v) => pct(v)} signedTip axisFormat={(v) => pctTick(v, true, 0)} refs={[{ v: 0, strong: true }]} />
        {apart && <p className="k-note" data-testid="compare-windows">The two tests cover different dates: test {a.v}, {spanA}; test {b.v}, {spanB}. Each line is drawn over its own test's dates{hold ? `, holding over test ${long.v}'s` : ""}.</p>}
        {!same && <p className="k-note">The two tests are on different things, so holding has no line of its own here: each one's is in "Every number".</p>}
      </Box>
      <Box title="What changed" note={`${moved.length} numbers`} testId="moved" tools={<CsvButton name="tests compared" label="Compared numbers" columns={cols} rows={lines} />}>
        <FigureTiles label="What changed between the two tests" cols={4} tiles={moved} />
      </Box>
      <TradeBoxes page="compare-tests" label="More about the two tests" rows={[
        { id: "found", icon: "check", tint: "green", name: "What each test found", what: found(a) === found(b) ? `Both: ${found(a)}` : `Test ${a.v}: ${found(a)}. Test ${b.v}: ${found(b)}`, body: () => (
          <div className="cmp-two">{[a, b].map((e, i) => (
            <BoxRow key={e.v} lead={<i className="cmp-bar" data-side={i ? "b" : "a"} aria-hidden="true" />} name={<Link to={to(e)} className="link">{nameOf(e)}</Link>} below={<div className="cmp-found"><VerdictBadge v={e.verdict.verdict} label={badgeLabel(e.verdict)} /><p>{e.verdict.headline}</p><p className="k-note">{e.verdict.summary}</p></div>} />))}</div>) },
        { id: "numbers", icon: "list", tint: "blue", name: "Every number", count: lines.length, what: "Both tests side by side, with buying and holding", body: () => (
          <BehindPart label="The numbers" info={BOLD_NOTE}><DataTable label="Compared numbers" columns={cols} rows={lines} rowKey={(l) => l.label} /></BehindPart>) }]} />
      {notShown}
    </div>
  );
}
