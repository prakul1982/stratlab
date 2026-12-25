import { useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { dateOnly, inr, money, monthLong, pct, pctPlain, signed } from "../../lib/format";
import type { Instrument, Market } from "../../lib/types";
import { InstrumentSearch } from "../../components/InstrumentSearch";
import { LineChart } from "../../components/Charts";
import { Info } from "../../components/ui";
import { sipParams } from "../../lib/sip";
import { numberProblem, type Limits } from "../../lib/validate";
import { SIP_VIEW, type SipAsk } from "../../lib/sipPicture";
import { useViewState } from "../../lib/viewState";
import { SipPicture } from "../../components/SipPicture";
import { FilterBar, Pick as Choice, ViewControls } from "../../components/viz";
import { Card, CardHead, ChartFrame, DataTable, DateField, Disclosure, Field, FieldGroup, FormActions, FormGrid, PageHeader, PlanNote, Select, Seg, Signed, type Column, Notes, FigureTable } from "../../components/kit";

/* /money/sip-test: test a stock or ETF SIP before setting one up: a fixed amount (or number of shares) every day, week or
 * month into one Indian stock or ETF or a split across up to 10, with a yearly step-up and an optional dip rule, on past
 * closes with real charges. The same money as a lump sum beside it, and (Basic) the same SIP from every start month.
 * History of the user's own rule: never a "best" setting. Built from the kit (components/kit). */

type Leg = { symbol: string; weight: number; units: number; buys: number; spent: number; avg_price: number | null; last: number | null; value: number; cash_waiting: number };
type Run = {
  start: string; end: string; instalments: number; invested: number; value: number; gain: number; gain_pct: number; xirr: number | null;
  deepest_fall_pct: number; underwater_days: number; underwater_from: string | null; underwater_to: string | null; charges: number; stamp: number;
  days?: number; days_below?: number; cash_waiting: number; legs?: Leg[]; series?: { d: string; invested: number; value: number }[];
};
type Lump = { invested: number; value: number; gain: number; xirr: number | null; deepest_fall_pct: number; charges: number; series: { d: string; value: number }[] };
type SpreadRun = { start: string; xirr: number; deepest_fall_pct: number; plain_xirr?: number | null };
type Spread = { years: number; count: number; every_months: number; worst: SpreadRun; best: SpreadRun; median: number; below_zero: number; runs: SpreadRun[];
  dip?: { compared: number; beat: number; median_diff_pp: number | null; worst_diff_pp: number | null; best_diff_pp: number | null } };
type Reply = {
  result: Run; lump_sum: Lump | null; plain: Run | null; full: boolean; plan: string; legs: { symbol: string; name: string; inst_id: string; weight: number }[];
  history: { from: string; to: string }; window: { from: string; to: string; years: number }; words: string; spread: Spread | null;
  assumptions: string[]; disclaimer: string;
  /** the last bar is today's, before the close (RC2B-035); a demerger in the window, said (RC2B-007) */
  last_live?: boolean; notes?: string[];
};
type Pick = { id: string; symbol: string; name: string; weight: number };
type Rule = "plain" | "only_dips" | "extra_on_dips";
type Compare = { key: string; name: string; invested: number; value: number; xirr: number | null; fall: number; charges: number };

const INDIA = { id: "IN", name: "India" } as Market;
/** A SIP buys shares: stocks and ETFs (Indian ETFs trade as shares), not indices or F&O. */
const SIP_KINDS = ["EQ", "ETF"];
/** The day of the month an instalment goes in: up to the 28th, so every month has it. */
const DOM: Limits = { min: 1, max: 28, whole: true };
const rate = (v: number | null | undefined) => (v == null ? "–" : pctPlain(v * 100, 1));
const signedPts = (v: number | null | undefined) => (v == null ? "–" : `${signed(v, 1)} pts`);
/** A return in the kit's colours (green above zero, red below). */
const rateNode = (v: number | null | undefined) => <Signed value={v}>{rate(v)}</Signed>;
const ptsNode = (v: number | null | undefined) => <Signed value={v}>{signedPts(v)}</Signed>;
const month = (m: string) => monthLong(m);
const WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"];
const span = (days: number) => (days >= 365 ? `${(days / 365).toFixed(1)} years` : days >= 60 ? `${Math.round(days / 30)} months` : `${days} days`);
const FREQ = [{ value: "monthly", label: "Every month" }, { value: "weekly", label: "Every week" }, { value: "daily", label: "Every trading day" }];
const LOOKBACK = ["20", "60", "125", "252"].map((v) => ({ value: v, label: `${v} trading days` }));
/** The page opens on a worked example (Release 241, the approved picture): this ETF until something is picked, and the first pick takes its place. */
const EXAMPLE = "NIFTYBEES";
const AMOUNTS = [1000, 2000, 5000, 10000, 15000, 25000, 50000, 100000], SHARES = [1, 2, 5, 10, 25, 50], STEPS = [0, 5, 10, 15, 20];
const SIP_ALLOWED = { step: ["0", "5", "10", "15", "20"], also: ["none", "lump"], unit: ["money", "gain"], freq: ["daily", "weekly", "monthly"], years: Array.from({ length: 10 }, (_, i) => String(i + 1)) };
const withNow = (all: number[], now: string) => [...new Set([...all, ...(Number(now) > 0 ? [Number(now)] : [])])].sort((a, b) => a - b);
const YEARS = Array.from({ length: 10 }, (_, i) => ({ value: i + 1, label: String(i + 1) }));

export function SipTestPage() {
  const { me, fail } = useApp();
  const [params] = useSearchParams();
  const [picks, setPicks] = useState<Pick[]>([]);
  const [mode, setMode] = useState<"amount" | "qty">("amount");
  // what the test was last run with is kept for the next visit and in the address (Release 241); a link's own settings come first
  const { view, set: keep, reset: forget, changed } = useViewState("sip", SIP_VIEW, SIP_ALLOWED);
  const [amount, setAmount] = useState(() => sipParams(new URLSearchParams({ amount: params.get("amount") ?? view.amount })).amount ?? "10000");
  const [qty, setQty] = useState("1");
  const [freq, setFreq] = useState<"daily" | "weekly" | "monthly">(view.freq as "daily");
  const [dom, setDom] = useState("1");
  const [weekday, setWeekday] = useState("0");
  const [stepUp, setStepUp] = useState(view.step);
  const [years, setYears] = useState(view.years);
  const [start, setStart] = useState("");             // DG-034: the window's first day, or the latest years when empty
  const [brokerage, setBrokerage] = useState("0");
  const [rule, setRule] = useState<Rule>("plain");
  const [dip, setDip] = useState("10");
  const [lookback, setLookback] = useState("252");
  const [extra, setExtra] = useState("50");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [res, setRes] = useState<Reply | null>(null);
  const [asked, setAsked] = useState<SipAsk | null>(null);      // the settings the result is of, not the form's
  const example = useRef(false);
  const [again, setAgain] = useState(0);                        // one more: run the test with the form as it now stands
  const [copied, setCopied] = useState(false);
  const canDip = me?.plan_info?.features?.sip_luck ?? true;

  // opened from a company or ETF page: that one, worked out; else the one last tested, else the example
  const [wanted] = useState(() => view.symbol.toUpperCase() || EXAMPLE);
  useEffect(() => {
    example.current = !view.symbol;
    api<Instrument[]>(`/instruments/search?q=${encodeURIComponent(wanted)}&market=IN`).then((r) => {
      const hit = r.find((i) => i.symbol === wanted && (i.type === "EQ" || i.type === "ETF")) ?? null;
      if (hit) { setPicks((p) => (p.length ? p : [{ id: hit.id, symbol: hit.symbol, name: hit.name ?? "", weight: 100 }])); setAgain((n) => n + 1); }
      else setProblem(`${wanted} isn't a stock or ETF StratLab has. Pick one below.`);
    }).catch(() => setProblem("The search couldn't be read just now. Pick a stock or ETF below."));
  }, [wanted]); // eslint-disable-line react-hooks/exhaustive-deps

  const add = (i: Instrument) => {
    if (i.type !== "EQ" && i.type !== "ETF") { setProblem(`${i.symbol} isn't a stock or ETF. A SIP test takes shares and ETFs only.`); return; }
    setProblem(null);
    if (example.current) {                        // the worked example makes way for the first stock picked, and that one is worked out
      example.current = false;
      setPicks([{ id: i.id, symbol: i.symbol, name: i.name ?? "", weight: 100 }]);
      setAgain((n) => n + 1);
      return;
    }
    setPicks((p) => {
      if (p.some((x) => x.id === i.id) || p.length >= 10) return p;
      const next = [...p, { id: i.id, symbol: i.symbol, name: i.name ?? "", weight: 0 }];
      const even = Math.floor(100 / next.length);
      return next.map((x, k) => ({ ...x, weight: k === 0 ? 100 - even * (next.length - 1) : even }));
    });
  };
  const total = picks.reduce((s, p) => s + (Number(p.weight) || 0), 0);

  const seq = useRef(0);
  const run = async () => {
    const turn = ++seq.current;
    setBusy(true); setProblem(null); setCopied(false);
    try {
      const body = {
        legs: picks.map((p) => ({ inst_id: p.id, weight: picks.length > 1 ? Number(p.weight) : 100 })), mode, amount: Number(amount), qty: Number(qty), freq,
        dom: Number(dom), weekday: Number(weekday), step_up: Number(stepUp) || 0, years: Number(years), brokerage: Number(brokerage) || 0,
        rule, dip: Number(dip), lookback: Number(lookback), extra: Number(extra), ...(start ? { start } : {}),
      };
      const got = await api<Reply>("/invest/sip-test", { method: "POST", body });
      if (turn !== seq.current) return;                       // a later setting's answer is on its way
      setRes(got);
      setAsked({ mode, amount: body.amount, qty: body.qty, freq, dom: body.dom, weekday: body.weekday, step: body.step_up });
      keep({ symbol: picks.length === 1 && !example.current ? picks[0].symbol : "", amount: String(body.amount), freq, years, step: SIP_ALLOWED.step.includes(String(body.step_up)) ? String(body.step_up) : "0" });
    } catch (e) {
      const msg = (e as { message?: string })?.message;
      if (turn !== seq.current) return;
      if (msg) setProblem(msg); else fail(e);
    } finally { if (turn === seq.current) setBusy(false); }
  };

  const r = res?.result;
  const byDate = useMemo(() => (r?.series ?? []).map((p, i) => ({ ...p, i })).reverse(), [r]);
  const ready = picks.length > 0 && (picks.length === 1 || Math.abs(total - 100) < 0.5) && (mode === "amount" ? Number(amount) > 0 : Number(qty) >= 1)
    && (freq !== "monthly" || !numberProblem(dom, DOM));
  // a greyed-out button says what it is waiting for
  const waiting = ready ? null
    : picks.length === 0 ? "Pick a stock or ETF first."
    : picks.length > 1 && Math.abs(total - 100) >= 0.5 ? `The shares of the money add up to ${Math.round(total * 10) / 10}%, not 100%.`
    : mode === "amount" ? (Number(amount) > 0 ? "Fix the day of the month." : "Enter the amount of each instalment.")
    : Number(qty) >= 1 ? "Fix the day of the month." : "Enter at least 1 share for each instalment.";

  // the picture's settings run the test themselves; the form below runs it with its button
  useEffect(() => { if (again && ready) void run(); }, [again]); // eslint-disable-line react-hooks/exhaustive-deps
  const now = (f: () => void) => { f(); setAgain((n) => n + 1); };
  const startOver = () => { forget(); now(() => { setMode("amount"); setAmount(SIP_VIEW.amount); setFreq("monthly"); setYears(SIP_VIEW.years); setStepUp(SIP_VIEW.step); setDom("1"); setStart(""); setBrokerage("0"); setRule("plain"); }); };
  const moved = [mode !== "amount" || amount !== SIP_VIEW.amount, freq !== "monthly", years !== SIP_VIEW.years, Number(stepUp) !== 0, rule !== "plain", view.also !== "none", view.unit !== "money", dom !== "1", !!start, Number(brokerage) > 0].filter(Boolean).length;

  const sideBySide: Compare[] = [];
  if (res && r) {
    sideBySide.push({ key: "this", name: "This SIP", invested: r.invested, value: r.value, xirr: r.xirr, fall: r.deepest_fall_pct, charges: r.charges });
    if (res.plain) sideBySide.push({ key: "plain", name: "The same SIP, no dip rule", invested: res.plain.invested, value: res.plain.value, xirr: res.plain.xirr, fall: res.plain.deepest_fall_pct, charges: res.plain.charges });
    if (res.lump_sum) sideBySide.push({ key: "lump", name: `All of it on ${dateOnly(r.start)}`, invested: res.lump_sum.invested, value: res.lump_sum.value, xirr: res.lump_sum.xirr, fall: res.lump_sum.deepest_fall_pct, charges: res.lump_sum.charges });
  }
  const sideCols: Column<Compare>[] = [
    { key: "name", header: "How the money went in", rowHeader: true, cell: (x) => x.name },
    { key: "in", header: "Put in", numeric: true, cell: (x) => inr(x.invested) },
    { key: "val", header: "Value", numeric: true, cell: (x) => inr(x.value) },
    { key: "xirr", header: "XIRR", numeric: true, cell: (x) => rateNode(x.xirr) },
    { key: "fall", header: "Deepest fall", numeric: true, cell: (x) => pctPlain(x.fall, 1) },
    { key: "ch", header: "Charges", numeric: true, cell: (x) => inr(x.charges) },
  ];
  const legCols: Column<Leg>[] = [
    { key: "sym", header: "Stock or ETF", rowHeader: true, cell: (l) => <><b>{l.symbol}</b>{r?.legs && r.legs.length > 1 && <span className="k-sub-line">{l.weight}% of each instalment</span>}</> },
    { key: "units", header: "Shares", numeric: true, cell: (l) => l.units.toLocaleString("en-IN") },
    { key: "buys", header: "Purchases", numeric: true, cell: (l) => l.buys },
    { key: "avg", header: "Average cost", numeric: true, cell: (l) => money(l.avg_price, "INR", 2) },
    { key: "last", header: res?.last_live ? "Last price" : "Last close", numeric: true, cell: (l) => money(l.last, "INR", 2) },
    { key: "val", header: "Value", numeric: true, cell: (l) => inr(l.value) },
  ];

  return (
    <div className="k-page sip-test">
      <PageHeader eyebrow="Money · Plan" title="Test a SIP"
        lede="What a stock or ETF SIP of your own would have done on past prices, with the charges on every purchase, beside the same money put in on day one. Mutual fund SIPs, priced at each day's NAV, aren't tested here yet."
        info="History of the rule you set, not a forecast or a suggestion." infoLabel="About the SIP test" />

      <FilterBar label="The SIP in the picture" changed={Math.max(changed, moved)} onReset={startOver} count={busy ? "Working it out" : undefined}>
        <button type="button" className="viz-pick sip-into" onClick={() => { const box = document.querySelector<HTMLInputElement>("#sip-form input"); box?.scrollIntoView({ block: "center" }); box?.focus({ preventScroll: true }); }}>
          <span className="viz-pick-k">Into</span><b>{picks.length ? picks.map((p) => p.symbol).join(", ") : "Pick a stock"}</b></button>
        {mode === "amount"
          ? <Choice label="Each time" value={String(Number(amount))} fallback={SIP_VIEW.amount} onChange={(v) => now(() => setAmount(v))} options={withNow(AMOUNTS, amount).map((v) => ({ value: String(v), label: inr(v) }))} />
          : <Choice label="Each time" value={String(Number(qty))} onChange={(v) => now(() => setQty(v))} options={withNow(SHARES, qty).map((v) => ({ value: String(v), label: `${v} share${v === 1 ? "" : "s"}` }))} />}
        <Choice label="Repeats" value={freq} fallback="monthly" onChange={(v) => now(() => setFreq(v as typeof freq))} options={FREQ} />
        <Choice label="For" value={years} fallback="5" onChange={(v) => now(() => setYears(v))} options={YEARS.map((y) => ({ value: String(y.value), label: `${y.label} year${y.value === 1 ? "" : "s"}` }))} />
        <Choice label="Raised a year" value={String(Number(stepUp))} fallback="0" onChange={(v) => now(() => setStepUp(v))} options={withNow(STEPS, stepUp).map((v) => ({ value: String(v), label: v ? `${v}%` : "Not raised" }))} />
        {canDip && mode === "amount" && <Choice label="On dips" value={rule} fallback="plain" onChange={(v) => now(() => setRule(v as Rule))} options={[{ value: "plain", label: "No rule" }, { value: "only_dips", label: "Only on dips" }, { value: "extra_on_dips", label: "Extra on dips" }]} />}
      </FilterBar>
      <SipPicture drawn={res && asked ? { ask: asked, legs: res.legs, result: res.result, lump: res.lump_sum } : null} also={view.also} unit={view.unit}
        note={problem && !res ? <p className="k-note">{problem}</p> : undefined}
        controls={<ViewControls>
          <Choice label="Also draw" value={view.also} fallback="none" onChange={(v) => keep({ also: v })} options={[{ value: "none", label: "Nothing else" }, { value: "lump", label: "All of it on day one" }]} />
          <Choice label="In" value={view.unit} fallback="money" onChange={(v) => keep({ unit: v })} options={[{ value: "money", label: "Rupees" }, { value: "gain", label: "Percent gained" }]} />
        </ViewControls>} />

      <Card label="Your SIP" id="sip-form">
        <CardHead title="Your SIP" />
        <FieldGroup label="Stocks or ETFs" info="Up to 10. With more than one, the shares split evenly at first and must add up to 100%." wide><InstrumentSearch market={INDIA} compact onPick={add} kinds={SIP_KINDS} placeholder="Search a stock or ETF: RELIANCE, NIFTYBEES" label="Search a stock or ETF" /></FieldGroup>
        {picks.length > 0 && (
          <ul className="k-picks" aria-label="In this SIP">
            {picks.map((p) => (
              <li key={p.id} className="k-pick">
                <span className="k-pick-name"><b>{p.symbol}</b>{p.name !== p.symbol && p.name && <span className="k-sub-line">{p.name}</span>}</span>
                {picks.length > 1 && (
                  <div className="k-pick-share">
                    <Field label="Share" unit="%" type="number" min={1} max={100} value={p.weight} aria-label={`Share for ${p.symbol} (%)`}
                      onChange={(e) => setPicks((all) => all.map((x) => (x.id === p.id ? { ...x, weight: Number(e.target.value) } : x)))} />
                  </div>
                )}
                <button type="button" className="btn quiet sm" onClick={() => setPicks((all) => all.filter((x) => x.id !== p.id))} aria-label={`Remove ${p.symbol}`}>Remove</button>
              </li>
            ))}
          </ul>
        )}
        {picks.length > 1 && Math.abs(total - 100) >= 0.5 && <p className="k-small k-down" role="status">The shares add up to {total}%; make them 100%.</p>}

        <FormGrid label="SIP settings" onSubmit={(e) => { e.preventDefault(); if (ready && !busy) void run(); }}>
          {/* one cell of the grid like the fields beside it, not the whole row for a two-way switch (VR3-021: 200px empty beside it) */}
          <FieldGroup label="Each time">
            <Seg label="Each time" options={[{ value: "amount", label: "An amount" }, { value: "qty", label: "Shares" }]} value={mode} onChange={(v) => { setMode(v as typeof mode); if (v === "qty") setRule("plain"); }} />
          </FieldGroup>
          {mode === "amount"
            ? <Field label="Amount each time" unit="₹" type="number" min={1} value={amount} onChange={(e) => setAmount(e.target.value)} hint={Number(amount) >= 1000 ? inr(Number(amount)) : undefined} />
            : <Field label="Shares each time" type="number" min={1} value={qty} onChange={(e) => setQty(e.target.value)} />}
          <Field label="How often">{(id) => <Select id={id} value={freq} onChange={(v) => setFreq(v as typeof freq)} options={FREQ} />}</Field>
          {freq === "monthly" && <Field label="Day of the month" inputMode="numeric" value={dom} onChange={(e) => setDom(e.target.value)}
            rule="1 to 28, so every month has it" error={numberProblem(dom, DOM)} />}
          {freq === "weekly" && <Field label="Day of the week">{(id) => <Select id={id} value={weekday} onChange={setWeekday} options={WEEKDAYS.map((d, i) => ({ value: String(i), label: d }))} />}</Field>}
          <Field label="Step-up a year" unit="%" type="number" min={0} max={50} value={stepUp} onChange={(e) => setStepUp(e.target.value)} info="Raises the amount by this much each year." />
          <Field label="Years">{(id) => <Select id={id} value={years} onChange={setYears} options={YEARS} />}</Field>
          <DateField label="Start" optional value={start} onChange={setStart} info="The first day of the window. Empty: the latest years up to the last close." />
          <Field label="Brokerage per order" unit="₹" type="number" min={0} value={brokerage} onChange={(e) => setBrokerage(e.target.value)} />
          <Field label="Dip rule">{(id) => (
            <Select id={id} value={rule} onChange={(v) => setRule(v as Rule)} disabled={mode === "qty"} options={[
              { value: "plain", label: "None, on schedule" },
              { value: "only_dips", label: `Only on dips${canDip ? "" : " (Basic)"}`, disabled: !canDip },
              { value: "extra_on_dips", label: `Extra on dips${canDip ? "" : " (Basic)"}`, disabled: !canDip }]} />
          )}</Field>
          {rule !== "plain" && <>
            <Field label="Fall from the recent high" unit="%" type="number" min={1} max={60} value={dip} onChange={(e) => setDip(e.target.value)} />
            <Field label="Recent high over">{(id) => <Select id={id} value={lookback} onChange={setLookback} options={LOOKBACK} />}</Field>
            {rule === "extra_on_dips" && <Field label="Extra on a dip" unit="%" type="number" min={1} max={500} value={extra} onChange={(e) => setExtra(e.target.value)} />}
          </>}
          <FormActions>
            <button type="submit" className="btn" disabled={!ready || busy}>{busy ? "Running…" : "Run the test"}</button>
            {problem ? <span className="k-small k-down" role="alert">{problem}</span> : waiting && <span className="k-note">{waiting}</span>}
          </FormActions>
        </FormGrid>
        {!canDip && <PlanNote>Dip rules, and the same SIP run from every start month, are on the Basic plan.</PlanNote>}
      </Card>

      {/* DG-034: a result of other picks than the form now lists says so (two quick picks, then a one-leg result) */}
      {res && r && res.legs.map((l) => l.inst_id).join("|") !== picks.map((p) => p.id).join("|") && picks.length > 0 &&
        <p className="k-small k-muted" role="status" data-testid="sip-stale">This result is of {res.legs.map((l) => l.symbol).join(", ")}; run the test again for the stocks picked now.</p>}
      {res && r && (
        <section className="k-page" aria-label="What the SIP did">
          <Card>
            <CardHead title="What this SIP did" />
            <p className="k-small k-muted">{dateOnly(r.start)} to {dateOnly(r.end)}: {r.instalments} instalment{r.instalments === 1 ? "" : "s"}{res.legs.length > 1 ? ` into ${res.legs.map((l) => `${l.weight}% ${l.symbol}`).join(", ")}` : ` into ${res.legs[0].symbol}`}.</p>
            {/* TABLE-SWEEP: the result as one table (the figure, its amount, what it is against); it was six tiles with lines under them */}
            <FigureTable label="What this SIP did" header="Result" valueHeader="Figure" noteHeader="Against" rows={[
              { key: "in", label: "Put in", value: inr(r.invested) },
              { key: "value", label: "Value at the end", value: inr(r.value), note: <><Signed value={r.gain_pct}>{pct(r.gain_pct)}</Signed> on the money put in</> },
              // DG-034: a fact, in the page's plain colour, beside the same money put in on day one
              { key: "xirr", label: "XIRR", value: rate(r.xirr), note: res.lump_sum ? `${rate(res.lump_sum.xirr)} for the lump sum on day one` : undefined },
              { key: "fall", label: <>Deepest fall <Info label="What the deepest fall is">The largest drop of the pot from a high, leaving out the instalments themselves.</Info></>, value: pctPlain(r.deepest_fall_pct, 1) },
              { key: "under", label: "Longest below the money put in", value: r.underwater_days ? span(r.underwater_days) : "Never", note: r.underwater_from ? `${dateOnly(r.underwater_from)} to ${dateOnly(r.underwater_to)}` : undefined },
              { key: "charges", label: "Charges", value: inr(r.charges), note: `${inr(r.stamp)} of it stamp duty` },
            ]} />
            {(res.notes ?? []).length > 0 && <Notes label="About this result" testId="sip-note" items={res.notes ?? []} />}
            {r.cash_waiting > 1 && <p className="k-small">{inr(r.cash_waiting)} was still waiting as cash at the end{res.plain ? ", for a dip that hadn't come" : ", short of a whole share"}; it is counted in the value.</p>}
          </Card>

          {/* the picture at the top is this chart (Release 241); its days are a table on show, not behind a button */}
          {byDate.length > 0 && (
            <Card>
              <CardHead title="The value and the money put in, by date" />
              <DataTable label="The SIP's value and the money put in, by date" rows={byDate} rowKey={(x) => String(x.i)} csv="sip-by-date"
                columns={[{ key: "d", header: "Day", rowHeader: true, sortValue: (x) => x.d, cell: (x) => dateOnly(x.d) }, { key: "in", header: "Put in", numeric: true, sortValue: (x) => x.invested, cell: (x) => inr(x.invested) }, { key: "v", header: "Value", numeric: true, sortValue: (x) => x.value, cell: (x) => inr(x.value) },
                  { key: "g", header: "Gain", numeric: true, sortValue: (x) => x.value - x.invested, cell: (x) => <Signed value={x.value - x.invested}>{inr(x.value - x.invested)}</Signed> }]} />
            </Card>
          )}

          <Card>
            <CardHead title="Side by side" />
            <DataTable label="Side by side" columns={sideCols} rows={sideBySide} rowKey={(x) => x.key} />
            {r.legs && r.legs.length > 0 && <DataTable label="Each stock or ETF" columns={legCols} rows={r.legs} rowKey={(l) => l.symbol} />}
          </Card>

          {res.spread && (
            <ChartFrame label="Every start month" title="The same SIP from every start month"
              info="How much the answer depends on when you began."
              stats={<>
                <p className="k-small k-muted">{res.spread.count} runs of {res.spread.years} year{res.spread.years === 1 ? "" : "s"} each, starting {res.spread.every_months > 1 ? `every ${res.spread.every_months} months` : "every month"} from {month(res.spread.runs[0].start)}.</p>
                <FigureTable label="Every start month, in figures" header="Across the runs" valueHeader="Figure" noteHeader="Start" rows={[
                  { key: "low", label: "Lowest XIRR", value: rateNode(res.spread.worst.xirr), note: `From ${month(res.spread.worst.start)}` },
                  { key: "med", label: "Median XIRR", value: rateNode(res.spread.median) },
                  { key: "high", label: "Highest XIRR", value: rateNode(res.spread.best.xirr), note: `From ${month(res.spread.best.start)}` },
                  { key: "below", label: "Runs below zero", value: `${res.spread.below_zero} of ${res.spread.count}` },
                ]} />
              </>}
              table={{ label: "XIRR by start month", rows: res.spread.runs.map((x, i) => ({ ...x, i })), rowKey: (x) => String(x.i),
                columns: [{ key: "s", header: "Started", rowHeader: true, cell: (x) => month(x.start) }, { key: "x", header: "XIRR", numeric: true, cell: (x) => rateNode(x.xirr) },
                  ...(res.spread.dip ? [{ key: "p", header: "No dip rule", numeric: true, cell: (x: SpreadRun) => rateNode(x.plain_xirr) }] : [])] }}
              footer={res.spread.dip && (
                <p className="k-small">The dip rule's XIRR was above the plain SIP's in {res.spread.dip.beat} of {res.spread.dip.compared} start months;
                  the median difference was {ptsNode(res.spread.dip.median_diff_pp)} (from {ptsNode(res.spread.dip.worst_diff_pp)} to {ptsNode(res.spread.dip.best_diff_pp)}).</p>
              )}>
              <LineChart lines={[{ values: res.spread.runs.map((x) => x.xirr * 100), color: "var(--series-1)", width: 2, label: "XIRR" },
                ...(res.spread.dip ? [{ values: res.spread.runs.map((x) => (x.plain_xirr == null ? null : x.plain_xirr * 100)), color: "var(--series-2)", width: 2, dash: "4 3", label: "No dip rule" }] : [])]}
                labels={res.spread.runs.map((x) => `Started ${month(x.start)}`)} times={res.spread.runs.map((x) => `${x.start}-01`)} format={(v) => pct(v)} signedTip baseline={0}
                height={200} legend={!!res.spread.dip} ranges={false} table={false} ariaLabel="XIRR by start month" />
            </ChartFrame>
          )}
          {!res.full && <PlanNote>The same SIP from every start month, and dip rules with their luck check, are on the {res.plan} plan.</PlanNote>}

          <Card>
            <CardHead title="Your rule in plain words" actions={<>
              {copied && <span className="k-note" role="status">Copied.</span>}
              <button type="button" className="btn quiet sm" onClick={() => { navigator.clipboard?.writeText(res.words).then(() => setCopied(true)).catch(() => setCopied(false)); }}>Copy the rule</button>
            </>} />
            <p className="k-small" data-testid="sip-words">{res.words}</p>
            <p className="k-note">Prices from {dateOnly(res.history.from)} to {dateOnly(res.history.to)}. {res.disclaimer}</p>
            <Disclosure summary="How this is worked out">
              <Notes label="Assumptions" items={res.assumptions} />
            </Disclosure>
          </Card>
        </section>
      )}
    </div>
  );
}
