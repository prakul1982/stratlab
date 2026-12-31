import { useEffect, useMemo, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { api, ApiError } from "../lib/api";
import { useApp } from "../lib/app";
import { fmtDate, money, pct, signCls, workedLines } from "../lib/format";
import { USD_INR_FALLBACK } from "../lib/currency";
import { REGION_NAME, type Region } from "../lib/research";
import { TYPED, useViewState } from "../lib/viewState";
import { bodyOf, firstDay, planYears, SETTINGS, yearRows, type BtCompany, type BtHolding, type BtPlan, type BtResult, type Settings, type YearRow } from "../lib/screenBt";
import { DemergerNote } from "../components/DemergerNote";
import { DataTable, FactTable, Notice, PlanNote, Skeleton, type Column } from "../components/kit";
import { Behind, BehindPart, ColumnPick, FilterBar, filterChips, FindBox, HowMade, Pick, shownColumns, type BehindRow } from "../components/viz";
import { BtPicture } from "../components/screenbt/BtPicture";
import "../components/screenbt/screenbt.css";

/* feat118: "Backtest this screen". A formula screen (typed, saved or ready-made) run as a rebalanced equal-weight basket on past prices, after
 * Indian costs, with the bt114 tax estimate and the "skill or luck?" checks. Loaded only when the Backtest view is opened (its own chunk), so
 * neither the landing page nor the Formula view's first load carries it. Facts about what a rule did; never advice.
 * Release 241 (picture 73; the owner: "put everything", "the run again and the reset button are looking very weird"): the settings in one row with Run again and
 * Reset right after the last of them, the test drawn, and every table closed under it. Any date, any number held, any gap and any cost can be typed. */

interface Started { job?: string; result?: BtResult; cached?: boolean }
interface Status { state: "running" | "done" | "error"; progress: { phase: string; done: number; total: number }; result: BtResult | null; error: string | null }

const VIEW = { ...SETTINGS, vs: "bench", show: "value", cost: "in", has: "", cols: "" };
const ALLOWED = {
  every: ["week", "month", "quarter", "half", "year", TYPED], hold: ["5", "10", "20", "30", "50", "100", TYPED], order: ["high", "low"], period: ["", "1", "3", "5", "7", "10", "15", TYPED], on: ["0", "1", "5", "10", TYPED],
  money: ["", "10000", "50000", "100000", "500000", "1000000", "10000000", TYPED], fee: ["", "0", "1", "5", "10", "20", TYPED], slip: ["0", "0.05", "0.1", "0.25", "0.5", "1", TYPED],
  vs: ["bench", "all", "both"], show: ["value", "change", "fall"], cost: ["in", "out"],
};
const KEYS = Object.keys(SETTINGS) as (keyof Settings)[];
const wide = (v: number): CSSProperties => ({ width: `${v}%` });
// the last answer, kept while the person looks at the formula and comes back: one, for the screen it was run for
let last: { key: string; result: BtResult; sent: string } | null = null;

/** Money with its other-currency figure beside it (house rule): rupees with dollars for India, dollars with rupees for the US. */
function Amt({ v, region }: { v: number; region: Region }) {
  const [own, other] = region === "IN" ? [money(v, "INR", 0), money(v / USD_INR_FALLBACK, "USD", 0)] : [money(v, "USD", 0), money(v * USD_INR_FALLBACK, "INR", 0)];
  return <span>{own} (about {other})</span>;
}

export function ScreenBacktest({ region, formula, fields, labels, name, left }: { region: Region; formula: string; fields: string[]; labels: Record<string, string>; name?: string;
  /** the filters that a formula has no field for, so this test leaves them out */ left?: string[] }) {
  const { fail } = useApp();
  const key = `${region}|${formula}`, was = last?.key === key ? last : null;
  const v = useViewState("screen-bt", VIEW, ALLOWED, ["has"]), s = v.view;
  const [plan, setPlan] = useState<BtPlan | null>(null);
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState<Status["progress"] | null>(null);
  const [said, setSaid] = useState<string | null>(null);
  const [result, setResult] = useState<BtResult | null>(was?.result ?? null);
  const [ran, setRan] = useState(was?.sent ?? "");
  const timer = useRef<number | null>(null);
  useEffect(() => () => { if (timer.current) window.clearTimeout(timer.current); }, []);
  const loadPlan = () => api<BtPlan>("/research/formula/backtest/plan").then(setPlan).catch(fail);
  useEffect(() => { void loadPlan(); /* eslint-disable-next-line react-hooks/exhaustive-deps */ }, []);

  const bad = useMemo(() => (plan ? fields.filter((f) => !plan.testable.includes(f)) : []), [plan, fields]);
  const ranks = useMemo(() => [{ value: "traded_value", label: "Traded value" }, ...fields.filter((f) => plan?.testable.includes(f)).map((f) => ({ value: f, label: labels[f] ?? f }))], [plan, fields, labels]);
  const lim = plan?.limits, days = plan?.days[region], india = region === "IN", cur = india ? "INR" : "USD", unit = india ? "₹" : "$";
  const body = bodyOf(s, { region, formula, name, limits: lim, ranks: ranks.map((x) => x.value) }), sent = JSON.stringify(body);
  const out = !!lim && lim.per_day != null && plan!.left === 0, changed = !result || sent !== ran, set = KEYS.filter((k) => s[k] !== SETTINGS[k]);
  const put = (k: keyof typeof VIEW) => (x: string) => v.set({ [k]: x });

  const finish = (r: BtResult, asked: string) => { last = { key, result: r, sent: asked }; setResult(r); setRan(asked); setBusy(false); setProgress(null); void loadPlan(); };
  const poll = (job: string, asked: string) => {
    api<Status>(`/research/formula/backtest/${job}`).then((x) => {
      if (x.state === "running") { setProgress(x.progress); timer.current = window.setTimeout(() => poll(job, asked), 2000); return; }
      if (x.state === "done" && x.result) { finish(x.result, asked); return; }
      setBusy(false); setProgress(null); setSaid(x.error ?? "The test could not be finished. Try again in a minute.");
    }).catch((e) => { setBusy(false); setProgress(null); fail(e); });
  };
  const run = async () => {
    setBusy(true); setSaid(null);
    try {
      const got = await api<Started>("/research/formula/backtest", { method: "POST", body });
      if (got.result) { finish(got.result, sent); return; }
      if (got.job) { setProgress({ phase: "starting", done: 0, total: 0 }); poll(got.job, sent); }
    } catch (e) {
      setBusy(false); setProgress(null);
      if (e instanceof ApiError && [400, 402, 429].includes(e.status)) { setSaid(e.message); void loadPlan(); } else fail(e);
    }
  };

  const amount = (n: number) => ({ value: String(n), label: money(n, cur, 0) });
  const basic = (words: string) => (lim && !lim.quarterly ? `${words} (Basic plan)` : words);
  const years = [1, 3, 5, 7, 10, 15].filter((y) => (lim?.years == null || y <= lim.years) && !(india && y > 10));       // India's daily prices go ten years back
  const opt = {
    every: [{ value: "week", label: basic("Weekly") }, { value: "month", label: "Monthly" }, { value: "quarter", label: basic("Quarterly") }, { value: "half", label: basic("Twice a year") }, { value: "year", label: basic("Yearly") }],
    hold: ALLOWED.hold.slice(0, -1).map((x) => ({ value: x, label: x })),
    order: [{ value: "high", label: "Highest first" }, { value: "low", label: "Lowest first" }],
    on: [{ value: "0", label: "First trading day" }, ...["1", "5", "10"].map((x) => ({ value: x, label: `${x} trading day${x === "1" ? "" : "s"} later` }))],
    money: [{ ...amount(india ? 1_000_000 : 10_000), value: "" }, ...(india ? [100_000, 500_000, 10_000_000] : [50_000, 100_000]).map(amount)],
    fee: [{ ...amount(india ? 20 : 0), value: "" }, ...(india ? [0, 10] : [1, 5]).map(amount)],
    slip: ALLOWED.slip.slice(0, -1).map((x) => ({ value: x, label: `${x}%` })),
  };
  const more = [
    { name: "Which companies, and when", children: <>
      <Pick label="Rank by" value={body.rank_by} options={ranks} fallback="traded_value" onChange={put("rank")} testId="bt-rank" />
      <Pick label="Order" value={s.order} options={opt.order} fallback="high" onChange={put("order")} testId="bt-order" />
      <Pick label="On" value={s.on} options={opt.on} fallback="0" onChange={put("on")} testId="bt-on" custom={{ kind: "number", step: 1, unit: "trading days later", min: 1, max: plan?.max_shift ?? 15 }} /></> },
    { name: "Money and costs", children: <>
      <Pick label="Starting amount" value={s.money} options={opt.money} fallback="" onChange={put("money")} testId="bt-money" custom={{ kind: "number", unit, min: 10_000, max: 1_000_000_000 }} />
      <Pick label="Brokerage an order" value={s.fee} options={opt.fee} fallback="" onChange={put("fee")} testId="bt-fee" custom={{ kind: "number", unit, min: 0, max: 1000 }} />
      <Pick label="Slippage" value={s.slip} options={opt.slip} fallback="0.05" onChange={put("slip")} testId="bt-slip" custom={{ kind: "number", unit: "%", min: 0, max: 5 }} /></> },
  ];
  const chip = (k: keyof Settings, label: string, options: { value: string; label: string }[], u?: string) => ({ label, value: s[k] || (SETTINGS[k] ? s[k] : ""), fallback: SETTINGS[k], options, unit: u, onRemove: () => v.set({ [k]: SETTINGS[k] }) });
  const chips = filterChips([{ label: "Rank by", value: body.rank_by, fallback: "traded_value", options: ranks, onRemove: () => v.set({ rank: SETTINGS.rank }) }, chip("order", "Order", opt.order), chip("on", "On", opt.on, "trading days later"), chip("money", "Starting amount", opt.money, unit), chip("fee", "Brokerage an order", opt.fee, unit), chip("slip", "Slippage", opt.slip, "%")]);

  if (!plan) return <div className="k-stack" data-testid="screen-backtest"><div className="viz-filters bt-hold" /><section className="k-card"><div className="bt-wait"><Skeleton label="Opening the backtest" lines={4} /></div></section></div>;
  if (bad.length > 0) return (
    <div className="k-stack" data-testid="screen-backtest">
      <Notice tone="warn" label="Can't be tested">
        <span data-testid="screen-bt-refused">Past values of {bad.map((f) => labels[f] ?? f).join(", ")} aren't kept, so this screen can't be tested without looking ahead (using today's value on a past day).
          Price indicators, sales growth 3Y, net margin and EBITDA margin can be tested.</span>
      </Notice>
    </div>);
  const phase = progress?.phase === "prices" ? `Reading prices: ${progress.done} of ${progress.total} companies` : progress?.phase === "running" ? "Running the basket, one rebalance at a time" : "Starting";
  const count = lim!.per_day == null ? `${plan.plan} plan: no daily limit.` : `${plan.left} of ${lim!.per_day} screen backtest${lim!.per_day === 1 ? "" : "s"} left today (${plan.plan} plan).`;
  return (
    <div className="k-stack" data-testid="screen-backtest">
      <div className="bt-set">{/* not a form: what is typed under "Custom…" is a form of its own, and one inside another sends the page away */}
        <FilterBar label="Backtest settings" more={more} moreName="More settings" moreSet={chips.length} chips={chips}
          act={<span className="bt-acts">
            <button className={`btn${changed ? "" : " quiet"}`} type="button" onClick={() => void run()} disabled={busy || out} data-testid="bt-run">{busy ? "Testing…" : result ? "Run again" : "Run the backtest"}</button>
            {set.length > 0 && <button type="button" className="viz-reset" onClick={() => v.reset(KEYS)}>Reset</button>}
          </span>}>
          <Pick label="Rebalance" value={s.every} options={opt.every} fallback="month" onChange={put("every")} testId="bt-every" custom={{ kind: "days", min: 1, max: plan.max_gap }} />
          <Pick label="Hold at most" value={s.hold} options={opt.hold} fallback="30" onChange={put("hold")} testId="bt-hold" custom={{ kind: "number", step: 1, unit: "companies", min: 1, max: plan.max_cap }} />
          <Pick label="Period" value={s.period || String(planYears(lim))} options={years.map((y) => ({ value: String(y), label: `${y} year${y === 1 ? "" : "s"}` }))} fallback={String(planYears(lim))} testId="bt-period"
            onChange={(x) => v.set({ period: x === String(planYears(lim)) ? "" : x })} custom={{ kind: "dates", min: firstDay(days!, lim!.years), max: days!.to }} />
        </FilterBar>
      </div>
      {lim && !lim.quarterly && <PlanNote plan="basic">Quarterly rebalancing, any other gap, and tests over {lim.years ? `more than ${lim.years} years` : "longer periods"} are on the Basic plan; Pro tests the full history and has no daily limit.</PlanNote>}
      {out && <PlanNote plan={plan.plan === "Free" ? "basic" : "pro"}>You've used all {lim!.per_day} screen backtest{lim!.per_day === 1 ? "" : "s"} today on the {plan.plan} plan. The count starts again at midnight India time.{plan.plan === "Free" ? " Basic gives 10 a day." : " Pro has no limit."}</PlanNote>}
      {left && left.length > 0 && <p className="k-note" data-testid="formula-left-out">Not in this test, as a formula has no field for {left.length === 1 ? "it" : "them"}: {left.join(", ")}.</p>}
      {said && <Notice tone="warn"><span data-testid="screen-bt-said">{said}</span></Notice>}
      {result && (busy || changed) && <p className="k-note bt-said" role="status" data-testid={busy ? "screen-bt-progress" : undefined}>{busy ? `${phase}…` : "A setting has changed since the last run. The figures below are for the settings before it."}</p>}
      {result ? <BtBody r={result} view={s} set={v.set} stale={busy} count={count} />
        : (
          <section className="k-card" aria-label="The test">
            <div className="bt-wait" role="status" data-testid={busy ? "screen-bt-progress" : undefined}>
              <b>{busy ? `${phase}…` : "Run it to see what this screen would have done"}</b>
              {busy ? <span className="bt-bar" aria-hidden="true"><i style={wide(progress?.total ? progress.done / progress.total * 100 : 4)} /></span>
                : <span className="k-muted">At each rebalance the screen is read again from what was known the day before, and the companies that pass are held in equal amounts, after costs.</span>}
              <span className="k-note" data-testid="screen-bt-left">{count}</span>
            </div>
          </section>)}
    </div>
  );
}

const day = (d: string) => fmtDate(d);
const nameOf = (r: BtResult, s: string) => r.names[s] ?? s;
const signed = (x: number) => <span className={signCls(x)}>{x > 0 ? "▲ " : x < 0 ? "▼ " : ""}{pct(x)}</span>;

function BtBody({ r, view, set, stale, count }: { r: BtResult; view: typeof VIEW; set: (p: Partial<typeof VIEW>) => void; stale: boolean; count: string }) {
  const region = r.spec.region, cur = region === "IN" ? "INR" : "USD", years = yearRows(r);
  const link = (s: string, text: ReactNode) => <Link className="link" to={`/research/${region}/${encodeURIComponent(s)}`}>{text}</Link>;
  const changes: Column<BtHolding>[] = [
    { key: "date", header: "Rebalance day", rowHeader: true, sortValue: (h) => h.date, cell: (h) => day(h.date), csv: (h) => h.date },
    { key: "value", header: "Account", numeric: true, sortValue: (h) => h.value, cell: (h) => money(h.value, cur, 0), csv: (h) => h.value, csvHeader: `Account (${cur})` },
    { key: "n", header: "Held", numeric: true, sortValue: (h) => h.holdings.length, cell: (h) => h.holdings.length },
    { key: "matches", header: "Matches", numeric: true, sortValue: (h) => h.matches, cell: (h) => h.matches },
    { key: "in", header: "Added", numeric: true, sortValue: (h) => h.entered.length, cell: (h) => h.entered.length },
    { key: "out", header: "Dropped", numeric: true, sortValue: (h) => h.exited.length, cell: (h) => h.exited.length },
    { key: "cost", header: "Costs", numeric: true, sortValue: (h) => h.cost, cell: (h) => money(h.cost, cur, 0), csv: (h) => h.cost, csvHeader: `Costs (${cur})` },
    { key: "cash", header: "Left in cash", numeric: true, sortValue: (h) => h.cash, cell: (h) => money(h.cash, cur, 0), csv: (h) => h.cash, csvHeader: `Left in cash (${cur})` },
    { key: "read", header: "Screen read on", sortValue: (h) => h.signal, cell: (h) => day(h.signal), csv: (h) => h.signal },
    { key: "held", header: "Held after it", wrap: true, sortValue: (h) => h.holdings.map((x) => x[0]).join(), csv: (h) => h.holdings.map((x) => x[0]).join(", "),
      cell: (h) => <div className="bt-names">{h.holdings.length ? h.holdings.map(([s], i) => <span key={s}>{i ? ", " : ""}{h.entered.includes(s) ? <mark title="Added at this rebalance">{s}</mark> : s}</span>) : "Nothing: in cash"}</div> },
    { key: "dropped", header: "Dropped, by name", wrap: true, sortValue: (h) => h.exited.join(), csv: (h) => h.exited.join(", "), cell: (h) => <div className="bt-names">{h.exited.join(", ") || "–"}</div> },
  ];
  const EXTRA = ["cash", "read", "dropped"], shown = shownColumns(changes, view.cols, EXTRA);
  const find = view.has.trim().toLowerCase(), rows = find ? r.holdings.filter((h) => h.holdings.some(([s]) => s.toLowerCase().includes(find) || nameOf(r, s).toLowerCase().includes(find))) : r.holdings;
  const companies: Column<BtCompany>[] = [
    { key: "name", header: "Company", rowHeader: true, wrap: true, sortValue: (c) => c.name.toLowerCase(), cell: (c) => <>{link(c.symbol, c.name)}<span className="k-sub-line k-note">{c.symbol}</span></>, csv: (c) => c.name },
    { key: "symbol", header: "Symbol", csvOnly: true, cell: (c) => c.symbol, csv: (c) => c.symbol },
    { key: "times", header: "Rebalances held", numeric: true, sortValue: (c) => c.times, cell: (c) => `${c.times} of ${r.stats.rebalances}`, csv: (c) => c.times },
    { key: "share", header: "Of the test", numeric: true, sortValue: (c) => c.share, cell: (c) => `${c.share.toFixed(0)}%`, csv: (c) => c.share, csvHeader: "Of the test (%)" },
    { key: "weight", header: "Average share", numeric: true, sortValue: (c) => c.weight, cell: (c) => `${c.weight.toFixed(1)}%`, csv: (c) => c.weight, csvHeader: "Average share of the account (%)" },
    { key: "first", header: "First held", sortValue: (c) => c.first, cell: (c) => day(c.first), csv: (c) => c.first },
    { key: "last", header: "Last held", sortValue: (c) => c.last, cell: (c) => day(c.last), csv: (c) => c.last },
    { key: "costs", header: "Costs", numeric: true, sortValue: (c) => c.costs, cell: (c) => money(c.costs, cur, 0), csv: (c) => c.costs, csvHeader: `Costs (${cur})` },
    { key: "pnl", header: "Made or lost", numeric: true, sortValue: (c) => c.pnl, cell: (c) => <span className={signCls(c.pnl)}>{c.pnl > 0 ? "+" : ""}{money(c.pnl, cur, 0)}{c.held ? <span className="k-sub-line k-note">still held</span> : null}</span>, csv: (c) => c.pnl, csvHeader: `Made or lost after costs (${cur})` },
  ];
  const st = r.stats, p = (x: number | null | undefined) => (x == null ? "–" : pct(x)), vol = (x: number | null | undefined) => (x == null ? "–" : `${x.toFixed(1)}%`), has = st.all_ret != null;
  type Num = { id: string; k: string; a: string; b: string; c: string };
  const numbers: Num[] = [
    { id: "ret", k: "Over the whole test", a: p(st.ret), b: p(st.bench_ret), c: p(st.all_ret) },
    { id: "gross", k: "Over the whole test, before costs", a: p(st.gross_ret), b: "–", c: "–" },
    { id: "cagr", k: "CAGR after costs", a: p(st.cagr), b: p(st.bench_cagr), c: p(st.all_cagr) },
    { id: "kept", k: "CAGR after costs and tax", a: p(st.kept_cagr), b: "–", c: "–" },
    { id: "mdd", k: "Worst fall", a: pct(-st.mdd), b: pct(-st.bench_mdd), c: st.all_mdd == null ? "–" : pct(-st.all_mdd) },
    { id: "vol", k: "Volatility, a year", a: vol(st.vol), b: vol(st.bench_vol), c: vol(st.all_vol) },
    { id: "turn", k: "Turnover, a year", a: st.turnover == null ? "–" : `${st.turnover.toFixed(0)}%`, b: "–", c: "–" },
    { id: "reb", k: "Rebalances", a: String(st.rebalances), b: "–", c: "–" },
    { id: "avg", k: "Held on average", a: (st.avg_held ?? 0).toFixed(1), b: "–", c: has ? String(st.all_n) : "–" },
    { id: "chg", k: "New companies at a rebalance, on average", a: st.changed == null ? "–" : st.changed.toFixed(1), b: "–", c: "–" },
    { id: "empty", k: "Rebalances with no company", a: String(st.empty), b: "–", c: "–" },
    { id: "closed", k: "Sales closed", a: String(st.closed), b: "–", c: "–" }, { id: "open", k: "Holdings still open", a: String(st.open), b: "–", c: "–" },
  ];
  const numCols: Column<Num>[] = [{ key: "k", header: "Figure", rowHeader: true, wrap: true, cell: (x) => x.k, csv: (x) => x.k }, { key: "a", header: "The screen", numeric: true, cell: (x) => x.a, csv: (x) => x.a },
    { key: "b", header: r.bench.name, numeric: true, cell: (x) => x.b, csv: (x) => x.b }, ...(has ? [{ key: "c", header: "All of them", numeric: true, cell: (x: Num) => x.c, csv: (x: Num) => x.c }] : [])];
  const pair = (first: string, say: (y: string) => string): Column<YearRow>[] => [
    { key: "y", header: first, rowHeader: true, sortValue: (x) => x.y, cell: (x) => say(x.y), csv: (x) => x.y },
    { key: "a", header: "The screen", numeric: true, sortValue: (x) => x.a, cell: (x) => signed(x.a), csv: (x) => x.a, csvHeader: "The screen (%)" },
    { key: "b", header: r.bench.name, numeric: true, sortValue: (x) => x.b, cell: (x) => signed(x.b), csv: (x) => x.b, csvHeader: `${r.bench.name} (%)` },
    { key: "d", header: "Difference", numeric: true, sortValue: (x) => x.a - x.b, cell: (x) => signed(x.a - x.b), csv: (x) => x.a - x.b, csvHeader: "Difference (points)" },
  ];
  const months: YearRow[] = r.months.map(([y, a, b]) => ({ y, a, b })), monthName = (m: string) => fmtDate(`${m}-01`).replace(/^\d+ /, "");
  const near = r.verdict.checks.find((c) => c.id === "nearby")?.data, nearRows = near ? (near.rows as number[]).map((sh, i) => ({ sh, cells: near.grid[i] as (number | null)[] })) : [];
  const nearCols: Column<(typeof nearRows)[number]>[] = near ? [
    { key: "sh", header: String(near.row_label), rowHeader: true, sortValue: (x) => x.sh, cell: (x) => (x.sh === 0 ? "Same day" : `${x.sh} later`), csv: (x) => x.sh },
    ...(near.cols as number[]).map((c, j): Column<(typeof nearRows)[number]> => ({ key: `c${c}`, header: `${c} holdings`, numeric: true, sortValue: (x) => x.cells[j], csv: (x) => x.cells[j],
      cell: (x) => (x.cells[j] == null ? "–" : <>{signed(x.cells[j]!)}{x.sh === 0 && j === near.yours[1] ? " (yours)" : ""}</>) }))] : [];
  const money_: { id: string; k: ReactNode; v: ReactNode; name: string; n: number }[] = [
    { id: "start", k: "Put in", name: "Put in", n: st.capital, v: <Amt v={st.capital} region={region} /> },
    { id: "end", k: "Account value after costs", name: "Account value after costs", n: st.end, v: <Amt v={st.end} region={region} /> },
    ...r.costs.map((c) => ({ id: c.key, k: c.label, name: c.label, n: c.amount, v: <Amt v={c.amount} region={region} /> })),
    { id: "costs", k: <b>Costs paid</b>, name: "Costs paid", n: st.costs, v: <b><Amt v={st.costs} region={region} /></b> },
    ...(st.tax != null ? [{ id: "tax", k: "Tax estimate", name: "Tax estimate", n: st.tax, v: <Amt v={st.tax} region={region} /> }] : []),
    { id: "kept", k: <b>{st.tax != null ? "In your pocket" : "After costs"}</b>, name: st.tax != null ? "In your pocket" : "After costs", n: st.kept, v: <b className={signCls(st.kept - st.capital)}><Amt v={st.kept} region={region} /></b> },
  ];
  type Gone = { s: string; n: string; from: string | null };
  const gone: Gone[] = [...r.no_price.later.map(([s, n, from]) => ({ s, n, from })), ...r.no_price.unread.map((n) => ({ s: "", n, from: null }))];
  const goneCols: Column<Gone>[] = [{ key: "n", header: "Company", rowHeader: true, wrap: true, sortValue: (x) => x.n, cell: (x) => (x.s ? link(x.s, x.n) : x.n), csv: (x) => x.n },
    { key: "f", header: "Prices from", sortValue: (x) => x.from ?? "9999", cell: (x) => (x.from ? day(x.from) : x.s ? "Not in this period" : "Could not be read this time"), csv: (x) => x.from ?? (x.s ? "not in this period" : "could not be read this time") }];
  const behind: BehindRow[] = [
    { id: "changes", name: "Each change", count: r.holdings.length, what: "the account, what was bought and dropped, the costs, every company held after it", csv: { name: "screen backtest changes", label: "Each change", columns: shown, rows },
      body: () => (
        <BehindPart label="Holdings at each rebalance" info={`The names added at a rebalance stand out. Open a row for each company's full name and share of the account.`}
          tools={<><span className="bt-tools-find"><FindBox value={view.has} onChange={(x) => set({ has: x })} label="Held this company" testId="bt-has" /></span>
            <ColumnPick all={changes} value={view.cols} onChange={(x) => set({ cols: x })} extra={EXTRA} />
            {(view.has || view.cols) && <button type="button" className="viz-reset" onClick={() => set({ has: "", cols: "" })}>Reset table</button>}</>}>
          <DataTable label="Holdings at each rebalance" rows={rows} rowKey={(h) => h.date} columns={shown} empty={find ? `No rebalance held a company named “${view.has.trim()}”.` : "No rebalance in this period."}
            detail={{ label: "Names", render: (h) => (
              <div className="k-small bt-detail" data-testid="screen-bt-names">
                <p className="k-note">The screen was read on {day(h.signal)}; filled at the open of {day(h.date)}.</p>
                {h.holdings.length === 0 ? <p>No company met the screen: the account stayed in cash.</p>
                  : <ul className="k-list">{h.holdings.map(([s, w]) => <li key={s}>{nameOf(r, s)} <span className="k-note">{s} · {w.toFixed(1)}%</span>{h.entered.includes(s) ? " · added" : ""}</li>)}</ul>}
                {h.exited.length > 0 && <p className="k-note">Dropped: {h.exited.map((s) => nameOf(r, s)).join(", ")}</p>}
              </div>) }} />
        </BehindPart>) },
    { id: "companies", name: "Companies held", count: r.companies.length, what: "how long each was held and what it made or lost", csv: { name: "screen backtest companies", label: "Companies held", columns: companies, rows: r.companies },
      body: () => <BehindPart label="Companies held" info="Made or lost is after each company's own costs; a holding still open is counted at the last close."><DataTable label="Companies held" rows={r.companies} rowKey={(c) => c.symbol} columns={companies} stack empty="No company met the screen." /></BehindPart> },
    { id: "numbers", open: "main", name: "Every figure", count: numbers.length, what: `the screen${has ? "," : " and"} ${r.bench.name}${has ? " and owning all of them" : ""}, side by side`, csv: { name: "screen backtest figures", label: "Every figure", columns: numCols, rows: numbers },
      body: () => <BehindPart label="Every figure"><DataTable label="Every figure" rows={numbers} rowKey={(x) => x.id} columns={numCols} /></BehindPart> },
    { id: "keep", open: "side", name: "Costs and tax", count: money_.length, what: "each cost, the tax estimate and what is left", csv: { name: "screen backtest costs and tax", label: "Costs and tax", rows: money_, columns: [{ key: "k", header: "Item", cell: (x) => x.name, csv: (x) => x.name }, { key: "v", header: "Amount", cell: (x) => x.n, csv: (x) => x.n, csvHeader: `Amount (${cur})` }] },
      body: () => (
        <BehindPart label="What you'd keep" info={r.tax.note}>
          <FactTable label="Result, costs and tax" itemHead="Item" figureHead="Amount" numeric rows={money_.map(({ id, k, v }) => ({ id, k, v }))} />
          {r.tax.steps.length > 0 && <div className="k-small" data-testid="screen-bt-tax-steps"><b>How the tax estimate was worked out</b><ul className="k-list">{workedLines(r.tax.steps).map((x, i) => <li key={i}>{x}</li>)}</ul></div>}
        </BehindPart>) },
    { id: "years", name: "Calendar years", count: years.length, what: `against ${r.bench.name}`, csv: { name: "screen backtest years", label: "Calendar years", columns: pair("Year", (y) => y), rows: years },
      body: () => <BehindPart label="Calendar years"><DataTable label="Calendar years against the benchmark" rows={years} rowKey={(x) => x.y} columns={pair("Year", (y) => y)} /></BehindPart> },
    { id: "months", name: "Months", count: months.length, what: `each month's change, against ${r.bench.name}`, csv: { name: "screen backtest months", label: "Months", columns: pair("Month", (y) => y), rows: months },
      body: () => <BehindPart label="Months"><DataTable label="Months against the benchmark" rows={months} rowKey={(x) => x.y} columns={pair("Month", monthName)} /></BehindPart> },
    ...(near ? [{ id: "nearby", name: "Nearby settings", count: near.total as number, what: "the same screen with a few more or fewer companies, a day or two later", csv: { name: "screen backtest nearby settings", label: "Nearby settings", columns: nearCols, rows: nearRows },
      body: () => <BehindPart label="Nearby settings" info={`${String(near.cell)} (a plus sign means ahead of the benchmark).`}><DataTable label={`${near.cell}, for ${near.total} nearby settings`} rows={nearRows} rowKey={(x) => String(x.sh)} columns={nearCols} /></BehindPart> } as BehindRow] : []),
    ...(gone.length ? [{ id: "gone", tab: "No price at the start", name: "Companies with no price at the start", count: gone.length, what: "listed later, or not read this time", csv: { name: "screen backtest no price", label: "Companies with no price at the start", columns: goneCols, rows: gone },
      body: () => <BehindPart label="Companies with no price at the start" info="A company joins the test on the first rebalance it has enough prices for."><DataTable label="Companies with no price at the start" rows={gone} rowKey={(x) => x.s || x.n} columns={goneCols} /></BehindPart> } as BehindRow] : []),
    { id: "made", name: "How these figures are made", what: "what this does and doesn't cover, costs, dates", testId: "screen-bt-caveats",
      body: () => (
        <HowMade>
          <p>Your screen's rule run through past years: at each rebalance the screen is read again from what was known the day before, the matches are held in equal weight, and every trade pays {region === "IN" ? "Indian" : "US"} costs.</p>
          <p>{region === "IN" ? "STT, stamp duty, exchange and SEBI fees, GST and the depository charge on a sale are the Indian cost model's, at today's rates." : "SEC and FINRA fees on sales are the US cost model's, at today's rates."}</p>
          {has && <p>"All of them" is equal amounts of the {st.all_n} companies with a price on {day(r.range.from)}, held to the end with no costs. "Not taken out" is the same trades with no costs and no slippage.</p>}
          <ul className="k-list">
            {r.caveats.map((c) => <li key={c}>{c}</li>)}
            <li>Prices as of {day(r.data.as_of)}; {r.data.read} of {r.data.universe} companies read{r.data.fund_fields.length ? `; annual-statement fields count ${r.data.lag_days} days after a year ends unless a filing date is stored` : ""}. Test period {day(r.range.from)} to {day(r.range.to)}; the shaded part of the chart is the unseen part.</li>
          </ul>
        </HowMade>) },
  ];
  return (
    <>
      <BtPicture r={r} view={view} set={set} stale={stale}
        verdict={<div><h2 className="bt-verdict" data-testid="screen-bt-verdict">{r.verdict.headline}</h2><DemergerNote note={r.demerger_note} /></div>}
        foot={<p className="k-note bt-foot">Past results of a rule, after costs; not a recommendation. Prices only: the basket and {r.bench.name} are {r.bench.kind} returns, with no dividends added to either.
          Tested on the {r.data.read} of the {r.data.universe} largest companies in {REGION_NAME[region]} today whose prices could be read. <span data-testid="screen-bt-left">{count}</span></p>} />
      <Behind page="screen-bt" rows={behind} />
    </>
  );
}

export default ScreenBacktest;
