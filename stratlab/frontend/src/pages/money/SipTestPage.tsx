import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { parseDay } from "../../lib/dateInput";
import { dateOnly, inr } from "../../lib/format";
import type { Instrument, Market } from "../../lib/types";
import { InstrumentSearch } from "../../components/InstrumentSearch";
import { sipParams } from "../../lib/sip";
import { numberProblem } from "../../lib/validate";
import { SIP_LIMITS, SIP_VIEW, sipKept, sipTiles, type SipAsk, type SipSet } from "../../lib/sipPicture";
import { TYPED, useViewState } from "../../lib/viewState";
import { SipPicture } from "../../components/SipPicture";
import { CalmHead, filterChips, FilterBar, parseCustom, Pick as Choice, ViewControls } from "../../components/viz";
import { Card, CardHead, DateField, ErrorState, Field, FieldGroup, FormActions, FormGrid, Notes, PlanNote, Seg, Select, TitleNote } from "../../components/kit";
import { useEvenPairs } from "../../lib/evenPairs";
import { type Reply, SipResults, SipTiles } from "./SipParts";
import "./sip.css";

/* /money/sip-test: test a stock or ETF SIP before setting one up: a fixed amount (or number of shares) every day, week or
 * month into one Indian stock or ETF or a split across up to 10, with a yearly step-up and an optional dip rule, on past
 * closes with real charges. The same money as a lump sum beside it, and (Basic) the same SIP from every start month.
 * The picture leads with one row of settings over it. Under it, as approved on 29 Dec 2026: the other settings as tiles with the whole form behind Change settings, the same money the
 * other ways, what it would hold, every start month, and three boxes that open (SipParts.tsx). Every table and CSV is kept.
 * History of the user's own rule: never a "best" setting. Built from the kit (components/kit). */

type Pick = { id: string; symbol: string; name: string; weight: number };
type Rule = "plain" | "only_dips" | "extra_on_dips";

const INDIA = { id: "IN", name: "India" } as Market;
/** A SIP buys shares: stocks and ETFs (Indian ETFs trade as shares), not indices or F&O. */
const SIP_KINDS = ["EQ", "ETF"];
const WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"];
const FREQ = [{ value: "monthly", label: "Every month" }, { value: "weekly", label: "Every week" }, { value: "daily", label: "Every trading day" }];
const HIGHS = ["20", "60", "125", "252"];              // offered under the box; any 5 to 1,000 days can be typed
const RULES = [{ value: "plain", label: "None, on schedule" }, { value: "only_dips", label: "Only on dips" }, { value: "extra_on_dips", label: "Extra on dips" }];
/** The page opens on a worked example (Release 241, the approved picture): this ETF until something is picked, and the first pick takes its place. */
const EXAMPLE = "NIFTYBEES";
const AMOUNTS = [1000, 2000, 5000, 10000, 15000, 25000, 50000, 100000], SHARES = [1, 2, 5, 10, 25, 50], STEPS = [0, 5, 10, 15, 20];
const SIP_ALLOWED = { mode: ["amount", "qty"], also: ["none", "lump"], unit: ["money", "gain"], freq: ["daily", "weekly", "monthly"], day: ["0", "1", "2", "3", "4"], rule: ["plain", "only_dips", "extra_on_dips"], years: [...Array.from({ length: 10 }, (_, i) => String(i + 1)), TYPED] };
const ALSO = [{ value: "none", label: "Nothing else" }, { value: "lump", label: "All of it on day one" }], UNITS = [{ value: "money", label: "Rupees" }, { value: "gain", label: "Percent gained" }];
const withNow = (all: number[], now: string) => [...new Set([...all, ...(Number(now) > 0 ? [Number(now)] : [])])].sort((a, b) => a - b);
const YEARS = Array.from({ length: 10 }, (_, i) => ({ value: i + 1, label: String(i + 1) })), yearsOf = YEARS.map((y) => ({ value: String(y.value), label: `${y.label} year${y.value === 1 ? "" : "s"}` }));
/** A number typed under "Custom…" as the plain number the form holds. */
const plainOf = (v: string) => { const c = parseCustom(v); return c?.kind === "number" ? String(c.n) : v; };

export function SipTestPage() {
  useEvenPairs();
  const { me, fail } = useApp();
  const [params] = useSearchParams();
  const [picks, setPicks] = useState<Pick[]>([]);
  // what the test was last run with is kept for the next visit and in the address (Release 241); a link's own settings come first
  const { view, set: keep, reset: forget } = useViewState("sip", SIP_VIEW, SIP_ALLOWED);
  // a link that names a stock is that link's test: a setting it leaves out, or gives oddly, is the page's default, never the last test's
  const [first] = useState(() => (params.has("symbol") ? Object.fromEntries((Object.keys(SIP_VIEW) as (keyof typeof SIP_VIEW)[]).map((k) => [k, params.get(k) === view[k] ? view[k] : SIP_VIEW[k]])) as typeof SIP_VIEW : view));
  const [mode, setMode] = useState(first.mode as "amount" | "qty");
  const [amount, setAmount] = useState(() => sipParams(new URLSearchParams({ amount: params.get("amount") ?? sipKept("amount", first.amount) })).amount ?? "10000");
  const [qty, setQty] = useState(sipKept("qty", first.qty));
  const [freq, setFreq] = useState<"daily" | "weekly" | "monthly">(first.freq as "daily");
  const [dom, setDom] = useState(sipKept("dom", first.dom));
  const [weekday, setWeekday] = useState(first.day);
  const [stepUp, setStepUp] = useState(sipKept("step", first.step));
  const typed = parseCustom(first.years), days = typed?.kind === "dates" ? typed : null;      // two days typed under "Custom…", in place of whole years
  const [years, setYears] = useState(/^\d+$/.test(first.years) ? first.years : SIP_VIEW.years);
  const [end, setEnd] = useState(days?.to ?? "");
  const [start, setStart] = useState(days?.from ?? (parseDay(first.start) ? first.start : ""));             // DG-034: the window's first day, or the latest years when empty
  const [brokerage, setBrokerage] = useState(sipKept("fee", first.fee));
  const canDip = me?.plan_info?.features?.sip_luck ?? true;
  const [rule, setRule] = useState<Rule>(canDip && first.mode === "amount" ? first.rule as Rule : "plain");
  const [dip, setDip] = useState(sipKept("dip", first.dip));
  const [lookback, setLookback] = useState(sipKept("high", first.high));
  const [extra, setExtra] = useState(sipKept("extra", first.extra));
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [search, setSearch] = useState(0);                      // one more: look the stock up again after a search that couldn't be read
  const [res, setRes] = useState<Reply | null>(null);
  const [asked, setAsked] = useState<SipAsk | null>(null);      // the settings the result is of, not the form's
  const [used, setUsed] = useState<SipSet | null>(null);
  const example = useRef(false);
  const [again, setAgain] = useState(0);                        // one more: run the test with the form as it now stands
  const [form, setForm] = useState(false);                     // the whole form, under the tiles

  // opened from a company or ETF page: that one, worked out; else the one last tested, else the example
  const [wanted] = useState(() => view.symbol.toUpperCase() || EXAMPLE);
  useEffect(() => {
    example.current = !view.symbol;
    api<Instrument[]>(`/instruments/search?q=${encodeURIComponent(wanted)}&market=IN`).then((r) => {
      const hit = r.find((i) => i.symbol === wanted && (i.type === "EQ" || i.type === "ETF")) ?? null;
      if (hit) { setPicks((p) => (p.length ? p : [{ id: hit.id, symbol: hit.symbol, name: hit.name ?? "", weight: 100 }])); setAgain((n) => n + 1); }
      else setProblem(`${wanted} isn't a stock or ETF StratLab has. Press Into to pick one.`);
    }).catch(() => setProblem("The search couldn't be read just now. Try again, or press Into to pick a stock or ETF."));
  }, [wanted, search]); // eslint-disable-line react-hooks/exhaustive-deps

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

  const window = start && end ? `c:${start}..${end}` : years;               // what "For" stands at
  const seq = useRef(0);
  const run = async () => {
    const turn = ++seq.current;
    setBusy(true); setProblem(null);
    try {
      const body = {
        legs: picks.map((p) => ({ inst_id: p.id, weight: picks.length > 1 ? Number(p.weight) : 100 })), mode, amount: Number(amount), qty: Number(qty), freq,
        dom: Number(dom), weekday: Number(weekday), step_up: Number(stepUp) || 0, years: Number(years), brokerage: Number(brokerage) || 0,
        rule, dip: Number(dip), lookback: Number(lookback), extra: Number(extra), ...(start ? { start, ...(end ? { end } : {}) } : {}),
      };
      const got = await api<Reply>("/invest/sip-test", { method: "POST", body });
      if (turn !== seq.current) return;                       // a later setting's answer is on its way
      setRes(got);
      setAsked({ mode, amount: body.amount, qty: body.qty, freq, dom: body.dom, weekday: body.weekday, step: body.step_up }); setUsed({ rule, dip: String(body.dip), high: String(body.lookback), extra: String(body.extra), fee: String(body.brokerage), freq, dom, day: weekday });
      keep({ symbol: picks.length === 1 && !example.current ? picks[0].symbol : "", mode, amount: String(body.amount), qty: String(body.qty), freq, dom, day: weekday, step: String(body.step_up),
        years: window, start: end ? "" : start, fee: String(body.brokerage), rule, dip: String(body.dip), high: String(body.lookback), extra: String(body.extra) });
    } catch (e) {
      const msg = (e as { message?: string })?.message;
      if (turn !== seq.current) return;
      if (msg) setProblem(msg); else fail(e);
    } finally { if (turn === seq.current) setBusy(false); }
  };

  const r = res?.result;
  // each typed box against its own bounds, in the form's order; a box that isn't on show isn't asked about
  const wrong: Record<string, string | null> = { amount: mode === "amount" ? numberProblem(amount, SIP_LIMITS.amount) : null, qty: mode === "qty" ? numberProblem(qty, SIP_LIMITS.qty) : null, dom: freq === "monthly" ? numberProblem(dom, SIP_LIMITS.dom) : null,
    step: numberProblem(stepUp || "0", SIP_LIMITS.step), fee: numberProblem(brokerage || "0", SIP_LIMITS.fee), dip: rule === "plain" ? null : numberProblem(dip, SIP_LIMITS.dip), high: rule === "plain" ? null : numberProblem(lookback, SIP_LIMITS.high),
    extra: rule === "extra_on_dips" ? numberProblem(extra, SIP_LIMITS.extra) : null, days: end && !start ? "Give the first day too, or leave both days empty." : end && end <= start ? "The last day must be after the first one." : null };
  // a greyed-out button says what it is waiting for
  const waiting = picks.length === 0 ? "Pick a stock or ETF first."
    : picks.length > 1 && Math.abs(total - 100) >= 0.5 ? `The shares of the money add up to ${Math.round(total * 10) / 10}%, not 100%.`
    : wrong.amount ? "Enter the amount of each instalment." : wrong.qty ? "Enter at least 1 share for each instalment." : wrong.dom ? "Fix the day of the month."
    : Object.values(wrong).some(Boolean) ? "Fix the box with a note under it." : null;
  const ready = !waiting;

  // the picture's settings run the test themselves; the form below runs it with its button
  useEffect(() => { if (again && ready) void run(); }, [again]); // eslint-disable-line react-hooks/exhaustive-deps
  const now = (f: () => void) => { f(); setAgain((n) => n + 1); };
  const setDays = (from: string, to: string) => { setStart(from); setEnd(to); };
  const plainRule = () => { setRule("plain"); setDip(SIP_VIEW.dip); setLookback(SIP_VIEW.high); setExtra(SIP_VIEW.extra); };
  const startOver = () => { forget(); now(() => { setMode("amount"); setAmount(SIP_VIEW.amount); setQty(SIP_VIEW.qty); setFreq("monthly"); setDom("1"); setWeekday("0"); setYears(SIP_VIEW.years); setStepUp(SIP_VIEW.step); setDays("", ""); setBrokerage("0"); plainRule(); }); };
  const chips = filterChips([
    mode === "amount" ? { label: "Each time", value: String(Number(amount)), fallback: SIP_VIEW.amount, options: [{ value: String(Number(amount)), label: inr(Number(amount)) }], onRemove: () => now(() => setAmount(SIP_VIEW.amount)) }
      : { label: "Each time", value: `${qty} share${Number(qty) === 1 ? "" : "s"}`, onRemove: () => now(() => setMode("amount")) },
    { label: "Repeats", value: freq, fallback: "monthly", options: FREQ, onRemove: () => now(() => setFreq("monthly")) },
    { label: "For", value: window, fallback: SIP_VIEW.years, options: yearsOf, onRemove: () => now(() => { setYears(SIP_VIEW.years); setDays("", ""); }) },
    { label: "From", value: start && !end ? dateOnly(start) : "", onRemove: () => now(() => setStart("")) },
    { label: "Raised a year", value: String(Number(stepUp)), fallback: "0", options: [{ value: String(Number(stepUp)), label: `${Number(stepUp)}%` }], onRemove: () => now(() => setStepUp("0")) },
    { label: "Day", value: freq === "monthly" ? dom : "1", fallback: "1", options: [{ value: dom, label: `${dom} of each month` }], onRemove: () => now(() => setDom("1")) },
    { label: "Weekday", value: freq === "weekly" ? weekday : "0", fallback: "0", options: WEEKDAYS.map((label, i) => ({ value: String(i), label })), onRemove: () => now(() => setWeekday("0")) },
    { label: "Brokerage", value: String(Number(brokerage)), fallback: "0", options: [{ value: String(Number(brokerage)), label: `${inr(Number(brokerage))} an order` }], onRemove: () => now(() => setBrokerage("0")) },
    { label: "Dip rule", value: rule, fallback: "plain", options: RULES, onRemove: () => now(plainRule) },
    { label: "Also draw", value: view.also, fallback: "none", options: ALSO, onRemove: () => keep({ also: "none" }) },
    { label: "In", value: view.unit, fallback: "money", options: UNITS, onRemove: () => keep({ unit: "money" }) },
  ]);

  // DG-034: a result of other picks than the form now lists says so (two quick picks, then a one-leg result)
  const stale = !!res && !!r && picks.length > 0 && res.legs.map((l) => l.inst_id).join("|") !== picks.map((p) => p.id).join("|");
  const toForm = () => { setForm(true); globalThis.setTimeout(() => { const box = document.querySelector<HTMLInputElement>("#sip-form input"); box?.scrollIntoView({ block: "center" }); box?.focus({ preventScroll: true }); }, 80); };

  return (
    <div className="k-page sip-test">
      <CalmHead eyebrow="Money · Plan" title="Test a SIP" infoLabel="About the SIP test"
        info="What a stock or ETF SIP of your own would have done on past prices, with the charges on every purchase, beside the same money put in on day one. Mutual fund SIPs, priced at each day's NAV, aren't tested here yet. History of the rule you set, not a forecast or a suggestion." />

      <FilterBar label="The SIP in the picture" chips={chips} changed={chips.length} onReset={startOver} count={busy ? "Working it out" : undefined}>
        <button type="button" className="viz-pick sip-into" onClick={toForm}>
          <span className="viz-pick-k">Into</span><b>{picks.length ? picks.map((p) => p.symbol).join(", ") : "Pick a stock"}</b></button>
        {mode === "amount"
          ? <Choice label="Each time" value={String(Number(amount))} fallback={SIP_VIEW.amount} onChange={(v) => now(() => setAmount(plainOf(v)))} options={withNow(AMOUNTS, amount).map((v) => ({ value: String(v), label: inr(v) }))} custom={{ kind: "number", unit: "₹", min: 1, max: 1e8 }} />
          : <Choice label="Each time" value={String(Number(qty))} onChange={(v) => now(() => setQty(plainOf(v)))} options={withNow(SHARES, qty).map((v) => ({ value: String(v), label: `${v} share${v === 1 ? "" : "s"}` }))} custom={{ kind: "number", unit: "shares", min: 1, max: 100000, step: 1 }} />}
        <Choice label="Repeats" value={freq} fallback="monthly" onChange={(v) => now(() => setFreq(v as typeof freq))} options={FREQ} />
        <Choice label="For" value={window} fallback="5" onChange={(v) => now(() => { const c = parseCustom(v); if (c?.kind === "dates") setDays(c.from, c.to); else { setYears(v); if (end) setDays("", ""); } })} options={yearsOf}
          custom={{ kind: "dates", ...(res ? { min: res.history.from, max: res.history.to } : {}) }} />
        <Choice label="Raised a year" value={String(Number(stepUp))} fallback="0" onChange={(v) => now(() => setStepUp(plainOf(v)))} options={withNow(STEPS, stepUp).map((v) => ({ value: String(v), label: v ? `${v}%` : "Not raised" }))} custom={{ kind: "number", unit: "%", min: 0, max: 50 }} />
      </FilterBar>
      <SipPicture drawn={res && asked ? { ask: asked, legs: res.legs, result: res.result, lump: res.lump_sum, until: res.window.to < res.history.to ? res.result.end : undefined } : null} also={view.also} unit={view.unit}
        note={problem || stale || (res?.notes ?? []).length > 0 ? <>
          {problem && (res ? <p className="k-small k-down" role="alert">{problem}</p>
            : <ErrorState title="No test to show yet" action={/^\S+ isn't a stock/.test(problem) ? undefined : { label: "Try again", onClick: () => { setProblem(null); if (picks.length) setAgain((n) => n + 1); else setSearch((n) => n + 1); } }}>{problem}</ErrorState>)}
          {stale && res && <p className="k-small k-muted" role="status" data-testid="sip-stale">This result is of {res.legs.map((l) => l.symbol).join(", ")}; run the test again for the stocks picked now.</p>}
          {(res?.notes ?? []).length > 0 && <Notes label="About this result" testId="sip-note" items={res!.notes ?? []} />}
        </> : undefined}
        controls={<ViewControls>
          <Choice label="Also draw" value={view.also} fallback="none" onChange={(v) => keep({ also: v })} options={ALSO} />
          <Choice label="In" value={view.unit} fallback="money" onChange={(v) => keep({ unit: v })} options={UNITS} />
        </ViewControls>} />

      <Card id="sip-set" testId="sip-set">
        <CardHead title={<>More settings<TitleNote>dates, charges and dip rule</TitleNote></>} actions={<button type="button" className="btn outline sm" data-row="sip-form" aria-expanded={form} aria-controls="sip-form" onClick={() => setForm(!form)}>{form ? "Hide the form" : "Change settings"}</button>} />
        <SipTiles {...sipTiles(used ?? { rule, dip, high: lookback, extra, fee: brokerage, freq, dom, day: weekday })} first={r?.start} last={r?.end} fee={Number((used?.fee ?? brokerage) || 0)} />
        {form && <div id="sip-form" role="group" aria-label="Your SIP" className="sip-form">
        <h3 className="k-sub">What it goes into</h3>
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

        <FormGrid label="SIP settings" quad onSubmit={(e) => { e.preventDefault(); if (ready && !busy) void run(); }}>
          {/* one cell of the grid like the fields beside it, not the whole row for a two-way switch (VR3-021: 200px empty beside it) */}
          <FieldGroup label="Each time">
            <Seg label="Each time" options={[{ value: "amount", label: "An amount" }, { value: "qty", label: "Shares" }]} value={mode} onChange={(v) => { setMode(v as typeof mode); if (v === "qty") setRule("plain"); }} />
          </FieldGroup>
          {mode === "amount"
            ? <Field label="Amount each time" unit="₹" type="number" min={1} value={amount} onChange={(e) => setAmount(e.target.value)} hint={Number(amount) >= 1000 ? inr(Number(amount)) : undefined} error={wrong.amount ?? undefined} />
            : <Field label="Shares each time" type="number" min={1} value={qty} onChange={(e) => setQty(e.target.value)} error={wrong.qty ?? undefined} />}
          <h3 className="k-sub sip-part">When</h3>
          <Field label="How often">{(id) => <Select id={id} value={freq} onChange={(v) => setFreq(v as typeof freq)} options={FREQ} />}</Field>
          {freq === "monthly" && <Field label="Day of the month" inputMode="numeric" value={dom} onChange={(e) => setDom(e.target.value)}
            rule="1 to 28, so every month has it" error={wrong.dom} />}
          {freq === "weekly" && <Field label="Day of the week">{(id) => <Select id={id} value={weekday} onChange={setWeekday} options={WEEKDAYS.map((d, i) => ({ value: String(i), label: d }))} />}</Field>}
          <Field label="Step-up a year" unit="%" type="number" min={0} max={50} value={stepUp} onChange={(e) => setStepUp(e.target.value)} info="Raises the amount by this much each year." error={wrong.step ?? undefined} />
          <Field label="Years">{(id) => <Select id={id} value={years} onChange={setYears} options={YEARS} />}</Field>
          <h3 className="k-sub sip-part">Dates and charges, only if you want to change them</h3>
          <DateField label="Start" optional value={start} onChange={setStart} info="The first day of the window. Empty: the latest years up to the last close." />
          <DateField label="End" optional value={end} onChange={setEnd} info="The last day of the window, with a start. Empty: as many years as picked, from the start." error={wrong.days ?? undefined} />
          <Field label="Brokerage per order" unit="₹" type="number" min={0} value={brokerage} onChange={(e) => setBrokerage(e.target.value)} error={wrong.fee ?? undefined} />
          <Field label="Dip rule">{(id) => (
            <Select id={id} value={rule} onChange={(v) => setRule(v as Rule)} disabled={mode === "qty"} options={[
              { value: "plain", label: "None, on schedule" },
              { value: "only_dips", label: `Only on dips${canDip ? "" : " (Basic)"}`, disabled: !canDip },
              { value: "extra_on_dips", label: `Extra on dips${canDip ? "" : " (Basic)"}`, disabled: !canDip }]} />
          )}</Field>
          {rule !== "plain" && <>
            <h3 className="k-sub sip-part">The dip rule</h3>
            <Field label="Fall from the recent high" unit="%" type="number" min={1} max={60} value={dip} onChange={(e) => setDip(e.target.value)} error={wrong.dip ?? undefined} />
            <Field label="Recent high over" unit="days" type="number" min={5} max={1000} list="sip-highs" value={lookback} onChange={(e) => setLookback(e.target.value)} info="Trading days: 20 is about a month, 252 a year. Any number from 5 to 1,000." error={wrong.high ?? undefined} />
            <datalist id="sip-highs">{HIGHS.map((v) => <option key={v} value={v} />)}</datalist>
            {rule === "extra_on_dips" && <Field label="Extra on a dip" unit="%" type="number" min={1} max={500} value={extra} onChange={(e) => setExtra(e.target.value)} error={wrong.extra ?? undefined} />}
          </>}
          <FormActions>
            <button type="submit" className="btn" disabled={!ready || busy}>{busy ? "Running…" : "Run the test"}</button>
            {problem ? <span className="k-small k-down">{problem}</span> : waiting && <span className="k-note">{waiting}</span>}
          </FormActions>
        </FormGrid>
          {!canDip && <PlanNote>Dip rules, and the same SIP run from every start month, are on the Basic plan.</PlanNote>}
        </div>}
      </Card>

      {res && r && asked && <SipResults res={res} ask={asked} />}
    </div>
  );
}
