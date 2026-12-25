import { useEffect, useMemo, useRef, useState } from "react";
import { api, ApiError } from "../lib/api";
import { useApp } from "../lib/app";
import { fmtDate, money, pct } from "../lib/format";
import { moneyCompact } from "../lib/chartFormat";
import { USD_INR_FALLBACK } from "../lib/currency";
import { checksLine, checkTone } from "../lib/tradeUi";
import type { Region } from "../lib/research";
import { XYChart } from "../components/Charts";
import { DemergerNote, type DemergerSaid } from "../components/DemergerNote";
import {
  Badge, Card, CardHead, ChartFrame, DataTable, Disclosure, Field, FactTable, FieldGroup, Notice, PlanNote, Seg, Select, Stat, StatRow, type Column,
} from "../components/kit";

/* feat118: "Backtest this screen". A formula screen (typed, saved or ready-made) run as a rebalanced equal-weight basket on past prices, after
 * Indian costs, with the bt114 tax estimate and the "skill or luck?" checks. Loaded only when the button is pressed (its own chunk), so
 * neither the landing page nor the Formula view's first load carries it. Facts about what a rule did; never advice. */

interface Limits { per_day: number | null; years: number | null; quarterly: boolean }
interface PlanInfo {
  limits: Limits; used: number; left: number | null; plan: string; testable: string[]; rank_extra: Record<string, string>; universe: number;
  default_cap: number; max_cap: number; caveats: string[]; lag_days: number; benchmarks: Record<Region, { name: string; kind: string }>;
}
interface Check { id: string; title: string; status: "pass" | "warn" | "fail" | "skip"; detail: string; data?: Record<string, any> }  // eslint-disable-line @typescript-eslint/no-explicit-any
interface Holding { date: string; signal: string; matches: number; cash: number; holdings: [string, number][]; entered: string[]; exited: string[] }
interface Result {
  spec: { region: Region; formula: string; every: "month" | "quarter"; cap: number; years: number; rank_by: string; rank_desc: boolean; capital: number; brokerage: number; slip: number };
  range: { from: string; to: string; unseen_from: string };
  stats: {
    capital: number; end: number; ret: number; cagr: number | null; mdd: number; vol: number | null; turnover: number | null; costs: number; tax: number | null; kept: number;
    kept_cagr: number | null; bench_ret: number; bench_cagr: number | null; bench_mdd: number; bench_vol: number | null; years: number; closed: number; open: number;
    rebalances: number; avg_held: number | null; empty: number;
  };
  series: { t: string[]; equity: number[]; bench: number[] };
  bench: { name: string; kind: string };
  costs: { key: string; label: string; amount: number }[];
  tax: { amount: number | null; note: string; steps: string[]; years: unknown[] };
  holdings: Holding[]; names: Record<string, string>;
  data: { universe: number; read: number; as_of: string; lag_days: number; fund_fields: string[]; indicators: string[] };
  verdict: { verdict: string; headline: string; summary: string; checks: Check[]; passed: number; total: number };
  caveats: string[]; took: number; demerger_note?: DemergerSaid | null;
}
interface Started { job?: string; result?: Result; cached?: boolean }
interface Status { state: "running" | "done" | "error"; progress: { phase: string; done: number; total: number }; result: Result | null; error: string | null }

const STATUS_NAME: Record<Check["status"], string> = { pass: "Passed", warn: "Warning", fail: "Failed", skip: "Not run" };

/** Money with its other-currency figure beside it (house rule): rupees with dollars for India, dollars with rupees for the US. */
function Amt({ v, region, signed = false }: { v: number; region: Region; signed?: boolean }) {
  const [own, other] = region === "IN" ? [money(v, "INR", 0), money(v / USD_INR_FALLBACK, "USD", 0)] : [money(v, "USD", 0), money(v * USD_INR_FALLBACK, "INR", 0)];
  const cls = !signed || v === 0 ? "" : v > 0 ? "up" : "down";
  return <span className={cls}>{signed && v > 0 ? "+" : ""}{own} (about {other})</span>;
}

const updown = (v: number) => (v > 0 ? "up" : v < 0 ? "down" : "");

export function ScreenBacktest({ region, formula, fields, labels, name }: { region: Region; formula: string; fields: string[]; labels: Record<string, string>; name?: string }) {
  const { fail } = useApp();
  const [plan, setPlan] = useState<PlanInfo | null>(null);
  const [every, setEvery] = useState<"month" | "quarter">("month");
  const [cap, setCap] = useState("30");
  const [years, setYears] = useState("5");
  const [rank, setRank] = useState("traded_value");
  const [desc, setDesc] = useState(true);
  const [capital, setCapital] = useState(region === "IN" ? "1000000" : "10000");
  const [brokerage, setBrokerage] = useState(region === "IN" ? "20" : "0");
  const [slip, setSlip] = useState("0.05");
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState<Status["progress"] | null>(null);
  const [said, setSaid] = useState<string | null>(null);
  const [result, setResult] = useState<Result | null>(null);
  const timer = useRef<number | null>(null);
  useEffect(() => () => { if (timer.current) window.clearTimeout(timer.current); }, []);
  useEffect(() => { setCapital(region === "IN" ? "1000000" : "10000"); setBrokerage(region === "IN" ? "20" : "0"); }, [region]);
  const loadPlan = () => api<PlanInfo>("/research/formula/backtest/plan").then((p) => {
    setPlan(p);
    setYears((y) => String(p.limits.years != null ? Math.min(Number(y), p.limits.years) : Math.max(Number(y), 10)));
  }).catch(fail);
  useEffect(() => { void loadPlan(); /* eslint-disable-next-line react-hooks/exhaustive-deps */ }, []);

  const bad = useMemo(() => (plan ? fields.filter((f) => !plan.testable.includes(f)) : []), [plan, fields]);
  const rankOptions = useMemo(() => [{ value: "traded_value", label: plan?.rank_extra.traded_value ?? "Traded value (20-day average)" },
    ...fields.filter((f) => plan?.testable.includes(f)).map((f) => ({ value: f, label: labels[f] ?? f }))], [plan, fields, labels]);
  const lim = plan?.limits;
  const yearOptions = [1, 3, 5, 7, 10, 15].filter((y) => lim?.years == null || y <= lim.years).map((y) => ({ value: String(y), label: `${y} year${y === 1 ? "" : "s"}` }));
  const out = lim?.per_day != null && plan!.left === 0;

  const finish = (r: Result) => { setResult(r); setBusy(false); setProgress(null); void loadPlan(); };
  const poll = (job: string) => {
    api<Status>(`/research/formula/backtest/${job}`).then((s) => {
      if (s.state === "running") { setProgress(s.progress); timer.current = window.setTimeout(() => poll(job), 2000); return; }
      if (s.state === "done" && s.result) { finish(s.result); return; }
      setBusy(false); setProgress(null); setSaid(s.error ?? "The test could not be finished. Try again in a minute.");
    }).catch((e) => { setBusy(false); setProgress(null); fail(e); });
  };
  const run = async () => {
    setBusy(true); setSaid(null); setResult(null);
    try {
      const got = await api<Started>("/research/formula/backtest", {
        method: "POST",
        body: { region, formula, every, cap: Number(cap) || 30, years: Number(years) || 5, rank_by: rank, rank_desc: desc, capital: Number(capital) || undefined,
          brokerage: Number(brokerage) || 0, slip: Number(slip) || 0, name: name ?? "" },
      });
      if (got.result) { finish(got.result); return; }
      if (got.job) { setProgress({ phase: "starting", done: 0, total: 0 }); poll(got.job); }
    } catch (e) {
      setBusy(false); setProgress(null);
      if (e instanceof ApiError && [400, 402, 429].includes(e.status)) { setSaid(e.message); void loadPlan(); } else fail(e);
    }
  };

  const phase = progress?.phase === "prices" ? `Reading prices: ${progress.done} of ${progress.total} companies` : progress?.phase === "running" ? "Running the basket month by month" : "Starting";
  return (
    <div className="k-stack" data-testid="screen-backtest">
      <Card label="Backtest this screen">
        <CardHead title="Backtest this screen" level={2} info={<>Your screen's rule run through past years: at each rebalance the screen is read again from what was known the day before, the
          matches are held in equal weight, and every trade pays Indian costs. Past results of a rule, after costs; not a recommendation.</>} infoLabel="About backtesting a screen" />
        <p className="k-small"><code>{formula}</code></p>
        {bad.length > 0 && (
          <Notice tone="warn" label="Can't be tested">
            <span data-testid="screen-bt-refused">Past values of {bad.map((f) => labels[f] ?? f).join(", ")} aren't kept, so this screen can't be tested without looking ahead (using today's value on a past day).
              Price indicators, sales growth 3Y, net margin and EBITDA margin can be tested.</span>
          </Notice>
        )}
        {bad.length === 0 && (
          <form className="k-sform" aria-label="Backtest settings" onSubmit={(e) => { e.preventDefault(); void run(); }}>
            <div className="k-sform-row">
              <FieldGroup label="Rebalance" quietLabel>
                <Seg label="Rebalance" value={every} onChange={(v) => setEvery(v as "month" | "quarter")}
                  options={[{ value: "month", label: "Monthly" }, { value: "quarter", label: "Quarterly" }]} />
              </FieldGroup>
              <Field label="Holdings (at most)" inputMode="numeric" value={cap} maxLength={2} onChange={(e) => setCap(e.target.value.replace(/\D/g, ""))}
                hint={`Equal weight; up to ${plan?.max_cap ?? 50}`} />
              <Select label="Cut to the top holdings by" value={rank} onChange={setRank} options={rankOptions} />
              <FieldGroup label="Order" quietLabel>
                <Seg label="Order" value={desc ? "high" : "low"} onChange={(v) => setDesc(v === "high")} options={[{ value: "high", label: "Highest first" }, { value: "low", label: "Lowest first" }]} />
              </FieldGroup>
              <Select label="Period" value={years} onChange={setYears} options={yearOptions.length ? yearOptions : [{ value: "5", label: "5 years" }]} />
              <Field label={`Starting amount (${region === "IN" ? "₹" : "$"})`} inputMode="numeric" value={capital} onChange={(e) => setCapital(e.target.value.replace(/[^\d.]/g, ""))} />
            </div>
            <Disclosure summary={<span>Costs</span>} testId="screen-bt-costs">
              <div className="k-sform-row">
                <Field label={`Brokerage per order (${region === "IN" ? "₹" : "$"})`} inputMode="decimal" value={brokerage} onChange={(e) => setBrokerage(e.target.value.replace(/[^\d.]/g, ""))} />
                <Field label="Slippage on each fill (%)" inputMode="decimal" value={slip} onChange={(e) => setSlip(e.target.value.replace(/[^\d.]/g, ""))} />
              </div>
              <p className="k-note">{region === "IN" ? "STT, stamp duty, exchange and SEBI fees, GST and the depository charge on a sale are the Indian cost model's, at today's rates." : "SEC and FINRA fees on sales are the US cost model's, at today's rates."}</p>
            </Disclosure>
            <div className="k-sform-acts">
              <button className="btn" type="submit" disabled={busy || out || !plan}>{busy ? "Testing…" : "Run the backtest"}</button>
              {plan && <span className="k-note" data-testid="screen-bt-left">
                {plan.limits.per_day == null ? `${plan.plan} plan: no daily limit.` : `${plan.left} of ${plan.limits.per_day} screen backtest${plan.limits.per_day === 1 ? "" : "s"} left today (${plan.plan} plan).`}</span>}
            </div>
          </form>
        )}
        {lim && !lim.quarterly && <PlanNote plan="basic">Quarterly rebalancing and tests over {lim.years ? `more than ${lim.years} years` : "longer periods"} are on the Basic plan; Pro tests the full history and has no daily limit.</PlanNote>}
        {out && <PlanNote plan={plan!.plan === "Free" ? "basic" : "pro"}>You've used all {plan!.limits.per_day} screen backtest{plan!.limits.per_day === 1 ? "" : "s"} today on the {plan!.plan} plan. The count starts again at midnight India time.{plan!.plan === "Free" ? " Basic gives 10 a day." : " Pro has no limit."}</PlanNote>}
        {said && <Notice tone="warn"><span data-testid="screen-bt-said">{said}</span></Notice>}
        {busy && <p className="k-note" role="status" data-testid="screen-bt-progress">{phase}…</p>}
      </Card>
      {result && <BtResult r={result} />}
    </div>
  );
}

function BtResult({ r }: { r: Result }) {
  const region = r.spec.region, st = r.stats, v = r.verdict;
  const splitAt = Math.max(0, r.series.t.findIndex((d) => d >= r.range.unseen_from));
  const cols: Column<Holding>[] = [
    { key: "date", header: "Rebalance day", rowHeader: true, sortValue: (h) => h.date, cell: (h) => fmtDate(h.date) },
    { key: "n", header: "Held", numeric: true, sortValue: (h) => h.holdings.length, cell: (h) => h.holdings.length },
    { key: "matches", header: "Matches", numeric: true, sortValue: (h) => h.matches, cell: (h) => h.matches },
    { key: "in", header: "Added", numeric: true, sortValue: (h) => h.entered.length, cell: (h) => h.entered.length },
    { key: "out", header: "Dropped", numeric: true, sortValue: (h) => h.exited.length, cell: (h) => h.exited.length },
  ];
  const bpct = (x: number | null) => (x == null ? "–" : pct(x));
  return (
    <div className="k-stack" data-testid="screen-bt-result">
      <Notice label="Past results">
        <span>Past results of a rule, after costs; not a recommendation. Prices only: the basket and {r.bench.name} are {r.bench.kind} returns, with no dividends added to either.
          Tested on the {r.data.read} of the {r.data.universe} largest companies today whose prices could be read.</span>
      </Notice>
      <section className="k-verdict-hero" aria-label="The verdict">
        <div className="k-stack">
          <h2 className={`verdict-head ${v.verdict}`} data-testid="screen-bt-verdict">{v.headline}</h2>
          <p className="k-small k-muted">{checksLine(v.passed, v.total)}</p>
          <p className="k-lede">{v.summary}</p>
          <DemergerNote note={r.demerger_note} />
        </div>
      </section>
      <section className="k-checks" aria-label="The checks">
        {v.checks.map((c) => (
          <Card key={c.id} label={c.title}>
            <CardHead level={3} title={c.title} />
            <div className="k-row"><Badge tone={checkTone(c.status)}>{STATUS_NAME[c.status]}</Badge></div>
            {c.id === "unseen" && c.data && (
              <p className="k-small">Built on {c.data.built_from}–{c.data.built_to}: <span className={updown(c.data.built_ret)}>{c.data.built_ret >= 0 ? "▲" : "▼"} {pct(c.data.built_ret)}</span>.
                {" "}Unseen {c.data.unseen_from}–{c.data.unseen_to}: <span className={updown(c.data.unseen_ret)}>{c.data.unseen_ret >= 0 ? "▲" : "▼"} {pct(c.data.unseen_ret)}</span>
                {c.data.hold != null && <> against <span className={updown(c.data.hold)}>{pct(c.data.hold)}</span> for {r.bench.name}</>}.</p>
            )}
            {c.id === "nearby" && c.data && <NearbyGrid d={c.data} />}
            {c.id === "excess" && c.data?.years && <YearTable years={c.data.years as Record<string, [number, number]>} bench={r.bench.name} />}
            <p className="k-small k-muted">{c.detail}</p>
          </Card>
        ))}
      </section>
      <ChartFrame title={`Account value against ${r.bench.name}, after costs`} label="Account value" actions={<span className="k-note">{money(st.capital, region === "IN" ? "INR" : "USD", 0)} start</span>}>
        <XYChart ariaLabel={`Account value of the basket and ${r.bench.name} over the test, with the unseen part shaded`} times={r.series.t} height={260} split={splitAt}
          format={(x) => money(x, region === "IN" ? "INR" : "USD", 0)} axisFormat={(x) => moneyCompact(x, region === "IN" ? "INR" : "USD")} refs={[{ v: st.capital }]}
          series={[{ id: "basket", label: "Basket, after costs", values: r.series.equity, color: "var(--ink)", width: 2 },
            { id: "bench", label: `${r.bench.name} (${r.bench.kind})`, values: r.series.bench, color: "var(--series-2)", width: 2, dash: "4 3" }]} />
      </ChartFrame>
      <StatRow label="The numbers">
        <Stat label="CAGR after costs" value={bpct(st.cagr)} note={`${pct(st.ret)} in ${st.years.toFixed(1)} years`} tone={st.cagr == null ? undefined : st.cagr > 0 ? "up" : "down"} />
        <Stat label={`${r.bench.name} CAGR`} value={bpct(st.bench_cagr)} note={`${pct(st.bench_ret)}, ${r.bench.kind}`} />
        <Stat label="Worst fall" value={pct(-st.mdd)} note={`${r.bench.name}: ${pct(-st.bench_mdd)}`} />
        <Stat label="Volatility" value={st.vol == null ? "–" : `${st.vol.toFixed(1)}% a year`} note={`${r.bench.name}: ${st.bench_vol == null ? "–" : `${st.bench_vol.toFixed(1)}%`}`} />
        <Stat label="Turnover" value={st.turnover == null ? "–" : `${st.turnover.toFixed(0)}% a year`} note={`${st.rebalances} rebalances, ${st.avg_held ?? 0} held on average`} />
      </StatRow>
      <Card label="What you'd keep">
        <CardHead level={3} title="What you'd keep" />
        <FactTable label="Result, costs and tax" itemHead="Item" figureHead="Amount" numeric rows={[
          { id: "end", k: "Account value after costs", v: <Amt v={st.end} region={region} /> },
          ...r.costs.map((c) => ({ id: c.key, k: c.label, v: <Amt v={c.amount} region={region} /> })),
          { id: "costs", k: <b>Costs paid</b>, v: <b><Amt v={st.costs} region={region} /></b> },
          ...(st.tax != null ? [{ id: "tax", k: "Tax estimate", v: <Amt v={st.tax} region={region} /> }] : []),
          { id: "kept", k: <b>{st.tax != null ? "In your pocket" : "After costs"}</b>, v: <b className={updown(st.kept - st.capital)}><Amt v={st.kept} region={region} /></b> },
        ]} />
        <p className="k-note">{r.tax.note}</p>
        {r.tax.steps.length > 0 && <Disclosure summary={<span>How the tax estimate was worked out</span>} testId="screen-bt-tax-steps"><ul className="k-list k-small">{r.tax.steps.map((s, i) => <li key={i}>{s}</li>)}</ul></Disclosure>}
      </Card>
      <Card label="Holdings at each rebalance">
        <CardHead level={3} title="Holdings at each rebalance" actions={<span className="k-note">{r.holdings.length} rebalances; open a row for the names</span>} />
        <DataTable label="Holdings at each rebalance" rows={r.holdings} rowKey={(h) => h.date} columns={cols} empty="No rebalance in this period."
          detail={{ label: "Names", render: (h) => (
            <div className="k-small" data-testid="screen-bt-names">
              <p className="k-note">The screen was read on {fmtDate(h.signal)}; filled at the open of {fmtDate(h.date)}.</p>
              {h.holdings.length === 0 ? <p>No company met the screen: the account stayed in cash.</p>
                : <ul className="k-list">{h.holdings.map(([s, w]) => <li key={s}>{r.names[s] ?? s} <span className="k-note">{s} · {w.toFixed(1)}%</span>{h.entered.includes(s) ? " · added" : ""}</li>)}</ul>}
              {h.exited.length > 0 && <p className="k-note">Dropped: {h.exited.map((s) => r.names[s] ?? s).join(", ")}</p>}
            </div>) }} />
      </Card>
      <Card label="What this does and doesn't cover">
        <CardHead level={3} title="What this does and doesn't cover" />
        <ul className="k-list" data-testid="screen-bt-caveats">
          {r.caveats.map((c) => <li key={c}>{c}</li>)}
          <li>Prices as of {fmtDate(r.data.as_of)}; {r.data.read} of {r.data.universe} companies read{r.data.fund_fields.length ? `; annual-statement fields count ${r.data.lag_days} days after a year ends unless a filing date is stored` : ""}. Test period {fmtDate(r.range.from)} to {fmtDate(r.range.to)}; the shaded part of the chart is the unseen part.</li>
        </ul>
      </Card>
    </div>
  );
}

function NearbyGrid({ d }: { d: Record<string, any> }) {  // eslint-disable-line @typescript-eslint/no-explicit-any
  const rows = (d.rows as number[]).map((sh, i) => ({ sh, cells: d.grid[i] as (number | null)[] }));
  const cols: Column<(typeof rows)[number]>[] = [
    { key: "sh", header: String(d.row_label), rowHeader: true, sortValue: (x) => x.sh, cell: (x) => (x.sh === 0 ? "Same day" : `${x.sh} later`) },
    ...(d.cols as number[]).map((c, j): Column<(typeof rows)[number]> => ({
      key: `c${c}`, header: `${c} holdings`, numeric: true, sortValue: (x) => x.cells[j], cell: (x) => {
        const v = x.cells[j];
        return v == null ? "–" : <span className={updown(v)}>{v > 0 ? "▲ " : v < 0 ? "▼ " : ""}{pct(v)}{x.sh === 0 && j === d.yours[1] ? " (yours)" : ""}</span>;
      },
    })),
  ];
  return (
    <>
      <DataTable label={`${d.cell}, for ${d.total} nearby settings`} rows={rows} rowKey={(x) => String(x.sh)} columns={cols} />
      <p className="k-note">{String(d.cell)} (a plus sign means ahead of the benchmark).</p>
    </>
  );
}

function YearTable({ years, bench }: { years: Record<string, [number, number]>; bench: string }) {
  const rows = Object.entries(years).map(([y, [a, b]]) => ({ y, a, b }));
  const cols: Column<(typeof rows)[number]>[] = [
    { key: "y", header: "Year", rowHeader: true, sortValue: (x) => x.y, cell: (x) => x.y },
    { key: "a", header: "Basket", numeric: true, sortValue: (x) => x.a, cell: (x) => <span className={updown(x.a)}>{x.a > 0 ? "▲ " : x.a < 0 ? "▼ " : ""}{pct(x.a)}</span> },
    { key: "b", header: bench, numeric: true, sortValue: (x) => x.b, cell: (x) => <span className={updown(x.b)}>{x.b > 0 ? "▲ " : x.b < 0 ? "▼ " : ""}{pct(x.b)}</span> },
    { key: "d", header: "Difference", numeric: true, sortValue: (x) => x.a - x.b, cell: (x) => <span className={updown(x.a - x.b)}>{x.a - x.b > 0 ? "▲ " : x.a - x.b < 0 ? "▼ " : ""}{pct(x.a - x.b)}</span> },
  ];
  return <DataTable label="Calendar years against the benchmark" rows={rows} rowKey={(x) => x.y} columns={cols} />;
}

export default ScreenBacktest;
