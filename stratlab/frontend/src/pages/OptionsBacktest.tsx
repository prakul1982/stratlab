import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api, ApiError } from "../lib/api";
import { useApp } from "../lib/app";
import { fmtDate, money, pct } from "../lib/format";
import { moneyCompact } from "../lib/chartFormat";
import { USD_INR_FALLBACK } from "../lib/currency";
import { backtestTimesNote, blankOptions, legWords, limitWords, mergeDraft, OPTIONS_DRAFT } from "../lib/options";
import { CHECKS, checksLine, unseenAccount, verdictLines } from "../lib/tradeUi";
import { HELP } from "../lib/help";
import type { Notebook, OptBtAnswer, OptBtCycle, OptBtProgress, OptBtResult, OptBtTrade, OptionStrategy } from "../lib/types";
import { XYChart } from "../components/Charts";
import { Info } from "../components/ui";
import { Badge, Card, CardHead, ChartFrame, DataTable, Field, FormActions, FormGrid, Notice, PageHeader, PlanNote, Seg, Select, Stat, StatRow, type Column } from "../components/kit";
import { CheckCard } from "./ExperimentPage";
import "./trade/trade.css";
import "./trade/options.css";

/* /options/backtest: the Options builder's structure, tested on the exchanges' end-of-day prices (Pro). Free and Basic see the
 * lock and one sample result. Facts about what the structure did, never advice. */

const DAY = 864e5;
const iso = (d: Date) => d.toISOString().slice(0, 10);
const WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"].map((label, i) => ({ value: String(i), label }));

const loadDraft = (): OptionStrategy => {
  try {
    const raw = localStorage.getItem(OPTIONS_DRAFT);
    if (raw) return mergeDraft(blankOptions(), JSON.parse(raw));
  } catch { /* storage off */ }
  return blankOptions();
};

/** The rupee figure with its dollar figure beside it (house rule). */
function Rs({ v, signed = false }: { v: number; signed?: boolean }) {
  const rate = USD_INR_FALLBACK;   // a steady working rate: the figures are rupees of P&L, the dollars a guide
  const own = money(v, "INR", 0);
  const usd = rate ? ` (about ${money(v / rate, "USD", 0)})` : "";
  const cls = !signed || v === 0 ? "" : v > 0 ? "up" : "down";
  return <span className={cls}>{signed && v > 0 ? "+" : ""}{own}{usd}</span>;
}

function Equity({ r }: { r: OptBtResult }) {
  return (
    <ChartFrame title="Profit and loss after costs, in rupees" info={HELP.equity} label="Account value" actions={<span className="k-note">{money(r.capital, "INR")} start</span>}>
      <XYChart ariaLabel="Account value over the test, with the unseen part shaded" times={r.series.t} height={240}
        format={(x) => money(x, "INR")} axisFormat={(x) => moneyCompact(x, "INR")} refs={[{ v: r.capital }]} split={r.series.split}
        series={[{ id: "strategy", label: "Structure", values: r.series.equity, color: "var(--ink)", width: 2 }]} />
    </ChartFrame>
  );
}

function Cycles({ rows }: { rows: OptBtCycle[] }) {
  const cols: Column<OptBtCycle>[] = [
    { key: "expiry", header: "Expiry", rowHeader: true, sortValue: (c) => c.expiry, cell: (c) => fmtDate(c.expiry, { weekday: true }) },
    { key: "trades", header: "Trades", numeric: true, sortValue: (c) => c.trades, cell: (c) => c.trades },
    { key: "premium", header: "Net premium", numeric: true, sortValue: (c) => c.premium, cell: (c) => <Rs v={c.premium} /> },
    { key: "gross", header: "Before costs", numeric: true, sortValue: (c) => c.gross, cell: (c) => <Rs v={c.gross} signed /> },
    { key: "costs", header: "Costs", numeric: true, sortValue: (c) => c.costs, cell: (c) => <Rs v={c.costs} /> },
    { key: "pnl", header: "After costs", numeric: true, sortValue: (c) => c.pnl, cell: (c) => <>{c.pnl > 0 ? "▲ " : c.pnl < 0 ? "▼ " : ""}<Rs v={c.pnl} signed />{c.open ? " (open)" : ""}</> },
  ];
  return <DataTable label="Each expiry cycle" columns={cols} rows={rows} rowKey={(c) => c.expiry} />;
}

function Trades({ rows }: { rows: OptBtTrade[] }) {
  const cols: Column<OptBtTrade>[] = [
    { key: "in", header: "Entered", rowHeader: true, sortValue: (t) => t.entry_t, cell: (t) => fmtDate(t.entry_t) },
    { key: "out", header: "Exited", sortValue: (t) => t.exit_t ?? "9999", cell: (t) => (t.exit_t ? fmtDate(t.exit_t) : "open") },
    { key: "held", header: "Days held", numeric: true, sortValue: (t) => t.held, cell: (t) => t.held },
    { key: "why", header: "Ended by", wrap: true, sortValue: (t) => t.why, cell: (t) => t.why },
    { key: "part", header: "Period", sortValue: (t) => t.part, cell: (t) => (t.part === "unseen" ? "unseen" : "built") },
    { key: "pnl", header: "After costs", numeric: true, sortValue: (t) => t.pnl, cell: (t) => <>{t.pnl > 0 ? "▲ " : t.pnl < 0 ? "▼ " : ""}<Rs v={t.pnl} signed /></> },
  ];
  return <DataTable label="Every trade" columns={cols} rows={rows} rowKey={(t) => `${t.entry_t}-${t.expiry}`} />;
}

/** options/backtest.EOD_NOTE: true of every result, so it is on the page from the first frame (it came with the sample and pushed the page down, Release 236). */
const EOD_NOTE = "End-of-day prices: entries and exits fill at the day's close. Not intraday.";

/** The verdict, the four checks, the numbers and the tables of one result. */
export function BtResult({ r }: { r: OptBtResult }) {
  const v = r.verdict, st = r.stats;
  const head = verdictLines(v.headline, v.verdict);
  return (
    <div className="k-stack" data-testid="options-bt-result">
      <section className="k-verdict-hero" aria-label="The verdict">
        <div className="k-stack">
          <div className="k-card-titlerow"><h2 className={`verdict-head ${v.verdict}`} data-testid="options-bt-verdict">{head.main}</h2><Info label="About the verdict: how it is decided">{HELP.verdict}</Info></div>
          {head.checks && <p className="k-small k-muted">{head.checks}</p>}
          <p className="k-lede">{v.summary}</p>
        </div>
        <Card label="Strength of evidence">
          <CardHead level={3} title="Strength of evidence" info={HELP.strength} infoLabel="About the strength of evidence" />
          <div className="dots" role="img" aria-label={checksLine(v.passed, v.total)}>
            {Array.from({ length: CHECKS }, (_, k) => <span key={k} className={k < v.passed ? "on" : k >= v.total ? "skip" : ""} />)}
          </div>
          <span className="k-small">{checksLine(v.passed, v.total)}</span>
        </Card>
      </section>
      <section className="k-checks" aria-label="The four checks">
        {[0, 1].map((col) => (
          <div key={col} className="k-checks-col">
            {v.checks.map((c, i) => (i % 2 === col ? <div key={c.id} className="k-checks-slot" data-i={i}><CheckCard c={c} cur="INR" capital={r.capital} account={c.id === "unseen" ? unseenAccount(r) : null} /></div> : null))}
          </div>
        ))}
      </section>
      <Equity r={r} />
      <StatRow label="The numbers">
        <Stat label="After costs" value={<Rs v={st.net} signed />} note={`${pct(st.ret)} of the ${money(r.capital, "INR")} set`} tone={st.net > 0 ? "up" : st.net < 0 ? "down" : undefined} />
        <Stat label="Trades" value={st.n} note={st.open ? `${st.open} still open` : `${st.win.toFixed(0)}% made money`} />
        <Stat label="Average trade" value={<Rs v={st.avg} signed />} />
        <Stat label="Worst fall" value={pct(-st.mdd)} note="from a peak in the curve" />
        <Stat label="Costs paid" value={<Rs v={st.costs} />} />
      </StatRow>
      <Card label="Costs">
        <CardHead level={3} title="Where the costs went" />
        <ul className="k-list">{r.costs.map((c) => <li key={c.key}>{c.label}: <Rs v={c.amount} /></li>)}</ul>
      </Card>
      <Card label="By expiry cycle"><CardHead level={3} title="By expiry cycle" /><Cycles rows={r.cycles} /></Card>
      <Card label="Every trade"><CardHead level={3} title="Every trade" /><Trades rows={r.trades} /></Card>
      <Card label="Notes">
        <CardHead level={3} title="What this does and doesn't cover" />
        <ul className="k-list">
          {r.notes.map((n) => <li key={n}>{n}</li>)}
          <li>Data: {r.source}, {fmtDate(r.range.from)} to {fmtDate(r.range.to)} ({r.range.days} trading days{r.missing_days ? `, ${r.missing_days} without a file` : ""}).</li>
        </ul>
      </Card>
    </div>
  );
}

export function OptionsBacktest() {
  const { me, notebooks, fail } = useApp();
  const feats = me?.plan_info?.features;
  const allowed = feats ? !!feats.options_backtest : true;
  const [s] = useState<OptionStrategy>(loadDraft);
  const today = useMemo(() => new Date(), []);
  const [start, setStart] = useState(iso(new Date(today.getTime() - 365 * DAY)));
  const [end, setEnd] = useState(iso(new Date(today.getTime() - DAY)));
  const [mode, setMode] = useState<"dte" | "weekday" | "signal">("dte");
  const [dte, setDte] = useState("3");
  const [weekday, setWeekday] = useState("3");
  const [nb, setNb] = useState("");
  const [hold, setHold] = useState("0");
  const [slip, setSlip] = useState("0.5");
  const [vixOn, setVixOn] = useState(false);
  const [vmin, setVmin] = useState("0");
  const [vmax, setVmax] = useState("20");
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState<OptBtProgress | null>(null);
  const [said, setSaid] = useState<string | null>(null);
  const [result, setResult] = useState<OptBtResult | null>(null);
  const [sample, setSample] = useState<{ result: OptBtResult; note?: string } | null>(null);
  const timer = useRef<number | null>(null);
  useEffect(() => () => { if (timer.current) window.clearTimeout(timer.current); }, []);
  useEffect(() => {
    if (allowed) return;
    api<{ result: OptBtResult; note?: string }>("/options/backtest/sample").then(setSample).catch(() => setSample(null));
  }, [allowed]);

  const dailyBooks = (notebooks ?? []).filter((n) => !n.tf || n.tf === "1d");
  const legs = s.legs.map((l) => `${l.side === "sell" ? "Sell" : "Buy"} ${l.lots ?? 1} × ${legWords(l, s.offsetUnit)}`);

  const run = async () => {
    setBusy(true); setSaid(null);
    try {
      let rules = null;
      if (mode === "signal") {
        if (!nb) { setSaid("Pick a notebook whose rules decide the entry days."); setBusy(false); return; }
        const book = await api<Notebook>(`/notebooks/${nb}`);
        rules = book.strategy;
      }
      const body = {
        strategy: { ...s, vix: vixOn ? { min: Number(vmin) || 0, max: Number(vmax) || 0 } : null },
        entry: { mode, dte: Number(dte) || 3, weekday: Number(weekday), ...(mode === "signal" ? { rules, notebook: nb, name: dailyBooks.find((n) => n.id === nb)?.name ?? "" } : {}) },
        exit: { hold: Number(hold) || 0 }, start, end, slip: Number(slip) || 0,
      };
      const ask = async () => {
        const got = await api<OptBtAnswer>("/options/backtest", { method: "POST", body });
        if (got.status === "done") { setResult(got.result); setProgress(null); setBusy(false); return; }
        setProgress(got.fetch); setSaid(got.status === "busy" ? got.message ?? null : null);
        timer.current = window.setTimeout(() => { ask().catch((e) => { setBusy(false); fail(e); }); }, 3000);
      };
      setResult(null);
      await ask();
    } catch (e) {
      setBusy(false); setProgress(null);
      if (e instanceof ApiError && e.status === 422) setSaid(e.message); else fail(e);
    }
  };

  const left = progress ? Math.max(0, progress.total - progress.done) : 0;
  return (
    <div className="k-stack" data-testid="options-backtest" data-plan-notes="own">
      <PageHeader title="Options backtest" lede="Your structure from the Options builder, tested on the exchange's end-of-day prices. Entries and exits fill at each day's close." />
      <Notice label="End-of-day prices">{EOD_NOTE}</Notice>
      {!allowed && (
        <PlanNote><span data-testid="options-bt-lock"><b>Options backtests are on the Pro plan.</b> Below is one sample result on made-up prices, to show what a backtest gives.</span></PlanNote>
      )}
      {allowed && (
        <Card label="The structure">
          <CardHead title="The structure" level={2} />
          <p className="k-small">{s.underlying} {s.exchange === "BFO" ? "(BSE)" : "(NSE)"}, {s.expiry === "month" ? "the monthly expiry" : s.expiry === "next" ? "the next expiry" : "the nearest expiry"}:</p>
          <ul className="k-list" data-testid="options-bt-legs">{legs.map((l, i) => <li key={i}>{l}</li>)}</ul>
          <p className="k-note">From the builder's "When it trades" card, on the combined premium: {limitWords(s.risk.stopType, s.risk.stop, "stop")} and {limitWords(s.risk.tgtType, s.risk.tgt, "target")}, checked at each day's close. <Link className="link" to="/options">Change the structure</Link></p>
          <form onSubmit={(e) => { e.preventDefault(); void run(); }} className="k-stack">
            <FormGrid>
              <Field label="From" type="date" value={start} onChange={(e) => setStart(e.target.value)} max={end} />
              <Field label="To" type="date" value={end} onChange={(e) => setEnd(e.target.value)} min={start} />
              <Field label="Slippage per leg" unit="%" type="number" min={0} max={10} step={0.1} value={slip} onChange={(e) => setSlip(e.target.value)} />
              <Field label="Most days held" optional hint="0: to expiry, or a target or stop" type="number" min={0} max={60} value={hold} onChange={(e) => setHold(e.target.value)} />
            </FormGrid>
            <Seg label="Enter" value={mode} onChange={(v) => setMode(v as typeof mode)}
              options={[{ value: "dte", label: "N days before expiry", short: "Before expiry" }, { value: "weekday", label: "On a weekday", short: "Weekday" }, { value: "signal", label: "On a notebook's signal", short: "Signal" }]} />
            {mode === "dte" && <FormGrid><Field label="Trading days before expiry" type="number" min={1} max={40} value={dte} onChange={(e) => setDte(e.target.value)} /></FormGrid>}
            {mode === "weekday" && <FormGrid><Field label="Weekday"><Select value={weekday} onChange={setWeekday} options={WEEKDAYS} label="Weekday" /></Field></FormGrid>}
            {mode === "signal" && (
              <FormGrid>
                <Field label="Notebook (daily candles)">
                  <Select value={nb} onChange={setNb} label="Notebook" options={[{ value: "", label: "Pick a notebook" }, ...dailyBooks.map((n) => ({ value: n.id, label: n.name }))]} />
                </Field>
              </FormGrid>
            )}
            <label className="k-check"><input type="checkbox" checked={vixOn} onChange={(e) => setVixOn(e.target.checked)} /> Enter only while India VIX is inside a band</label>
            {vixOn && (
              <FormGrid>
                <Field label="VIX at least" type="number" min={0} value={vmin} onChange={(e) => setVmin(e.target.value)} />
                <Field label="VIX at most" type="number" min={0} value={vmax} onChange={(e) => setVmax(e.target.value)} />
              </FormGrid>
            )}
            <Notice label="The builder's times"><span data-testid="options-bt-times">{backtestTimesNote(s, Number(hold) || 0)}</span></Notice>
            <FormActions><button className="btn" type="submit" disabled={busy} data-testid="options-bt-run">{busy ? "Working…" : "Run the backtest"}</button></FormActions>
          </form>
          {progress && (
            <Notice label="Reading the prices" role="status">
              <span data-testid="options-bt-progress">Reading the exchange's files for {progress.name}: {progress.done} of {progress.total} days{left ? `, about ${Math.max(1, Math.round(progress.eta_s / 60))} min left` : ""}. They are kept, so the next backtest on these days starts at once.</span>
            </Notice>
          )}
          {said && <Notice tone="warn" label="Backtest">{said}</Notice>}
        </Card>
      )}
      {result && <BtResult r={result} />}
      {!allowed && sample && (
        <>
          <Badge tone="plain">Sample</Badge>
          {sample.note && <p className="k-note">{sample.note}</p>}
          <BtResult r={sample.result} />
        </>
      )}
      <p className="k-note">Past prices describe what a structure did, not what it will do. Margin isn't modelled: the figures are rupees of profit and loss.</p>
    </div>
  );
}
