import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api, ApiError } from "../lib/api";
import { useApp } from "../lib/app";
import { endLabel, fmtDate, money, pct } from "../lib/format";
import { moneyCompact } from "../lib/chartFormat";
import { USD_INR_FALLBACK } from "../lib/currency";
import { backtestTimesNote, blankOptions, legWords, limitWords, mergeDraft, OPTIONS_DRAFT } from "../lib/options";
import { askOf, averages, bands, built, daysHeld, ENDED, ENTER, HOLD, limits, lotChoices, moveOf, moveSays, OPT_PERIOD, OPT_SETTINGS, OPT_VIEW, shown, SHOWN, SLIP, steps, testedAs, type OptView, type Step } from "../lib/optTest";
import { unseenAccount, upDown } from "../lib/tradeUi";
import { TYPED, useViewState } from "../lib/viewState";
import { HELP } from "../lib/help";
import type { Notebook, OptBtAnswer, OptBtProgress, OptBtResult, OptBtTrade, OptionStrategy } from "../lib/types";
import { XYChart } from "../components/Charts";
import { Badge, Card, CsvButton, DataTable, FactTable, Notice, PlanNote, type Column } from "../components/kit";
import { Box } from "../components/kit/blocks";
import { TradeBoxes } from "../components/trade/TradeBoxes";
import { BehindPart, CalmHead, ColumnPick, filterChips, FilterBar, HowMade, Pick, PictureWait, shownColumns } from "../components/viz";
import { MovePicture, OptPicture } from "../components/test/OptPicture";
import { CheckCard } from "./ExperimentPage";
import "./trade/trade.css";
import "./trade/options.css";

/* /options/backtest: the Options builder's structure, tested on the exchanges' end-of-day prices (Pro). Free and Basic see the
 * lock and one sample result. Facts about what the structure did, never advice. The settings are the page's drop-downs; the result is
 * the running profit with a bar for every expiry (web249, page 66). */

const values = (xs: { value: string }[]) => xs.map((x) => x.value);
const loadDraft = (): OptionStrategy => {
  try {
    const raw = localStorage.getItem(OPTIONS_DRAFT);
    if (raw) return mergeDraft(blankOptions(), JSON.parse(raw));
  } catch { /* storage off */ }
  return blankOptions();
};
/** the last result of this visit with what was asked for it: back from the builder, it is still here */
let last: { ask: string; result: OptBtResult } | null = null;

/** The rupee figure with its dollar figure beside it (house rule). */
function Rs({ v, signed = false }: { v: number; signed?: boolean }) {
  const rate = USD_INR_FALLBACK;   // a steady working rate: the figures are rupees of P&L, the dollars a guide
  return <span className={signed ? upDown(v) : ""}>{signed && v > 0 ? "+" : ""}{money(v, "INR", 0)}{rate ? ` (about ${money(v / rate, "USD", 0)})` : ""}</span>;
}
/** money in or out, neither good nor bad by itself: signed, not coloured */
const flow = (v: number) => `${v > 0 ? "+" : ""}${money(v, "INR", 0)}`;
const rs = (v: number) => <span className={upDown(v)}>{v > 0 ? "+" : ""}{money(v, "INR", 0)}</span>;
const moved = (v: number | null) => (v == null ? "–" : <span className={upDown(v)}>{pct(v, 1)}</span>);

/** options/backtest.EOD_NOTE: true of every result, so it is on the page from the first frame (it came with the sample and pushed the page down, Release 236). */
const EOD_NOTE = "End-of-day prices: entries and exits fill at the day's close. Not intraday.";

const share = (p: OptBtProgress) => ({ width: `${p.total ? p.done / p.total * 100 : 0}%` });

/** The structure as it is tested: its legs, its expiry, and what of the builder's settings the test uses. */
function Structure({ s, hold }: { s: OptionStrategy; hold: number }) {
  return (
    <div className="k-stack k-tight">
      <p className="k-small">{s.underlying} {s.exchange === "BFO" ? "(BSE)" : "(NSE)"}, {s.expiry === "month" ? "the monthly expiry" : s.expiry === "next" ? "the next expiry" : "the nearest expiry"}:</p>
      <ul className="obt-legs" data-testid="options-bt-legs">{s.legs.map((l, i) => <li key={i}><i data-side={l.side} aria-hidden="true" />{l.side === "sell" ? "Sell" : "Buy"} {l.lots ?? 1} × {legWords(l, s.offsetUnit)}</li>)}</ul>
      <p className="k-note">On the combined premium: {limitWords(s.risk.stopType, s.risk.stop, "stop")} and {limitWords(s.risk.tgtType, s.risk.tgt, "target")}, checked at each day's close.</p>
      <p className="k-note" data-testid="options-bt-times">{backtestTimesNote(s, hold)}</p>
    </div>);
}

/** the legs in a few words: "Sell 1 call and 1 put, with its stop" */
const tradeSays = (s: OptionStrategy) => (["buy", "sell"] as const).map((side) => { const n = (o: string) => s.legs.filter((l) => l.side === side && l.opt === o).reduce((a, l) => a + (l.lots ?? 1), 0), c = n("CE"), p = n("PE"); return [c && `${c} call${c === 1 ? "" : "s"}`, p && `${p} put${p === 1 ? "" : "s"}`].filter(Boolean).join(" and ").replace(/^(?=.)/, `${side} `); }).filter(Boolean).join(", ").replace(/^./, (x) => x.toUpperCase()) + ", with its limits";

const EXTRA = ["trades", "gross", "costs"], TEXTRA = ["strike", "premium", "gross", "costs"];

/** Everything under the picture of one result. */
function Parts({ r, f, set, structure }: { r: OptBtResult; f: OptView; set: (p: Partial<OptView>) => void; structure?: { s: OptionStrategy; hold: number } }) {
  const st = r.stats, all = useMemo(() => steps(r), [r]), rows = useMemo(() => shown(all, f.show).slice().reverse(), [all, f.show]), says = useMemo(() => moveSays(r.trades, r.underlying), [r]), avg = averages(r.trades), years = new Set(all.map((x) => x.id.slice(0, 4))).size;
  const num = <T,>(key: string, header: string, val: (x: T) => number | null, cell: (x: T) => React.ReactNode): Column<T> => ({ key, header, numeric: true, csv: val, sortValue: val, cell });
  const cols: Column<Step>[] = [
    { key: "expiry", header: "Expiry", rowHeader: true, csv: (c) => c.id, sortValue: (c) => c.id, cell: (c) => <span className="nowrap">{fmtDate(c.id, { weekday: true, year: years > 1 })}</span> },
    num<Step>("trades", "Trades", (c) => c.trades.length, (c) => c.trades.length),
    num<Step>("strike", "ATM strike", (c) => c.strike, (c) => (c.strike == null ? "–" : c.strike.toLocaleString("en-IN"))),
    // money in is +, money out −, at both ends, so the two add up to the result before costs whoever bought or sold (a spread that was bought read "Paid back −₹15,000" for ₹15,000 received)
    num<Step>("premium", "Net premium", (c) => c.premium, (c) => flow(c.premium)), num<Step>("exit", "Money at exit", (c) => c.exit, (c) => flow(c.exit)),
    { ...num<Step>("move", r.underlying, (c) => c.move, (c) => moved(c.move)), line: true },
    { key: "ended", header: "Ended by", line: true, csv: (c) => (c.ended ? ENDED[c.ended] : ""), sortValue: (c) => c.ended ?? "", cell: (c) => (c.ended ? ENDED[c.ended] : "–") },
    num<Step>("gross", "Before costs", (c) => c.gross, (c) => rs(c.gross)), num<Step>("costs", "Costs", (c) => c.costs, (c) => money(c.costs, "INR", 0)),
    { ...num<Step>("pnl", "After costs", (c) => c.pnl, (c) => <>{rs(c.pnl)}{c.open ? " (open)" : ""}</>), brief: true },
  ];
  const tcols: Column<OptBtTrade>[] = [
    { key: "in", header: "Entered", rowHeader: true, csv: (t) => t.entry_t, sortValue: (t) => t.entry_t, cell: (t) => <span className="nowrap">{fmtDate(t.entry_t)}</span> },
    { key: "out", header: "Exited", csv: (t) => t.exit_t ?? "open", sortValue: (t) => t.exit_t ?? "9999", cell: (t) => (t.exit_t ? fmtDate(t.exit_t) : "open") },
    num<OptBtTrade>("held", "Days held", (t) => t.held, (t) => t.held),
    { key: "why", header: "Ended by", wrap: true, csv: (t) => t.why, sortValue: (t) => t.why, cell: (t) => t.why },
    { key: "part", header: "Period", csv: (t) => t.part, sortValue: (t) => t.part, cell: (t) => (t.part === "unseen" ? "unseen" : "built") },
    num<OptBtTrade>("strike", "ATM strike", (t) => t.atm, (t) => (t.atm == null ? "–" : t.atm.toLocaleString("en-IN"))), num<OptBtTrade>("premium", "Net premium", (t) => t.premium, (t) => flow(t.premium)),
    num<OptBtTrade>("move", r.underlying, moveOf, (t) => moved(moveOf(t))), num<OptBtTrade>("gross", "Before costs", (t) => t.gross, (t) => rs(t.gross)), num<OptBtTrade>("costs", "Costs", (t) => t.costs, (t) => money(t.costs, "INR", 0)),
    num<OptBtTrade>("pnl", "After costs", (t) => t.pnl, (t) => <Rs v={t.pnl} signed />),
  ];
  const trades = r.trades.slice().reverse(), skipped = Object.entries(r.skips ?? {}), drawn = r.trades.filter((t) => moveOf(t) != null).length;
  return (
    <>
    <div className="obt-pair">
      <Box title={rows.length === 1 ? "The expiry" : "Every expiry"} note={rows.length} testId="obt-expiries" tools={<><Pick label="Show" value={f.show} fallback="" onChange={(x) => set({ show: x })} options={SHOWN} testId="obt-show" /><ColumnPick all={cols} value={f.cols} extra={EXTRA} onChange={(x) => set({ cols: x })} />
        <CsvButton name={`options-test-${r.underlying.toLowerCase()}`} label="Expiries" columns={cols} rows={rows} text="CSV" /></>}>
        <DataTable label="Each expiry cycle" columns={shownColumns(cols, f.cols, EXTRA)} rows={rows} rowKey={(c) => c.id} empty="No expiry fits this choice." stack tap />
      </Box>
      {drawn > 2 && <Box title={says?.title ?? `${r.underlying}'s move and the result`} label="The move and the result" testId="obt-move-part"><MovePicture r={r} /></Box>}
    </div>
    <TradeBoxes page="options-test" label="More about this test" rows={[
      structure && { id: "structure", icon: "percent", tint: "blue", name: "The trade", testId: "obt-structure", what: tradeSays(structure.s), body: () => <BehindPart label="The structure tested"><Structure {...structure} /></BehindPart> },
      { id: "trades", icon: "swap", tint: "teal", name: "Every trade", count: trades.length, what: "Its days, how it ended and its legs", csv: { name: `options-test-trades-${r.underlying.toLowerCase()}`, label: "Trades", columns: tcols, rows: trades }, body: () => (
        <BehindPart label="Every trade" tools={<ColumnPick all={tcols} value={f.tcols} extra={TEXTRA} onChange={(x) => set({ tcols: x })} />}>
          <DataTable label="Every trade" columns={shownColumns(tcols, f.tcols, TEXTRA)} rows={trades} rowKey={(t) => `${t.entry_t}-${t.expiry}`} stack
            detail={trades.some((t) => t.legs?.length) ? { label: "Its legs", render: (t) => <ul className="k-list">{(t.legs ?? []).map((l, i) => <li key={i}>{l.side === "sell" ? "Sold" : "Bought"} {l.qty} × {l.strike.toLocaleString("en-IN")} {l.opt} at {money(l.entry, "INR", 2)}, {t.exit_t ? "closed" : "last"} at {l.exit == null ? "–" : money(l.exit, "INR", 2)}</li>)}</ul> } : undefined} />
        </BehindPart>) },
      { id: "figures", icon: "list", tint: "grey", name: "Every figure", what: "The numbers of the test in full", body: () => (
        <BehindPart label="The numbers" testId="obt-figures">
          <FactTable label="The numbers" itemHead="Figure" figureHead="Value" numeric rows={[
            { id: "net", k: "After costs", v: <><Rs v={st.net} signed />, {pct(st.ret)} of the {money(r.capital, "INR", 0)} set</> }, { id: "gross", k: "Before costs", v: <Rs v={st.gross} signed /> }, { id: "costs", k: "Costs paid", v: <Rs v={st.costs} /> },
            { id: "n", k: "Closed trades", v: `${st.n}${st.open ? `, ${st.open} still open` : ""}` }, { id: "win", k: "Made money", v: st.n ? `${st.win.toFixed(0)}%` : "–" }, { id: "avg", k: "Average trade", v: <Rs v={st.avg} signed /> },
            { id: "awin", k: "Average win", v: avg.win == null ? "–" : <Rs v={avg.win} signed /> }, { id: "aloss", k: "Average loss", v: avg.loss == null ? "–" : <Rs v={avg.loss} signed /> },
            { id: "best", k: endLabel("Best", "trade", st.best, "in a trade"), v: st.best == null ? "–" : <Rs v={st.best} signed /> }, { id: "worst", k: endLabel("Worst", "trade", st.worst, "in a trade"), v: st.worst == null ? "–" : <Rs v={st.worst} signed /> },
            { id: "pf", k: "Won for each rupee lost", v: st.pf == null ? "–" : money(st.pf, "INR", 2) }, { id: "mdd", k: "Worst fall from a peak in the curve", v: pct(-st.mdd) }, { id: "held", k: "Days held, on average", v: st.avg_held == null ? "–" : st.avg_held.toFixed(1) },
            { id: "days", k: "Trading days read", v: `${r.range.days.toLocaleString("en-IN")}${r.missing_days ? `, ${r.missing_days} without a file` : ""}` }, ...skipped.map(([k, n]) => ({ id: `s-${k}`, k: `Entries left out: ${k}`, v: String(n) }))]} />
        </BehindPart>) },
      { id: "costs", icon: "wallet", tint: "gold", name: "Costs", what: `${money(st.costs, "INR", 0)}: each charge, added up`, body: () => (
        <BehindPart label="Where the costs went"><FactTable label="Where the costs went" itemHead="Charge" figureHead="Amount" numeric rows={[...r.costs.map((c) => ({ id: c.key, k: c.label, v: <Rs v={c.amount} /> })), { id: "all", k: <b>All of them</b>, v: <b><Rs v={r.costs.reduce((a, c) => a + c.amount, 0)} /></b> }]} /></BehindPart>) },
      { id: "account", icon: "pulse", tint: "green", name: "The account up close", what: "Its value day by day, to zoom into", body: () => (
        <BehindPart label="The account up close" info={<>{money(r.capital, "INR", 0)} start. {HELP.equity}</>}>
          <XYChart ariaLabel="Account value over the test, with the unseen part shaded" times={r.series.t} height={260} format={(x) => money(x, "INR")} axisFormat={(x) => moneyCompact(x, "INR")} refs={[{ v: r.capital }]} split={r.series.split}
            series={[{ id: "strategy", label: "Structure", values: r.series.equity, color: "var(--ink)", width: 2 }]} />
        </BehindPart>) },
      { id: "checks", icon: "check", tint: "blue", name: "The checks in full", what: "How each one was decided", body: () => (
        <BehindPart label="The checks in full" titled>
          <section className="k-checks" aria-label="Each check in full">
            {[0, 1].map((col) => (
              <div key={col} className="k-checks-col">
                {r.verdict.checks.map((c, i) => (i % 2 === col ? <div key={c.id} className="k-checks-slot" data-i={i}><CheckCard c={c} cur="INR" capital={r.capital} account={c.id === "unseen" ? unseenAccount(r) : null} /></div> : null))}
              </div>))}
          </section>
        </BehindPart>) },
      { id: "made", icon: "news", tint: "purple", name: "What it cannot see", what: "One price a day, no margin; how charges and lots are taken", body: () => (
        <HowMade>{r.notes.map((n) => <p key={n} className="k-note">{n}</p>)}
          <p className="k-note">Data: {r.source}, {fmtDate(r.range.from)} to {fmtDate(r.range.to)} ({r.range.days} trading days{r.missing_days ? `, ${r.missing_days} without a file` : ""}).</p>
          <p className="k-note">Days before expiry and days held are trading days.</p>
          <p className="k-note">{r.underlying}'s move is from its forward at the entry to the final settlement, or to its forward at an earlier exit.</p></HowMade>) },
    ]} />
    </>
  );
}

export function OptionsBacktest() {
  const { me, notebooks, fail } = useApp();
  const feats = me?.plan_info?.features;
  const allowed = feats ? !!feats.options_backtest : true;
  const [s] = useState<OptionStrategy>(loadDraft), today = useMemo(() => new Date().toISOString().slice(0, 10), []);
  const { view: f, set, reset } = useViewState("options-test", OPT_VIEW, { period: [...values(OPT_PERIOD), TYPED], hold: [...values(HOLD), TYPED], slip: [...values(SLIP), TYPED], show: values(SHOWN) });
  const [busy, setBusy] = useState(false), [progress, setProgress] = useState<OptBtProgress | null>(null), [said, setSaid] = useState<string | null>(null);
  const [got, setGot] = useState(last), [sample, setSample] = useState<{ result: OptBtResult; note?: string } | null>(null);
  const timer = useRef<number | null>(null);
  useEffect(() => () => { if (timer.current) window.clearTimeout(timer.current); }, []);
  useEffect(() => {
    if (allowed) return;
    api<{ result: OptBtResult; note?: string }>("/options/backtest/sample").then(setSample).catch(() => setSample(null));
  }, [allowed]);

  const books = (notebooks ?? []).filter((n) => !n.tf || n.tf === "1d"), as = testedAs(s, f), hold = daysHeld(f.hold), ask = askOf(s, f, today, books), asked = JSON.stringify(ask);
  const enter = [...ENTER, ...books.map((n) => ({ value: `nb:${n.id}`, label: n.name, group: "On a notebook's signal" }))];
  const run = async () => {
    setBusy(true); setSaid(null);
    try {
      const rules = ask.entry.mode === "signal" ? (await api<Notebook>(`/notebooks/${ask.entry.notebook}`)).strategy : null;
      const body = { ...ask, entry: { ...ask.entry, ...(rules ? { rules } : {}) } };
      const go = async () => {
        const a = await api<OptBtAnswer>("/options/backtest", { method: "POST", body });
        if (a.status === "done") { last = { ask: asked, result: a.result }; setGot(last); setProgress(null); setBusy(false); return; }
        setProgress(a.fetch); setSaid(a.status === "busy" ? a.message ?? null : null);
        timer.current = window.setTimeout(() => { go().catch((e) => { setBusy(false); setProgress(null); fail(e); }); }, 3000);
      };
      setGot(null);
      await go();
    } catch (e) {
      setBusy(false); setProgress(null);
      if (e instanceof ApiError && e.status === 422) setSaid(e.message); else fail(e);
    }
  };

  const r = allowed ? got?.result ?? null : sample?.result ?? null, old = allowed && !!got && got.ask !== asked, left = progress ? Math.max(0, progress.total - progress.done) : 0;
  const stop = built(s, "stop"), tgt = built(s, "tgt"), choices = { stop: limits(stop), tgt: limits(tgt), vix: bands(s), lots: lotChoices(s) };
  const off = (k: (typeof OPT_SETTINGS)[number]) => () => set({ [k]: OPT_VIEW[k] }), day = { min: "2020-01-01", max: today }, on = (k: (typeof OPT_SETTINGS)[number]) => f[k] !== OPT_VIEW[k];
  const chip = (k: (typeof OPT_SETTINGS)[number], label: string, options: { value: string; label: string }[], unit = "") => ({ label, value: on(k) ? f[k] : "", options, unit, onRemove: off(k) });
  const chips = filterChips([chip("period", "Period", OPT_PERIOD), chip("enter", "Enter", enter, "days before expiry"), chip("stop", "Stop", choices.stop, "% of premium"), chip("hold", "Hold", HOLD, "days at most"), chip("vix", "India VIX", choices.vix), chip("tgt", "Target", choices.tgt, "% of premium"), chip("slip", "Slippage", SLIP, "% a leg"), chip("lots", "Lots", choices.lots)]);
  const pick = (k: "stop" | "tgt" | "vix" | "lots", label: string, custom: React.ComponentProps<typeof Pick>["custom"]) => <Pick label={label} value={f[k]} fallback="" onChange={(x) => set({ [k]: x })} options={choices[k]} custom={custom} testId={`obt-${k}`} />;
  const n = r ? new Set(r.trades.map((t) => t.expiry)).size : 0;
  return (
    <div className="k-page" data-testid="options-backtest" data-plan-notes="own">
      <CalmHead eyebrow="Trade · Options backtest" label="Options backtest" title={allowed ? s.name.trim() || `${s.underlying} options` : "Options backtest"} info={EOD_NOTE} infoLabel="About the prices"
        lede={<span data-testid="obt-line">{r ? `${n || "No"} expir${n === 1 ? "y" : "ies"}${n ? "" : " traded"} from ${fmtDate(r.range.from)} to ${fmtDate(r.range.to)}${n ? ", after slippage and charges" : ""}.` : "The builder's structure, tested on the exchange's end-of-day prices."}</span>}>
        {allowed && <><Link className="viz-pick pop-btn" to="/options">Change the structure</Link>
          <button type="button" className="viz-pick pop-btn" data-filled="" disabled={busy} onClick={() => { void run(); }} data-testid="options-bt-run">{busy ? "Working…" : r ? "Run again" : "Run the backtest"}</button></>}
      </CalmHead>
      {!allowed && (
        <PlanNote><span data-testid="options-bt-lock"><b>Options backtests are on the Pro plan.</b> Below is one sample result on made-up prices, to show what a backtest gives.</span></PlanNote>
      )}
      {allowed && (
        <FilterBar label="The test's settings" chips={chips} onReset={() => reset([...OPT_SETTINGS])} moreName="More settings" moreSet={["tgt", "slip", "lots"].filter((k) => on(k as "tgt")).length}
          more={[{ name: "Exits, costs and size", children: <>{pick("tgt", "Target", { kind: "number", unit: "% of premium", min: 0 })}
            <Pick label="Slippage" value={f.slip} fallback="0.5" onChange={(x) => set({ slip: x })} options={SLIP} custom={{ kind: "number", unit: "% a leg", min: 0, max: 10 }} testId="obt-slip" />{pick("lots", "Lots", { kind: "number", min: 1, max: 100, step: 1 })}</> }]}>
          <Pick label="Period" value={f.period} fallback="365" onChange={(x) => set({ period: x })} options={OPT_PERIOD} custom={{ kind: "dates", ...day }} testId="obt-period" />
          <Pick label="Enter" value={f.enter} fallback="dte:3" onChange={(x) => set({ enter: x })} options={enter} custom={{ kind: "number", unit: "days before expiry", min: 1, max: 40, step: 1 }} testId="obt-enter" />
          {pick("stop", "Stop", { kind: "number", unit: "% of premium", min: 0 })}
          <Pick label="Hold" value={f.hold} fallback="0" onChange={(x) => set({ hold: x })} options={HOLD} custom={{ kind: "number", unit: "days at most", min: 0, max: 60, step: 1 }} testId="obt-hold" />
          {pick("vix", "India VIX", { kind: "range", min: 0, max: 100 })}
        </FilterBar>)}
      {said && <Notice tone="warn" label="Backtest">{said}</Notice>}
      {old && <p className="k-note obt-old" role="status" data-testid="obt-old">These settings are newer than the result below. Press Run again to test them.</p>}
      {!allowed && <div className="k-stack k-tight"><span><Badge tone="plain">Sample</Badge></span><p className="k-note">{sample?.note ?? "A worked example on made-up prices, to show what a result looks like. Not real market data."}</p></div>}
      {r ? <>
        <OptPicture r={r} view={f} set={set} foot={<><span>{EOD_NOTE}</span> <span>Past prices describe what a structure did, not what it will do. Margin isn't modelled: the figures are rupees of profit and loss.</span></>} />
        <Parts r={r} f={f} set={set} structure={allowed ? { s: as, hold } : undefined} />
      </> : !allowed ? <Card className="viz-card" label="The sample result"><div className="viz-part"><PictureWait high={640} label="Reading the sample" /></div></Card> : (
        <Box title="What will be tested" label="The structure" testId="obt-start">
          <div className="obt-wait">
            {progress ? <><h2>Reading the prices</h2><div className="obt-prog" aria-hidden="true"><i style={share(progress)} /></div>
              <p className="k-note" role="status" data-testid="options-bt-progress">Reading the exchange's files for {progress.name}: {progress.done} of {progress.total} days{left ? `, about ${Math.max(1, Math.round(progress.eta_s / 60))} min left` : ""}. They are kept, so the next backtest on these days starts at once.</p></>
              : busy ? <h2 role="status">Testing it…</h2> : <h2>Press Run the backtest to see what every expiry made</h2>}
            <Structure s={as} hold={hold} />
          </div>
          <p className="k-note rp-foot">{EOD_NOTE} Past prices describe what a structure did, not what it will do. Margin isn't modelled: the figures are rupees of profit and loss.</p>
        </Box>)}
    </div>
  );
}
