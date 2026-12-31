import { download } from "../lib/share";
import { SendToZerodha } from "../components/SendToZerodha";
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, ApiError } from "../lib/api";
import { useApp } from "../lib/app";
import { useMarketRefresh } from "../lib/marketLive";
import { axisInrFor, dayIn, money, price, fmtDate, fmtDateTime, IST, tzLabel } from "../lib/format";
import { chainStamp, exchangeTime, optionsMarket } from "../lib/marketHours";
import { HELP } from "../lib/help";
import { optionsOfflineLine } from "../lib/dataBack";
import { strike as strikeText } from "../lib/positioning";
import { blankOptions, clampTyped, firstExpiry, limitOn, FALLBACK_HOURS, convertOptLimit, expiryChoices, IMPORTED, isAutoName, OPTIONS_DRAFT, OPTIONS_NOTES, legName, legWords, levelText, lotOf, mergeDraft, offsetsIn, optMoney, payoff, pickedExpiry, PICKS, POPULAR_FALLBACK, rangeText, recordedLine, sameExpiryNote, sessionFor, signalFrom, startWhenText, signalLine, spotText, staleQuoteLine, STRUCTURES, STT_NOTE, timingIssues } from "../lib/options";
import { addedStop } from "../lib/rules";
import type { LiveRow, Notebook, OptChain, OptCharges, OptionStrategy, OptLeg, OptPreview, StrikePick, Underlying } from "../lib/types";
import { BoxRow, Rows, SlimRow } from "../components/kit/blocks";
import { TradeBoxes } from "../components/trade/TradeBoxes";
import { OPT_VIEW, OPT_VIEW_ALLOWED, OptionPicture, StructurePicks } from "../components/OptionPicture";
import { onChain, onPreview } from "../lib/optionPicture";
import { Behind, BehindPart, CalmHead, FilterBar, filterChips, parseCustom, Pick, PopButton, useOpenRow } from "../components/viz";
import { useViewState } from "../lib/viewState";
import { PayoffChart, type PayoffCurve, type PayoffMarker } from "../components/Charts";
import { ATM_IV, AtmIv, ModelInputs, ModelPanel, RollPreview, type ModelRow } from "../components/OptionModel";
import type { OptionGreeks } from "../lib/greeks";
import { Info } from "../components/ui";
import { Lock } from "../components/Icons";
import { track } from "../lib/analytics";
import { Earlier } from "../components/Earlier";
import { FoBadges } from "../components/FoBadges";
import { foSymbol } from "../lib/foChanges";
import {
  Badge, Card, CardHead, CheckField, ConfirmDialog, CsvButton, DataTable, Disclosure, Field, FieldGroup, FormGrid, Notice, Seg, Select, Skeleton,
  TimeInput,
  Stat, StatRow, type Column, usePhone,
} from "../components/kit";
import "./trade/trade.css";
import "./trade/options.css";
import "./trade/paper.css";
import { usePlansToast } from "../components/PlanInterest";

/* /options: build an option structure (straddle, strangle, condor, any legs), see its numbers at the live bid and ask, and
 * paper trade it. Built from the kit (components/kit): a picker for what to trade, settings written as sentences, a
 * summary of the most it can make and lose, and the advanced settings folded away. */

/** The draft and the import's notes (lib/options): leaving the page and coming back doesn't drop them, so a structure whose legs
 * were changed on the way in is confirmed before it can start (DB-002 remainder, RC1-010); signing out forgets both (RC6-011). */
const DRAFT = OPTIONS_DRAFT, NOTES = OPTIONS_NOTES;
const loadNotes = (): string[] => {
  try {
    const got = JSON.parse(localStorage.getItem(NOTES) || "[]");
    return Array.isArray(got) && localStorage.getItem(DRAFT) ? got.filter((x): x is string => typeof x === "string").slice(0, 30) : [];
  } catch { return []; }
};

const loadDraft = (): OptionStrategy => {
  try {
    const raw = localStorage.getItem(DRAFT);
    if (raw) return mergeDraft(blankOptions(), JSON.parse(raw));
  } catch { /* storage off */ }
  return blankOptions();
};
/** Whether the page opened on a structure kept from an earlier visit (DB-010: an imported name stayed after a reload with
 * nothing saying where it came from). */
const hadDraft = (): boolean => { try { return !!localStorage.getItem(DRAFT); } catch { return false; } };
/** A recording's time, as the exchange writes it: "Fri 23 Oct, 15:41 IST". */
const recordedAt = (iso: string | null | undefined) => (iso && Number.isFinite(Date.parse(iso)) ? exchangeTime(new Date(iso), IST) : "its last recording");

const inr = (v: number | null | undefined, dp = 0) => money(v, "INR", dp);
const expiryName = (e: string) => fmtDate(e, { weekday: true, year: false });
const shortDay = (e: string) => fmtDate(e, { year: false });

/** Whether typed text is a number the box takes. */
const fits = (txt: string, min: number, max: number | undefined, whole: boolean) => {
  const n = Number(txt);
  return txt.trim() !== "" && Number.isFinite(n) && n >= min && (max == null || n <= max) && (!whole || Number.isInteger(n));
};

/** A number box that keeps what is typed until it is a number in range; out of range it says the range under the box, and
 * on leaving it the number is held to the range (DB-004, DB-007: 0, −1 and 500 units sat in the box with nothing said; 999
 * lots went back to 1). `placeholder` with a value of 0 shows the box empty, the placeholder the figure used instead. */
function NumField({ label, value, onChange, min = 0, max, step = 1, unit, info, whole = false, wide, placeholder }: {
  label: string; value: number; onChange: (v: number) => void; min?: number; max?: number; step?: number; unit?: string; info?: ReactNode;
  whole?: boolean; wide?: boolean; placeholder?: string;
}) {
  const shown = (v: number) => (v === 0 && placeholder ? "" : String(v));
  const [txt, setTxt] = useState(shown(value));
  useEffect(() => setTxt(shown(value)), [value, placeholder]);   // eslint-disable-line react-hooks/exhaustive-deps
  const bad = txt.trim() !== "" && !fits(txt, min, max, whole);
  return (
    <Field label={label} info={info} unit={unit} type="number" inputMode="decimal" value={txt} min={min} max={max} step={step} wide={wide}
      placeholder={placeholder} error={bad ? rangeText(min, max, whole) : undefined}
      onChange={(e) => { const t = e.target.value; setTxt(t); if (!t.trim() && placeholder) onChange(0); else if (fits(t, min, max, whole)) onChange(Number(t)); }}
      onBlur={() => { if (!bad) return; const c = clampTyped(txt, min, max, whole); setTxt(shown(c ?? value)); if (c != null) onChange(c); }} />
  );
}

/** A small number box inside a sentence, held to its range in the same way, the range said beside it while it's out. */
function InNum({ label, value, onChange, min = 0, max, step = 1, whole = false }: { label: string; value: number; onChange: (v: number) => void; min?: number; max?: number; step?: number; whole?: boolean }) {
  const [txt, setTxt] = useState(String(value));
  useEffect(() => setTxt(String(value)), [value]);
  const bad = !fits(txt, min, max, whole);
  return (
    <>
      <input className={`k-input k-in num${bad ? " bad" : ""}`} aria-label={label} type="number" inputMode="decimal" value={txt} min={min} max={max} step={step}
        aria-invalid={bad || undefined}
        onChange={(e) => { setTxt(e.target.value); if (fits(e.target.value, min, max, whole)) onChange(Number(e.target.value)); }}
        onBlur={() => { if (!bad) return; const c = clampTyped(txt, min, max, whole); setTxt(String(c ?? value)); if (c != null) onChange(c); }} />
      {bad && <span className="k-note k-bad" role="alert">{rangeText(min, max, whole)}</span>}
    </>
  );
}

/** Every exchange the builder trades on (NSE, BSE, MCX, NSE currency) keeps India's time: its times are IST. */
const ZONE = tzLabel(IST);

/** A time box inside a sentence: 24-hour, in the exchange's time, with the zone beside it. Something that isn't a time is
 * said, not silently put back (DB-004: "25:00" went back to 09:30). */
function InTime({ label, value, onChange }: { label: string; value: string; onChange: (v: string) => void }) {
  const { notify } = useApp();
  return <TimeInput small label={label} zone={ZONE} value={value} onChange={onChange}
    onInvalid={(typed) => notify(`"${typed}" isn't a time on the 24-hour clock (00:00 to 23:59), so ${label.toLowerCase()} stays ${value}.`)} />;
}

/** How a leg's strike is picked, and the number(s) the rule needs. */
function PickCell({ l, i, unit, upd, rules, step }: { l: OptLeg; i: number; unit: "points" | "strikes"; upd: (i: number, p: Partial<OptLeg>) => void; rules: boolean; step: number | null }) {
  const pick = l.pick ?? "offset";
  const n = (k: keyof OptLeg, d: number) => (l[k] as number | undefined) ?? d;
  return (
    <div className="k-leg-pick">
      <Select small label={`Leg ${i + 1} strike by`} value={pick} onChange={(v) => upd(i, { pick: v as StrikePick })}
        options={PICKS.map(([v, name]) => ({ value: v, label: `${name}${v !== "offset" && !rules ? " (Pro)" : ""}`, disabled: v !== "offset" && !rules && v !== pick }))} />
      {/* a distance in strikes is a whole number of them, at most 100 either side (DB-007: 2.5 and 1,000 strikes were taken) */}
      {pick === "offset" && <InNum label={`Leg ${i + 1} distance from the money`} value={l.offset} min={unit === "points" ? -5000 : -100} max={unit === "points" ? 5000 : 100}
        whole={unit === "strikes"} step={unit === "points" ? step ?? 1 : 1} onChange={(v) => upd(i, { offset: v })} />}
      {pick === "offset" && <span className="k-note">{unit}</span>}
      {(pick === "delta" || pick === "delta_range") && <InNum label={`Leg ${i + 1} delta`} value={n("delta", 0.2)} min={0.01} max={0.99} step={0.05} onChange={(v) => upd(i, { delta: v })} />}
      {pick === "delta_range" && <><span className="k-note">to</span><InNum label={`Leg ${i + 1} delta, high end`} value={n("deltaTo", 0.3)} min={0.01} max={0.99} step={0.05} onChange={(v) => upd(i, { deltaTo: v })} /></>}
      {pick === "premium" && <>
        <Select small label={`Leg ${i + 1} premium match`} value={l.premiumOp ?? "near"} onChange={(v) => upd(i, { premiumOp: v as OptLeg["premiumOp"] })}
          options={[{ value: "near", label: "nearest" }, { value: "gte", label: "at or above" }, { value: "lte", label: "at or below" }]} />
        <span className="opt-rs"><span className="k-note">₹</span><InNum label={`Leg ${i + 1} premium`} value={n("premium", 50)} min={0.05} max={1000000} step={5} onChange={(v) => upd(i, { premium: v })} /></span></>}
      {pick === "straddle_pct" && <><InNum label={`Leg ${i + 1} share of the straddle`} value={n("pct", 20)} min={1} max={200} step={5} onChange={(v) => upd(i, { pct: v })} /><span className="k-note">% of ATM straddle</span></>}
    </div>
  );
}

type LegRow = { l: OptLeg; i: number };

function LegsEditor({ s, set, preview, rules, step }: { s: OptionStrategy; set: (legs: OptLeg[]) => void; preview: OptPreview | null; rules: boolean;
  /** the underlying's strike step, when known (the chain's or the preview's) */
  step: number | null }) {
  const upd = (i: number, p: Partial<OptLeg>) => set(s.legs.map((l, j) => (j === i ? { ...l, ...p } : l)));
  const unit = s.offsetUnit === "points" ? "points" : "strikes";
  const picks = preview ? preview.legs.map((p, i) => [i, p.pick] as const).filter(([, w]) => !!w) : [];
  const usesRules = s.legs.some((l) => (l.pick ?? "offset") !== "offset");
  const rows: LegRow[] = s.legs.map((l, i) => ({ l, i }));
  const cols: Column<LegRow>[] = [
    { key: "side", header: "Buy or sell", cell: ({ l, i }) => <Select small label={`Leg ${i + 1} buy or sell`} value={l.side} onChange={(v) => upd(i, { side: v as OptLeg["side"] })} options={[{ value: "sell", label: "Sell" }, { value: "buy", label: "Buy" }]} /> },
    { key: "opt", header: "Type", cell: ({ l, i }) => <Select small label={`Leg ${i + 1} call or put`} value={l.opt} onChange={(v) => upd(i, { opt: v as OptLeg["opt"] })} options={[{ value: "CE", label: "Call (CE)" }, { value: "PE", label: "Put (PE)" }]} /> },
    { key: "by", header: "Strike by", info: HELP.optStrikeRule, cell: ({ l, i }) => <PickCell l={l} i={i} unit={unit} upd={upd} rules={rules} step={step} /> },
    { key: "lots", header: "Lots", cell: ({ l, i }) => <InNum label={`Leg ${i + 1} lots`} value={l.lots} min={1} max={50} whole onChange={(v) => upd(i, { lots: v })} /> },
    ...(preview ? [
      { key: "strike", header: "Strike", numeric: true, cell: ({ i }: LegRow) => { const p = preview.legs[i]; return p?.strike != null ? strikeText(p.strike) : (p?.pick ? "none fits" : "not listed"); } },
      { key: "fill", header: "Fill now", numeric: true, cell: ({ i }: LegRow) => { const p = preview.legs[i]; return p?.fill != null ? `${price(p.fill, "INR", preview.tick && preview.tick < 0.01 ? 4 : undefined)}${p.from_last ? " (last trade)" : ""}` : p?.no_live ? "no live quote" : "no quote"; } },
    ] : []),
    { key: "x", header: <span className="sr-only">Remove</span>, action: true, cell: ({ i }) => (s.legs.length > 1 ? <button type="button" className="chip-x" aria-label={`Remove leg ${i + 1}`} onClick={() => set(s.legs.filter((_, j) => j !== i))}>×</button> : null) },
  ];
  return (
    <div className="k-stack">
      {/* stacked on a phone, each leg a card with its labels, so Type, Strike by, Lots and Remove all show (DB-005) */}
      <div className="opt-legs"><DataTable stack label="Legs" columns={cols} rows={rows} rowKey={({ i }) => String(i)} /></div>
      {picks.length > 0 && (
        <ul className="k-list muted" data-testid="leg-picks">
          {picks.map(([i, w]) => <li key={i}>Leg {i + 1}: {w}</li>)}
        </ul>
      )}
      {usesRules && <p className="k-note">
        A rule picks its strike from the live quotes when the session enters (and at each re-centre), so the strike can differ from the one shown now.
        Deltas are the pricing model's estimates.{!rules && " Picking strikes by delta or premium is on the Pro plan; Price it now shows what a rule would pick."}
      </p>}
      {s.legs.length < 8 ? <button type="button" className="btn quiet sm k-btn-end"
        onClick={() => set([...s.legs, { side: "buy", opt: "CE", offset: s.offsetUnit === "points" ? 6 * (step ?? 100) : 6, lots: 1 }])}>Add a leg</button>
        : <p className="k-note" data-testid="legs-max">Eight legs is the most a structure can have. Remove one to add another.</p>}
    </div>
  );
}

const points = (xs: number[], tick?: number | null) => xs.map((b) => levelText(b, tick)).join(" and ");
const share = (v: number | null) => (v == null ? "–" : v > 0 && v < 0.005 ? "under 0.01%" : `${v.toFixed(2)}%`);
const asOf = (d: string) => fmtDate(d);

/** What opening and closing the structure once costs, line by line, and what that does to its numbers. */
function Charges({ c }: { c: OptCharges }) {
  type Line = { key: string; label: string; amount: number };
  const cols: Column<Line>[] = [
    { key: "label", header: "Charge", rowHeader: true, cell: (r) => r.label },
    { key: "amount", header: "Amount", numeric: true, cell: (r) => inr(r.amount, 2) },
  ];
  // a sold structure whose most it can make is the premium it takes in: one figure, not the same one twice
  const sameAsPremium = c.credit && c.max_profit != null && Math.abs(c.max_profit - c.premium) < 0.5;
  return (
    <div className="k-stack" data-testid="opt-charges">
      <StatRow label="Charges">
        <Stat label="Charges to open and close" value={inr(c.total, 2)} />
        {sameAsPremium
          ? <Stat label="Charges as % of premium" value={share(c.pct_of_premium)} note="the premium is also the most it can make" />
          : <>
            <Stat label="Charges as % of premium" value={share(c.pct_of_premium)} />
            <Stat label="Charges as % of the most it can make" value={c.max_profit == null ? "No ceiling" : share(c.pct_of_max_profit)} />
          </>}
        {c.credit
          ? <Stat label="Premium kept after charges" value={optMoney(c.premium_after)} />
          : <Stat label="Most it can make after charges" value={c.max_profit_after == null ? "Unlimited" : optMoney(c.max_profit_after)} />}
      </StatRow>
      <Disclosure className="opt-charge-lines" summary="Charges line by line">
        <DataTable label="Charges line by line" columns={cols} rows={c.items} rowKey={(r) => r.key} foot={{ label: "Total", amount: inr(c.total, 2) }} />
        <p className="k-note">
          {c.orders} orders at {inr(c.brokerage_per_order)} brokerage each{c.freeze ? `; orders above ${c.freeze.toLocaleString("en-IN")} units go in slices, each one an order` : ""}.
          Every leg opened and closed once at the fill shown. Rates as of {asOf(c.rates_as_of)}. {STT_NOTE}
        </p>
      </Disclosure>
    </div>
  );
}

/** The priced structure: a summary card (most it can make and lose, breakevens, margin), then the payoff and the charges. */
function Payoff({ p, s }: { p: OptPreview; s: OptionStrategy }) {
  const { me } = useApp();
  const f = useMemo(() => payoff(p), [p]);
  const c = p.charges;
  const whatif = !!me?.plan_info?.features?.options_whatif;
  const [rollOpen, setRollOpen] = useState(false);
  const g = p.greeks;
  // each priced leg with its model inputs, for the Greeks, the today curve and the what-if
  const rows: ModelRow[] = useMemo(() => {
    if (!g) return [];
    let m = 0;
    return p.legs.flatMap((l, i) => {
      if (l.strike == null || l.fill == null) return [];
      const gi = g.legs[i];
      const ml = gi?.iv ? g.model_legs[m++] ?? null : null;
      const qty = l.lots * p.units * p.lot;
      return [{ label: legName(l.side, l.strike, l.opt), held: { side: l.side, opt: l.opt, strike: l.strike, qty, fill: l.fill }, g: gi, m: ml }];
    });
  }, [p, g]);
  const before = c ? c.breakevens : f.breakevens;
  // exact bounds at expiry (the price can fall to zero; only calls can run on above the top strike), from the server
  // when it has priced the charges, else the same sums here
  const best = c ? c.max_profit : f.maxProfit, worst = c ? c.max_loss : f.maxLoss;
  // the chart spans 10% either side of today's price; say where a bound lies when it's outside that
  const lo = f.xs[0], hi = f.xs[f.xs.length - 1];
  const outside = (v: number | null, x: number) => v != null && (x < lo || x > hi) ? levelText(x, p.tick) : null;
  const bestOut = outside(best, f.bestAt), worstOut = outside(worst, f.worstAt);
  const curves: PayoffCurve[] = [{ id: "expiry", label: "At expiry", values: f.ys },
    ...(c ? [{ id: "after", label: "After charges", values: f.ys.map((y) => y - c.total), dash: "4 4", width: 1.4 }] : [])];
  const markers: PayoffMarker[] = [{ x: p.spot, label: `Spot ${levelText(p.spot, p.tick)}`, kind: "spot" as const },
    // each breakeven's label sits on the side away from the spot, so both read beside the spot's
    ...before.map((x) => ({ x, label: `Breakeven ${levelText(x, p.tick)}`, kind: "breakeven" as const, side: x < p.spot ? "left" as const : "right" as const })),
    // after charges they sit a few points inside: lines only, the numbers are in the note under the chart
    ...(c ? c.breakevens_after.map((x) => ({ x, label: "", kind: "other" as const })) : [])];
  // priced on the last recording (the live feed offline): said once, over everything (DB-001); its last trades are the close's
  const stale = p.recorded ? "" : staleQuoteLine(p.from_last ?? p.legs.filter((l) => l.from_last).length, p.legs.length);
  return (
    <>
      {p.recorded && <Notice tone="warn" role="status" className="opt-recorded">{recordedLine(recordedAt(p.as_of))}</Notice>}
      {stale && <Notice tone="warn" role="status" className="opt-stale">{stale}</Notice>}
      {p.impossible && <Notice tone="warn" role="status" className="opt-impossible">{p.impossible}</Notice>}
      <Card label="Summary">
        <CardHead title="Summary" info="Worked out at expiry from the fills shown, with the legs held to the end. Paper trades close at your square-off time, usually well before expiry, so they rarely reach these extremes." />
        <StatRow label="Priced structure">
          <Stat label={f.credit >= 0 ? "Premium collected" : "Premium paid"} value={optMoney(Math.abs(f.credit))} note={f.credit >= 0 ? "taken in when opened" : "paid when opened"} />
          <Stat testId="opt-max-profit" label="Most it can make" value={best == null ? "Unlimited" : optMoney(best)} tone={best == null ? undefined : "up"}
            note={c && c.max_profit_after != null ? `${optMoney(c.max_profit_after)} after charges` : undefined} />
          <Stat testId="opt-max-loss" label="Most it can lose" value={worst == null ? "Unlimited" : optMoney(worst)} tone={worst == null ? undefined : "down"}
            note={c && c.max_loss_after != null ? `${optMoney(c.max_loss_after)} after charges` : undefined} />
          {/* two breakevens are two tiles ("Lower" and "Upper"): "22,343 and 23,057" in one tile wrapped to two lines and pushed its note below its neighbours' (LIVE1A-015) */}
          {before.length === 2
            ? before.map((x, i) => (
              <Stat key={i} testId={i === 0 ? "opt-be-stat" : "opt-be-stat-upper"} label={i === 0 ? "Lower breakeven" : "Upper breakeven"} value={levelText(x, p.tick)}
                note={c ? (c.breakevens_after.length === 2 ? `${levelText(c.breakevens_after[i], p.tick)} after charges` : c.breakevens_after.length ? `${points(c.breakevens_after, p.tick)} after charges` : "none after charges") : undefined} />
            ))
            : <Stat testId="opt-be-stat" label={before.length === 1 ? "Breakeven" : "Breakevens"} value={before.length ? points(before, p.tick) : "None"}
              note={c ? (c.breakevens_after.length ? `${points(c.breakevens_after, p.tick)} after charges` : "none after charges") : undefined} />}
          <Stat testId="opt-margin" label="Margin needed" value={p.margin != null ? inr(p.margin) : "Not available"}
            note={p.margin != null ? "the broker's figure for these legs, asked when priced" : p.recorded ? "the broker's figure needs the live feed" : "the broker didn't give one; price it again"} />
        </StatRow>
      </Card>
      <Card label="Payoff">
        <CardHead title="Profit or loss across prices" />
        {p.model && rows.length > 0 ? (
          <ModelPanel model={p.model} rows={rows} xs={f.xs} expiry={curves} markers={markers} charges={c ? c.total : null}
            chargesLabel="the round trip's charges" whatif={whatif} plan="Pro" name={s.underlying} testId="opt-model"
            ariaLabel="Profit or loss at expiry and today across prices" />
        ) : (
          <PayoffChart ariaLabel="Profit or loss at expiry across prices" height={220} xs={f.xs} testId="payoff-chart"
            format={(v) => inr(v)} axisFormat={axisInrFor(Math.max(0, ...curves.flatMap((x) => x.values.map((v) => Math.abs(v ?? 0)))))} xFormat={(x) => levelText(x, p.tick)}
            curves={curves} markers={markers} />
        )}
        {c && <Charges c={c} />}
        {/* what the chart and the figures rest on, once, after them (LIVE1A-016) */}
        <Disclosure className="opt-explain" summary="How these figures are worked out">
          <p className="k-note" data-testid="opt-breakevens">
            At expiry, if held to the end{c ? "; the dashed line is after charges" : ", before costs"}.{" "}
            {before.length > 0 && <>Breaks even at {points(before, p.tick)}{c ? " before charges" : ""}. </>}
            {c && (c.breakevens_after.length > 0 ? <>After charges: {points(c.breakevens_after, p.tick)}. </> : <>After charges it doesn't break even at any price. </>)}
            {bestOut != null && <>The most it can make is reached at {bestOut}, outside the chart. </>}
            {worstOut != null && <>The most it can lose is reached at {worstOut}, outside the chart. </>}
            Paper trades close at your square-off time, usually well before expiry, so they rarely reach these extremes.
            {p.model && rows.length > 0 && " The today line is the pricing model's value of the position now, at each option's current IV; it is an estimate, not a quote."}
          </p>
        </Disclosure>
        {whatif && p.model && rows.length > 0 && (
          <Disclosure className="opt-charge-lines" testId="roll-fold" summary="Roll a leg: preview" onToggle={setRollOpen}>
            {rollOpen && <RollPreview legs={rows.map(({ label, held }) => ({ label, held }))} exchange={s.exchange} underlying={s.underlying}
              expiry={p.expiry} strikes={p.strikes} expiries={p.expiries ?? [p.expiry]} step={p.step} brokerage={s.costs.brokerage} freeze={p.freeze} />}
          </Disclosure>
        )}
      </Card>
    </>
  );
}

/** The chain's own CSV: every strike with each side's bid, ask, last trade, open interest and Greeks. */
type ChainRow = OptChain["rows"][number];
const CHAIN_CSV: Column<ChainRow>[] = [{ key: "k", header: "Strike", cell: (r) => r.strike, csv: (r) => r.strike }, ...([["Call", "ce", "ce_g"], ["Put", "pe", "pe_g"]] as const).flatMap(([side, q, g]): Column<ChainRow>[] => [
  ...([["bid", "bid"], ["ask", "ask"], ["last", "ltp"], ["close before", "close"], ["volume", "volume"], ["OI (shares)", "oi"]] as const).map(([w, k]) => ({ key: `${q}${k}`, header: `${side} ${w}`, cell: () => null, csv: (r: ChainRow) => r[q]?.[k] ?? "" })),
  ...(["iv", "delta", "gamma", "theta", "vega"] as const).map((k) => ({ key: `${g}${k}`, header: `${side} ${k === "iv" ? "IV" : k}`, cell: () => null, csv: (r: ChainRow) => r[g]?.[k] ?? "" }))])];

/** The live chain, read once its row is opened. */
function Chain({ s }: { s: OptionStrategy }) {
  const { fail, markets } = useApp();
  const [chain, setChain] = useState<OptChain | null>(null);
  const [busy, setBusy] = useState(false);
  const load = async () => {
    setBusy(true);
    try { setChain(await api<OptChain>(`/options/chain?exchange=${s.exchange}&underlying=${encodeURIComponent(s.underlying)}&expiry=${s.expiry}`)); }
    catch (e) { fail(e); } finally { setBusy(false); }
  };
  useEffect(() => { void load(); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  // the open chain again each minute while its exchange trades, in place (no skeleton); a read that fails keeps the chain shown (LIVE-1)
  useMarketRefresh([s.exchange === "NFO" || s.exchange === "BFO" ? "IN" : s.exchange], () => {
    api<OptChain>(`/options/chain?exchange=${s.exchange}&underlying=${encodeURIComponent(s.underlying)}&expiry=${s.expiry}`).then(setChain).catch(() => undefined);
  }, !!chain && !busy);
  const [view, setView] = useState<"quotes" | "greeks">("quotes");
  type CRow = OptChain["rows"][number];
  const q = (x: { bid: number | null; ask: number | null; ltp: number | null } | null) => x ? `${x.bid ?? "–"} / ${x.ask ?? "–"}` : "–";
  const greeks = view === "greeks" && !!chain?.model;
  const g = (side: "ce_g" | "pe_g", f: (g: OptionGreeks) => ReactNode, key: string, header: string): Column<CRow> => ({
    key: `${side}${key}`, header, numeric: true, cell: (r) => { const x = r[side]; return x?.iv ? f(x) : "–"; } });
  const n = (v: number, dp: number) => (v < 0 ? "−" : "") + Math.abs(v).toFixed(dp);
  const callGreeks: Column<CRow>[] = [
    g("ce_g", (x) => <>{(x.iv! * 100).toFixed(1)}%{x.iv_from === "atm" && <AtmIv />}</>, "iv", "Call IV"), g("ce_g", (x) => n(x.delta!, 2), "d", "Call delta"),
    g("ce_g", (x) => String(+x.gamma!.toPrecision(2)), "g", "Call gamma"), g("ce_g", (x) => n(x.theta!, 2), "t", "Call theta"), g("ce_g", (x) => n(x.vega!, 2), "v", "Call vega")];
  const putGreeks: Column<CRow>[] = [
    g("pe_g", (x) => <>{(x.iv! * 100).toFixed(1)}%{x.iv_from === "atm" && <AtmIv />}</>, "iv", "Put IV"), g("pe_g", (x) => n(x.delta!, 2), "d", "Put delta"),
    g("pe_g", (x) => String(+x.gamma!.toPrecision(2)), "g", "Put gamma"), g("pe_g", (x) => n(x.theta!, 2), "t", "Put theta"), g("pe_g", (x) => n(x.vega!, 2), "v", "Put vega"),
  ];
  // each side reads outward from the strike: what it trades at, then how much of it is open and traded (31 Dec: the last price and the volume were sent and never shown)
  const side = (k: "ce" | "pe", w: string): Column<CRow>[] => [
    { key: `${k}q`, header: `${w} bid / ask`, numeric: true, cell: (r) => q(r[k]) },
    { key: `${k}l`, header: `${w} last`, numeric: true, cell: (r) => r[k]?.ltp?.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 4 }) ?? "–" },
    { key: `${k}o`, header: `${w} OI (shares)`, numeric: true, cell: (r) => r[k]?.oi?.toLocaleString("en-IN") ?? "–" },
    { key: `${k}v`, header: `${w} volume`, numeric: true, cell: (r) => r[k]?.volume?.toLocaleString("en-IN") ?? "–" }];
  // the strike stands between the calls and the puts; on a phone it is the first column and stays in view while the rest is swiped (31 Dec: it was off the screen, so no figure said which strike it was)
  const phone = usePhone(), strikeCol: Column<CRow> = { key: "k", header: "Strike", numeric: true, rowHeader: phone, cell: (r) => <b>{r.strike.toLocaleString("en-IN", { maximumFractionDigits: 2 })}</b> };
  const across = (calls: Column<CRow>[], puts: Column<CRow>[]) => (phone ? [strikeCol, ...calls, ...puts] : [...calls, strikeCol, ...puts]);
  const quoteCols = across(phone ? side("ce", "Call") : side("ce", "Call").reverse(), side("pe", "Put"));
  // Indian index and stock options trade in the Indian market's hours; outside them the prices are the last ones struck (R20-012)
  // a recorded chain (the live feed offline) says so and when, as the payoff above does (DB-001)
  const stamp = chain?.recorded ? `recorded chain as of ${recordedAt(chain.as_of)} (last close)`
    : chainStamp({ market: s.exchange === "NFO" || s.exchange === "BFO" ? markets.find((m) => m.id === "IN") : null,
      times: [chain?.spot_ts, ...(chain?.rows ?? []).flatMap((r) => [r.ce?.ts, r.pe?.ts])] });
  const atm = (r: CRow): Record<string, string> => (r.strike === chain?.atm ? { "data-atm": "1", className: "atm" } : {});
  return (
    <>
      <p className="k-note">Prices, open interest, volume, IV and Greeks{chain ? `, ${stamp}` : ""}.</p>
      {busy && <Skeleton label="Loading the chain" />}
      {chain && (
        <div className="k-stack">
          <div className="k-spread k-small">
            <span>{s.underlying} {chain.spot != null ? (s.exchange === "CDS" ? money(chain.spot, "INR", 4) : price(chain.spot, "INR")) : ""}{chain.spot_from === "spot" ? " (spot rate: the future has no live quote)" : ""} · expiry {chain.expiry && expiryName(chain.expiry)}{chain.lot ? ` · lot ${chain.lot}` : ""}</span>
            <span className="k-row">
              {chain.model && <Seg label="Chain columns" value={view} options={[{ value: "quotes", label: "Prices" }, { value: "greeks", label: "IV and Greeks" }]} onChange={(v) => setView(v as "quotes" | "greeks")} />}
              <CsvButton name={`option chain ${s.underlying}`} label="Option chain" columns={CHAIN_CSV} rows={chain.rows} />
              <button type="button" className="btn quiet sm" onClick={load}>Refresh</button>
            </span>
          </div>
          <div data-testid={greeks ? "chain-greeks" : "chain-quotes"}>
            <DataTable grid label={greeks ? "Option chain, IV and Greeks" : "Option chain, prices, open interest and volume"} columns={greeks ? across(callGreeks, putGreeks) : quoteCols} rows={chain.rows} rowKey={(r) => String(r.strike)} rowAttrs={atm} />
          </div>
          {greeks && chain.model && <ModelInputs m={chain.model} extra={chain.rows.some((r) => r.ce_g?.iv_from === "atm" || r.pe_g?.iv_from === "atm") ? `Per option. ${ATM_IV}` : "Per option."} />}
        </div>
      )}
    </>
  );
}

const LOTS = [...[1, 2, 3, 5, 10, 20, 50].map((n) => ({ value: String(n), label: n === 1 ? "One lot" : `${n} lots` })), { value: "fit", label: "What the capital fits" }];
const REACH = [{ value: "fit", label: "That matter" }, { value: "5", label: "5% either side" }, { value: "10", label: "10% either side" }], LINE = [{ value: "expiry", label: "At expiry" }, { value: "today", label: "Today too" }];

/** "Profitability of Individual Traders in the Equity Derivatives Segment (FY25-FY26)", SEBI, August 2026: "The share of loss-making individuals declined 3.2 percentage points, to 87.7% in FY26" (net, after costs). */
const SEBI_STUDY = "https://www.sebi.gov.in/sebi_data/attachdocs/aug-2026/1787233506209.pdf";

export function OptionsPage() {
  const { fail, notify, refreshMe, notebooks, me, markets, dataOffline, dataNote } = useApp();
  const feats = me?.plan_info?.features;
  const rulesOk = feats ? !!feats.strike_rules : true, vixOk = feats ? !!feats.vix_filter : true, canStart = feats ? feats.options !== false : true;
  // entering on a notebook's signal is on Pro: said on the choice and the Start button, not first at Start
  const signalOk = feats ? !!feats.options_signal : true;
  const nav = useNavigate();
  const plansToast = usePlansToast();
  const [s, setS] = useState<OptionStrategy>(loadDraft);
  const [restored, setRestored] = useState(hadDraft);
  const [unds, setUnds] = useState<Underlying[] | null>(null);
  const [offline, setOffline] = useState<string | null>(null);
  const [recheck, setRecheck] = useState(0);        // "Check again" under the offline note reads the underlyings again (RC6-007)
  const [preview, setPreview] = useState<OptPreview | null>(null);
  const [pricing, setPricing] = useState(false);
  const [starting, setStarting] = useState(false);
  const [confirmStart, setConfirmStart] = useState(false);
  const [confirmReset, setConfirmReset] = useState(false);
  const [rows, setRows] = useState<LiveRow[] | null>(null);
  const [notes, setNotes] = useState<string[]>(loadNotes);
  // a page with nothing kept from before opens on the next expiry that isn't today (the owner, 29 Dec)
  const fresh = useRef(!hadDraft()), freshExpiry = (list: Underlying[]) => firstExpiry(list.find((u) => u.exchange === "NFO" && u.name === "NIFTY")?.expiries, dayIn(new Date(), IST) ?? "");
  const live = (rows ?? []).filter((x) => x.status === "running" || x.status === "paused");     // the stopped ones fold away

  useEffect(() => {
    // offline, the indices with a recorded chain are what can be priced, on that recording (DB-001)
    // LIVE18B-008: one answer, never a 503 while the feed is offline (it was a 503 on every load, then /options/recorded: a second round trip)
    // (a plain list, the answer without ?offline=list, is the live list)
    api<{ offline: string | null; rows: Underlying[] } | Underlying[]>("/options/underlyings?offline=list")
      .then((u) => {
        const list = Array.isArray(u) ? u : u.rows ?? [];
        setUnds(list); setOffline(Array.isArray(u) ? null : u.offline ?? null);
        if (fresh.current) { const e = freshExpiry(list); if (e !== "current") setS((x) => ({ ...x, expiry: e })); }
      })
      .catch((e: ApiError) => { setOffline(e.message); setUnds([]); });
    if (recheck) return;                             // the sessions, the draft and an imported structure are read once
    api<LiveRow[]>("/live/sessions").then((r) => setRows(r.filter((x) => x.instrument?.type === "OPTIONS"))).catch(() => setRows([]));
    try {
      const imp = sessionStorage.getItem(IMPORTED);
      if (imp) {
        sessionStorage.removeItem(IMPORTED);
        const d = JSON.parse(imp) as { strategy: OptionStrategy; notes: string[] };
        fresh.current = false; setS(mergeDraft(blankOptions(), d.strategy)); setNotes(d.notes || []); setRestored(false);
      }
    } catch { /* nothing imported */ }
  }, [recheck]);
  useEffect(() => { try { localStorage.setItem(DRAFT, JSON.stringify(s)); } catch { /* storage off */ } }, [s]);
  useEffect(() => { try { if (notes.length) localStorage.setItem(NOTES, JSON.stringify(notes)); else localStorage.removeItem(NOTES); } catch { /* storage off */ } }, [notes]);

  const patch = useCallback((p: Partial<OptionStrategy>) => { fresh.current = false; setS((x) => ({ ...x, ...p })); setPreview(null); }, []);
  const und = unds?.find((u) => u.exchange === s.exchange && u.name === s.underlying);
  const popular = (unds?.length ? unds.filter((u) => u.popular) : POPULAR_FALLBACK.map((u) => ({ ...u, venue: u.exchange === "BFO" ? "BSE" : u.exchange === "MCX" ? "MCX" : u.exchange === "CDS" ? "NSE currency" : "NSE" }))).slice(0, 5);
  // offline, only an index with a recorded chain can be priced (on that recording); the others wait for the live feed
  const recordedUnd = !!offline && !!und?.recorded;
  // a name the person typed stays; one the builder made up follows the strategy, underlying and rules
  const named = (next: string) => (isAutoName(s.name, s.underlying) ? { name: next } : {});
  const pickUnderlying = (exchange: OptionStrategy["exchange"], name: string) => {
    const t = s.exchange !== exchange ? sessionFor(exchange) : null;
    const st = STRUCTURES.find((x) => x.id === s.structure);
    patch({ exchange, underlying: name, expiry: "current", ...(t ? { timing: { ...s.timing, ...t } } : {}),
      ...named(`${name} ${st ? st.name.toLowerCase() : "options"}`) });
  };
  const openRow = useOpenRow("options");
  // (the chain had a box of its own until 30 Dec: a link kept from then opens the one it is in now)
  useEffect(() => { if (new URLSearchParams(location.search).get("open")?.split(",").includes("opt-chain")) openRow("opt-more"); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const pickStructure = (id: string) => {
    // legs of your own: a made-up name stops naming a structure it no longer is (R61-003: "NIFTY short straddle" over three legs)
    if (id === "custom") { patch({ structure: "custom", ...named(`${s.underlying} options`) }); openRow("opt-legs"); return; }
    const st = STRUCTURES.find((x) => x.id === id)!;
    patch({ structure: id, offsetUnit: st.unit, legs: st.legs.map((l) => ({ ...l })), ...named(`${s.underlying} ${st.name.toLowerCase()}`) });
  };
  const hasShort = s.legs.some((l) => l.side === "sell");
  // the underlying's strike step (NIFTY 50, BANKNIFTY 100, USDINR 0.25), from the priced preview or the chain, kept per
  // underlying: every edit clears the preview, and the step mustn't go with it
  const undKey = `${s.exchange}:${s.underlying}`;
  const [steps, setSteps] = useState<Record<string, number>>({});
  useEffect(() => { if (preview?.step) setSteps((x) => ({ ...x, [undKey]: preview.step })); }, [preview, undKey]);
  const step = preview?.step ?? steps[undKey] ?? null;
  const switchUnit = async (to: "strikes" | "points") => {
    if (to === s.offsetUnit) return;
    let k: number | null = step;
    if (!k) {     // not priced yet: the chain says the step
      try { k = (await api<OptChain>(`/options/chain?exchange=${s.exchange}&underlying=${encodeURIComponent(s.underlying)}&expiry=${s.expiry}`)).step ?? null; }
      catch { k = null; }
      const got = k;
      if (got) setSteps((x) => ({ ...x, [undKey]: got }));
    }
    if (!k) { notify(`${s.underlying}'s strike step isn't known yet, so the distances can't be turned into ${to}. Price it first, then switch.`); return; }
    patch({ offsetUnit: to, legs: offsetsIn(s.legs, to, k) });
  };

  const price_ = async () => {
    setPricing(true);
    try { setPreview(await api<OptPreview>("/options/preview", { method: "POST", body: { strategy: s } })); }
    catch (e) { fail(e); } finally { setPricing(false); }
  };
  const startWhen = startWhenText(s.timing, s.signal);
  const start = async () => {
    setConfirmStart(false);
    setStarting(true);
    try {
      // the notebook's rules as they are now, read right before Start: an edit made since they were picked is what runs
      let strategy = s;
      if (s.signal?.notebook) {
        const fresh = await readSignal(s.signal.notebook);
        if (!fresh) return;
        strategy = { ...s, signal: fresh };
        setS((x) => ({ ...x, signal: fresh }));
      }
      const snap = await api<{ id: string }>("/options/sessions", { method: "POST", body: { strategy } });
      track("paper trading started", { kind: "options" });
      refreshMe();
      nav(`/options/s/${snap.id}`);
    } catch (e) {
      const err = e as ApiError;
      if (err.code === "live_limit" || err.code === "trial_ended") plansToast(err.message);
      else fail(e);
    } finally { setStarting(false); }
  };
  const exportIt = () => {
    const blob = new Blob([JSON.stringify({ stratlab: "options", version: 1, strategy: s }, null, 2)], { type: "application/json" });
    const file = `${s.name.replace(/[^\w-]+/g, "-").toLowerCase()}.json`;
    download(blob, file);
    // said, with what the file keeps relative (DB-009: it downloaded silently, "expiry": "current" unexplained)
    notify(`Saved ${file}. It keeps the expiry as a choice (${({ current: "Nearest", next: "Next", month: "Monthly" } as Record<string, string>)[s.expiry] ?? s.expiry}), not a date, so importing it later uses the expiry of that day.`);
  };

  const [sigBusy, setSigBusy] = useState(false);
  const [ruleMode, setRuleMode] = useState(() => !!s.signal || new URLSearchParams(location.search).get("enter") === "rules");
  /** A notebook's rules as they are now, as the signal to enter on; null (said) when they can't be used. */
  const readSignal = async (id: string) => {
    const nb = await api<Notebook>(`/notebooks/${id}`);
    if (!["5m", "15m", "1h"].includes(nb.strategy.tf)) {
      notify(`"${nb.name}" uses daily candles. Option trades close every day, so pick rules on 5-minute, 15-minute or hourly candles.`);
      return null;
    }
    return signalFrom(nb, s.signal, new Date().toISOString());
  };
  const pickRules = async (id: string, say = true) => {
    if (!id) return;
    setSigBusy(true);
    try {
      const signal = await readSignal(id);
      if (!signal) return;
      // the same notebook picked again: its rules are read again, nothing else changes
      if (s.signal?.notebook === id) { patch({ signal }); if (say) notify(`${signalLine(signal)}.`); return; }
      const nb = { name: signal.name };
      // a directional signal usually buys an option; swap out the default short straddle
      const bc = STRUCTURES.find((x) => x.id === "buy_call")!;
      if (s.structure === "short_straddle") {
        patch({ signal, structure: "buy_call", offsetUnit: bc.unit, legs: bc.legs.map((l) => ({ ...l })), ...named(`${s.underlying} options on ${nb.name}`) });
        notify("Switched the structure to Buy a call. Change it above if you want something else.");
      } else patch({ signal, ...named(`${s.underlying} options on ${nb.name}`) });
    } catch (e) { fail(e); } finally { setSigBusy(false); }
  };
  useEffect(() => {   // "Bull call spread every week" on Trade home opens that structure
    const id = new URLSearchParams(location.search).get("structure");
    if (id && STRUCTURES.some((x) => x.id === id)) pickStructure(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  useEffect(() => {   // "Trade it with options" on a verdict hands over its notebook
    // its rules are read now even when the draft already has that notebook: the copy in the draft may be days old
    const id = new URLSearchParams(location.search).get("nb");
    if (id) pickRules(id, false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const sigTf = s.signal ? ({ "5m": "5-minute", "15m": "15-minute", "1h": "hourly" } as Record<string, string>)[s.signal.rules.tf] : "";
  const r = s.risk, t = s.timing, rc = s.recenter, z = s.sizing, c = s.costs;
  const setRisk = (p: Partial<OptionStrategy["risk"]>) => patch({ risk: { ...r, ...p } });
  const setTiming = (p: Partial<OptionStrategy["timing"]>) => patch({ timing: { ...t, ...p } });
  const setRc = (p: Partial<OptionStrategy["recenter"]>) => patch({ recenter: { ...rc, ...p } });
  const setZ = (p: Partial<OptionStrategy["sizing"]>) => patch({ sizing: { ...z, ...p } });
  const setC = (p: Partial<OptionStrategy["costs"]>) => patch({ costs: { ...c, ...p } });
  const lossOpts = [{ value: "none", label: "Off" }, { value: "amount", label: "₹" }, { value: "credit_pct", label: "% of premium" }];
  // a stop or target switched between ₹ and % of the premium is converted at the priced premium, or cleared and said
  const switchLimit = (k: "stop" | "tgt", to: OptionStrategy["risk"]["stopType"]) => {
    const from = k === "stop" ? r.stopType : r.tgtType;
    const x = convertOptLimit(k === "stop" ? r.stop : r.tgt, from, to, preview ? payoff(preview).credit : null, k === "stop" ? "stop" : "target");
    setRisk(k === "stop" ? { stopType: to, stop: x.value } : { tgtType: to, tgt: x.value });
    if (x.note) notify(x.note);
  };
  const legsText = s.legs.map((l) => `${l.side === "sell" ? "Sell" : "Buy"} ${l.lots > 1 ? l.lots + "× " : ""}${legWords(l, s.offsetUnit)}`).join(" · ");
  const vf = s.vix;
  const expiryNames: Record<string, string> = { current: "the nearest expiry", next: "the next expiry", month: "the monthly expiry" };
  // the picture on top (Release 241): the index's last kept chain, read once per index and expiry, until the structure is priced on real quotes
  const { view, set: setView, reset: resetView } = useViewState("options", OPT_VIEW, OPT_VIEW_ALLOWED);
  const keepable = s.exchange === "NFO" || s.exchange === "BFO";
  const [kept, setKept] = useState<{ key: string; chain: OptChain } | null>(null);
  const keptKey = `${s.underlying}|${s.expiry}`;
  useEffect(() => {
    if (!keepable) return;
    let on = true;
    const none: OptChain = { expiry: null, rows: [], spot: null };
    api<OptChain>(`/options/kept?underlying=${encodeURIComponent(s.underlying)}&expiry=${s.expiry}`).then((chain) => on && setKept({ key: keptKey, chain })).catch(() => on && setKept({ key: keptKey, chain: none }));
    return () => { on = false; };
  }, [keptKey, keepable]); // eslint-disable-line react-hooks/exhaustive-deps
  const chainNow = keepable ? (kept?.key === keptKey ? kept.chain : null) : { expiry: null, rows: [], spot: null };
  const exp = pickedExpiry(und?.expiries, s.expiry), lot = lotOf(und, s.expiry);
  // the lot is read off the kept chain itself, else the one this page already shows for the expiry
  const drawn = useMemo(() => (preview ? onPreview(preview) ?? "These legs have no price to draw the picture on; the reason is said below." : chainNow ? onChain(s, chainNow.lot ? chainNow : { ...chainNow, lot }) : null), [preview, chainNow, s, lot]); // eslint-disable-line react-hooks/exhaustive-deps
  // Nearest and Monthly one contract: said from the expiry calendar (monthly-only, or this week's weekly being the month's last, moved
  // for a holiday when it was), never "monthly expiries only" for an index with weeklies (LIVE11B-005)
  const sameExpiry = sameExpiryNote(s.underlying, und?.expiries, optionsMarket(markets, s.exchange)?.holidays, shortDay);
  // the times checked against each other and the exchange's hours (DB-004)
  const hours = optionsMarket(markets, s.exchange)?.hours ?? FALLBACK_HOURS[s.exchange];
  const timeIssues = timingIssues(s.timing, hours?.open, hours?.close);
  // a stop or target of 0 is off, as the paper engine and the backtest read it (Release 226: "stopping out if the loss reaches 0% of the premium")
  const stopWord = !limitOn(r.stopType, r.stop) ? "" : `, stopping out if the loss reaches ${r.stopType === "amount" ? inr(r.stop) : `${r.stop}% of the premium`}`;
  const tgtWord = !limitOn(r.tgtType, r.tgt) ? "" : ` and taking profit at ${r.tgtType === "amount" ? inr(r.tgt) : `${r.tgt}% of the premium`}`;
  const words = `${s.name}: ${legsText}, on ${expiryNames[s.expiry] ?? `the ${s.expiry} expiry`}. ${s.signal ? `Enters whenever "${s.signal.name}" signals a trade, from ${t.entry} to ${t.lastEntry} ${ZONE}` : `Enters at ${t.entry} ${ZONE}, no later than ${t.lastEntry} ${ZONE}`}, and exits by ${t.squareoff} ${ZONE}${stopWord}${tgtWord}.`;
  const blocked = starting || !!offline || !canStart || (ruleMode && (!s.signal || !signalOk)) || timeIssues.length > 0 || notes.length > 0;
  const moreOn = [t.maxEntries > 1, t.cooldown > 0, r.dailyLoss > 0, hasShort && r.legStopPct > 0, r.trailAfter > 0, hasShort && rc.enabled, z.mode === "margin", c.brokerage > 0 && c.brokerage !== 20].filter(Boolean).length;
  const whenText = `${ruleMode ? "on a notebook's rules" : `in at ${t.entry}`}, out by ${t.squareoff}, ${limitOn(r.stopType, r.stop) ? `stop at ${r.stopType === "amount" ? inr(r.stop) : `${r.stop}% of the premium`}` : "no stop"}, ${limitOn(r.tgtType, r.tgt) ? `target ${r.tgtType === "amount" ? inr(r.tgt) : `${r.tgt}% of the premium`}` : "no target"}${vf ? ", India VIX filter on" : ""}`;
  const many = z.mode === "margin" ? "fit" : LOTS.some((o) => o.value === String(z.lots)) ? String(z.lots) : `c:${z.lots}`;
  // Nearest, Next and Monthly move on by themselves; under them every listed expiry by its own date
  const rolling = expiryChoices(und?.expiries, s.expiry, shortDay), dated = [...new Set([...(rolling.value === "date" ? [s.expiry] : []), ...(und?.expiries ?? [])])].sort();
  const ends = { value: rolling.value === "date" ? s.expiry : rolling.value, options: [...rolling.options, ...dated.map((e) => ({ value: e, label: fmtDate(e, { weekday: true }), group: "One expiry, by its date" }))] };
  const chips = filterChips([
    { label: "Options on", value: s.exchange === "NFO" && s.underlying === "NIFTY" ? "" : s.underlying, onRemove: () => pickUnderlying("NFO", "NIFTY") },
    { label: "Ends", value: ends.value, fallback: "current", options: ends.options, onRemove: () => patch({ expiry: "current" }) },
    { label: "How many", value: many, fallback: "1", options: LOTS, unit: "lots", onRemove: () => setZ({ mode: "lots", lots: 1 }) },
    { label: "Levels", value: view.reach, fallback: "fit", options: REACH, unit: "% either side", onRemove: () => resetView(["reach"]) },
    { label: "Line", value: view.line, fallback: "expiry", options: LINE, onRemove: () => resetView(["line"]) },
  ]);
  return (
    <div className="k-page">
      {/* one "i" for the page, holding how options backtests work too: two icons around the chip read as stray (DP1-025) */}
      <CalmHead eyebrow="Trade · Practise" title="Options builder" infoLabel="About options" label="This structure"
        info={<>{HELP.options}<br /><br />Paper trade option structures on live NSE, BSE, MCX and NSE currency (USDINR) prices. Fills use the real bid and ask; a contract with none is priced from its last trade, and the page says so. To see how a structure did held for days, use Backtest it.<br /><br /><b>Backtesting a structure:</b> {HELP.optBacktest}</>}>
        <PopButton text="Name and file" label="Name, export and import" testId="opt-file">
          <Field label="Name" maxLength={80} value={s.name} onChange={(e) => patch({ name: e.target.value })} />
          <div className="k-row">
            <button type="button" className="btn quiet sm" onClick={exportIt}>Export</button>
            <Link to="/import" className="btn quiet sm">Import a structure</Link>
            <button type="button" className="btn quiet sm" onClick={() => setConfirmReset(true)}>Start over</button>
          </div>
        </PopButton>
        <Link className="btn quiet" to="/options/backtest" title={HELP.optBacktest} data-testid="opt-backtest-link" onClick={() => { try { localStorage.setItem(DRAFT, JSON.stringify(s)); } catch { /* storage off */ } }}>Backtest it (Pro)</Link>
      </CalmHead>

      {/* LIVE18B-008: with Indian data offline (known as the page starts) the note is drawn at once, in the server's words, not inserted above
          "What to trade" when the list answers (a phone's card moved down 187px at 5.3 s) */}
      {(offline ?? (unds === null && dataOffline ? optionsOfflineLine(dataNote) : null)) && <Notice tone="warn" actions={<button type="button" className="btn quiet sm" onClick={() => setRecheck((n) => n + 1)}>Check again</button>}>{offline ?? optionsOfflineLine(dataNote)}</Notice>}
      {restored && s.name !== blankOptions().name && (
        <p className="k-note" data-testid="opt-restored">This is "{s.name}", kept from your last visit in this browser. Start over for a fresh structure.</p>
      )}
      {notes.length > 0 && (
        <Notice actions={<button type="button" className="btn quiet sm" onClick={() => setNotes([])}>Got it</button>}>
          <b>Imported. Check these before you start:</b>
          <ul className="k-list">{notes.map((n, i) => <li key={i}>{n}</li>)}</ul>
        </Notice>
      )}

      <FilterBar label="What the picture is of" chips={chips} onReset={() => { if (s.underlying !== "NIFTY" || s.exchange !== "NFO") pickUnderlying("NFO", "NIFTY"); patch({ expiry: "current", sizing: { ...z, mode: "lots", lots: 1 } }); resetView(); }}>
        <Pick label="Options on" value={`${s.exchange}:${s.underlying}`} fallback="NFO:NIFTY" onChange={(v) => { const [ex, n] = v.split(":"); pickUnderlying(ex as OptionStrategy["exchange"], n); }}
          options={[...(unds ?? popular).some((u) => u.exchange === s.exchange && u.name === s.underlying) ? [] : [{ value: `${s.exchange}:${s.underlying}`, label: s.underlying }], ...popular.map((u) => ({ value: `${u.exchange}:${u.name}`, label: u.name, group: "Indices and the most used" })),
            ...(unds ?? []).filter((u) => !popular.some((q) => q.exchange === u.exchange && q.name === u.name)).map((u) => ({ value: `${u.exchange}:${u.name}`, label: `${u.name} (${u.venue})`, group: "Every other one" }))]} />
        <Pick label="Ends" value={ends.value} fallback="current" onChange={(v) => patch({ expiry: v })} options={ends.options} />
        <Pick label="How many" value={many} fallback="1" onChange={(v) => { const own = parseCustom(v); setZ(v === "fit" ? { mode: "margin" } : { mode: "lots", lots: own?.kind === "number" ? own.n : Number(v) }); }} options={LOTS} custom={{ kind: "number", unit: "lots", min: 1, max: 1000, step: 1 }} />
        <Pick label="Levels" value={view.reach} fallback="fit" onChange={(v) => setView({ reach: v })} options={REACH} custom={{ kind: "number", unit: "% either side", min: 1, max: 50 }} />
        <Pick label="Line" value={view.line} fallback="expiry" onChange={(v) => setView({ line: v })} options={LINE} />
      </FilterBar>
      <div className="opt-expiry-notes">
        {/* the expiry priced, once there is a price: the one the pill names is the one the numbers use (R11C-007) */}
        {!und && <span className="k-note" aria-hidden="true">&nbsp;</span>}
        {und && <span className="k-note" data-testid="opt-expiry-note">{[preview ? expiryName(preview.expiry) : exp ? expiryName(exp) : "", (preview ? preview.lot : lot) != null ? `lot ${preview ? preview.lot : lot} ${s.underlying}` : ""].filter(Boolean).join(" · ")}</span>}
        {/* LIVE10B-017: an expiry that is today says so ("Start over" after midday gave today's contract with nothing saying it ends in hours) */}
        {(preview?.expiry ?? exp)?.slice(0, 10) === dayIn(new Date(), IST) && <span className="k-note" data-testid="opt-expiry-today">This expiry is today{s.exchange === "NFO" || s.exchange === "BFO" ? ": the contracts end at 15:30 IST" : ""}.</span>}
        {sameExpiry && <span className="k-note" data-testid="opt-expiry-same">Nearest = monthly<Info label="Nearest and Monthly">{sameExpiry}</Info></span>}
      </div>
      <StructurePicks name={s.underlying} value={s.structure} onChange={pickStructure} />
      <OptionPicture s={s} p={typeof drawn === "object" ? drawn : null} why={typeof drawn === "string" ? drawn : null} waiting={drawn === null || (typeof drawn === "string" && unds === null)} margin={preview?.margin ?? null} view={view}
          actions={<>
            <p className="k-plain" data-testid="opt-words">{words}</p>
            <div className="opt-go">
              <button type="button" className="btn quiet" disabled={pricing || (!!offline && !recordedUnd)} onClick={() => void price_()}>{pricing ? "Pricing…" : offline && recordedUnd ? (preview ? "Price again on the last close" : "Price it on the last close") : preview ? "Price again" : "Price it now"}</button>
              <button type="button" className="btn" disabled={blocked} onClick={() => setConfirmStart(true)}>{starting ? "Starting…" : !canStart ? <><Lock />Start paper trading (Basic)</> : ruleMode && !signalOk ? <><Lock />Start paper trading (Pro)</> : "Start paper trading"}</button>
            </div>
            {/* the Free plan's trial is for strategies: the lock says so, not just "Basic" (R59-005) */}
            {!canStart && <span className="k-note">Paper trading options is on the Basic plan; the Free plan's 5-market-day trial is for a notebook's strategy, not options. Pricing a structure works on every plan{offline && !recordedUnd ? ", once the live option quotes are back" : ""}. <Link className="link" to="/plans">Plans</Link></span>}
            {/* greyed out with no reason beside them read as broken (R48-004) */}
            {offline && <span className="k-note" data-testid="opt-offline-why">{recordedUnd
              ? <>Live option quotes are offline now (the note at the top says until when), so pricing uses {s.underlying}'s last recorded chain, as of {recordedAt(und?.as_of)}, and says so. Paper trading needs the live feed.</>
              : <>Pricing and paper trading need live option quotes, which are offline now (the note at the top says until when). {unds?.some((u) => u.recorded) ? <>Offline, only {unds.filter((u) => u.recorded).map((u) => u.name).join(", ")} can be priced, on their last recorded chain.</> : <>The last recorded chain is on <Link to="/trade/positioning">Positioning</Link>.</>}</>}</span>}
            {/* an import's notes are read before a session can start (DB-002) */}
            {notes.length > 0 && <span className="k-note" data-testid="opt-import-confirm">Check the import notes at the top and press Got it before you start.</span>}
            {timeIssues.length > 0 && <span className="k-note">Fix the times under <button type="button" className="link" onClick={() => openRow("opt-when")}>When it trades</button> before you start.</span>}
            {canStart && ruleMode && !signalOk && <span className="k-note">Entering on a notebook's rules is on the Pro plan; at a set time works on yours. <Link className="link" to="/plans">Plans</Link></span>}
            {canStart && signalOk && ruleMode && !s.signal && <span className="k-note">Pick the notebook whose rules give the signal first.</span>}
            {preview && (
              <p className="k-note" data-testid="opt-spot-line">{spotText(s.underlying, preview.spot, preview.tick, preview.spot_from)} · ATM {strikeText(preview.atm)} · expiry {expiryName(preview.expiry)} · lot {preview.lot} · {preview.units} unit{preview.units === 1 ? "" : "s"}{s.sizing.mode === "margin" && preview.margin_one ? ` (${inr(preview.margin_one)} margin each)` : ""}</p>
            )}
            {preview?.sizing_note && preview.units !== 0 && <Notice>{preview.sizing_note}</Notice>}
            {preview && preview.units === 0 && <Notice tone="warn">Not enough capital for one unit at today's margin.</Notice>}
          </>} />
      {/* no live quote at all (no bid, no ask, nothing traded): said, and nothing priced from a last trade weeks old (R13-002) */}
      {preview && !!preview.no_live && <Notice tone="warn" role="status" className="opt-no-live">{preview.no_live_text || "No live quote, so the structure isn't priced."}</Notice>}
      {preview && preview.units !== 0 && !preview.no_live && <Payoff p={preview} s={s} />}
      {/* broker148: the structure's legs as a Kite basket the person reviews and places (limit at the fill shown; editable in Kite) */}
      {preview && preview.units > 0 && !preview.no_live && !preview.recorded && (s.exchange === "NFO" || s.exchange === "BFO")
        && preview.legs.length > 0 && preview.legs.every((l) => l.sym && l.fill != null) && (
        <SendToZerodha source="options_builder" label="Place these legs on Zerodha" orders={preview.legs.map((l) => ({
          exchange: s.exchange as "NFO" | "BFO", tradingsymbol: l.sym!, transaction_type: l.side === "sell" ? "SELL" as const : "BUY" as const,
          quantity: l.lots * preview.lot * preview.units, order_type: "LIMIT" as const, product: "NRML" as const,
          price: Math.round((l.fill as number) * 20) / 20 }))} />
      )}

      <TradeBoxes page="options" label="Set the rules" rows={[
        { id: "opt-legs", icon: "layers", tint: "blue", name: "Legs", count: s.legs.length, what: `by ${s.offsetUnit === "points" ? "points" : "strikes"}, a delta or a premium`, now: legsText, testId: "opt-legs-row", body: () => (
          <BehindPart label="Legs"><div className="k-stack">
              <div className="k-row">
                <span className="k-small k-muted">Distance in</span>
                <Seg label="Distance unit" value={s.offsetUnit} options={[{ value: "strikes", label: "Strikes" }, { value: "points", label: "Points" }]}
                  onChange={(v) => void switchUnit(v as "strikes" | "points")} />
              </div>
              <LegsEditor s={s} preview={preview} rules={rulesOk} step={step} set={(legs) => patch({ legs, structure: "custom", ...named(`${s.underlying} options`) })} />
          </div></BehindPart>) },
        { id: "opt-when", icon: "calendar", tint: "orange", name: "When it trades", what: whenText, testId: "opt-when-row", body: () => (
          <BehindPart label="When it trades" info={HELP.optRisk}>
        <div className="k-stack">
          <div className="k-sentence">
            <b>Enter</b>
            <Seg label="When to enter" value={ruleMode ? "rules" : "time"}
              options={[{ value: "time", label: "At a set time" }, { value: "rules", label: `When a notebook's rules say so${signalOk ? "" : " (Pro)"}`, disabled: !signalOk && !ruleMode }]}
              onChange={(v) => { setRuleMode(v === "rules"); if (v === "time") patch({ signal: null }); }} />
            {/* the option itself says "(Pro)": the line beside it only points to the plans, so the lock is said once (LIVE1A-019) */}
            {!signalOk && !ruleMode && <Link className="link k-small" to="/plans">See the plans</Link>}
          </div>
          {ruleMode ? (
            <>
              <div className="k-sentence">
                <b>Enter when</b>{" "}
                <Select small label="Notebook with the rules" value={s.signal?.notebook ?? ""} disabled={sigBusy} onChange={pickRules}
                  options={[...(s.signal ? [] : [{ value: "", label: "Use a notebook's rules…" }]),
                    ...(s.signal?.notebook && !(notebooks ?? []).some((n) => n.id === s.signal?.notebook) ? [{ value: s.signal.notebook, label: s.signal.name }] : []),
                    ...(notebooks ?? []).map((n) => ({ value: n.id, label: `${n.name}${n.tf ? ` (${n.tf})` : ""}` }))]} />{" "}
                signals a trade, from <InTime label="Earliest entry" value={t.entry} onChange={(v) => setTiming({ entry: v })} /> to <InTime label="Last entry" value={t.lastEntry} onChange={(v) => setTiming({ lastEntry: v })} />.
              </div>
              {s.signal && <p className="k-note" data-testid="opt-signal-asof">{signalLine(s.signal)}. They are read again right before Start.{" "}
                {s.signal.notebook && <button type="button" className="link" disabled={sigBusy} onClick={() => void pickRules(s.signal!.notebook!)}>Read them again now</button>}</p>}
              {s.signal?.stopDefault && <p className="k-note" data-testid="opt-default-stop">{addedStop(s.signal.rules.risk)} Change it in the notebook.</p>}
              {s.signal && <Seg label="Short signals" value={s.signal.short}
                options={[{ value: "mirror", label: "Short signals: swap calls and puts" }, { value: "none", label: "Long signals only" }]}
                onChange={(v) => patch({ signal: { ...s.signal!, short: v as "mirror" | "none" } })} />}
              {!s.signal && <p className="k-note">Pick a notebook with rules on 5-minute, 15-minute or hourly candles, for example a 7 EMA crossover on NIFTY 50.</p>}
              {s.signal && <p className="k-note">
                The rules of <b>{s.signal.name}</b> run on {s.underlying}'s own {sigTf} candles. When they go long, this enters the legs above
                {s.signal.short === "mirror" ? "; when they go short, it enters the same legs with calls and puts swapped" : ""}. When they exit, the options are closed.
                Your stop, target and square-off below still apply, and one signal is traded once.
              </p>}
            </>
          ) : (
            <p className="k-sentence"><b>Enter at</b> <InTime label="Enter at" value={t.entry} onChange={(v) => setTiming({ entry: v })} /> on market days, no later than <InTime label="Last entry" value={t.lastEntry} onChange={(v) => setTiming({ lastEntry: v })} /></p>
          )}
          <p className="k-sentence"><b>Exit at</b> <InTime label="Square off" value={t.squareoff} onChange={(v) => setTiming({ squareoff: v })} /> at the latest.</p>
          {timeIssues.length > 0 && <Notice tone="warn" className="opt-time-issues"><ul className="k-list">{timeIssues.map((x) => <li key={x}>{x}</li>)}</ul></Notice>}
          <div className="k-form two" role="group" aria-label="Stop and target">
            <div className="k-field">
              <div className="k-label-row"><span className="k-lbl">Exit sooner at a loss of</span></div>
              <div className="k-row">
                <Seg label="Stop type" value={r.stopType} options={lossOpts} onChange={(v) => switchLimit("stop", v as OptionStrategy["risk"]["stopType"])} />
                {r.stopType !== "none" && <input className="k-input k-in num" type="number" min={0} aria-label="Stop value" value={r.stop} onChange={(e) => setRisk({ stop: Math.max(0, +e.target.value || 0) })} />}
              </div>
              {r.stopType !== "none" && !r.stop && <span className="k-note" data-testid="stop-off">0 is no stop: the trade closes at the time above{limitOn(r.tgtType, r.tgt) ? " or at the target" : ""}.</span>}
              {r.stopType === "credit_pct" && r.stop > 100 && <span className="k-note">A stop of {r.stop}% of the premium exits only once the loss is {+(r.stop / 100).toFixed(2)} times the premium.</span>}
            </div>
            <div className="k-field">
              <div className="k-label-row"><span className="k-lbl">Or at a gain of</span></div>
              <div className="k-row">
                <Seg label="Target type" value={r.tgtType} options={lossOpts} onChange={(v) => switchLimit("tgt", v as OptionStrategy["risk"]["tgtType"])} />
                {r.tgtType !== "none" && <input className="k-input k-in num" type="number" min={0} aria-label="Target value" value={r.tgt} onChange={(e) => setRisk({ tgt: Math.max(0, +e.target.value || 0) })} />}
              </div>
              {r.tgtType !== "none" && !r.tgt && <span className="k-note">0 is no target.</span>}
            </div>
          </div>
          <p className="k-sentence"><b>Trade</b> <InNum label="Units" value={z.lots} min={1} max={1000} whole onChange={(v) => setZ({ lots: Math.round(v) })} /> unit{z.lots === 1 ? "" : "s"} of the structure</p>
          {/* the words after the box are a note under it: as one sentence at the boxes' line height they were three lines far apart on a phone */}
          {lot != null && <p className="k-note">A lot is {lot} {s.underlying}.{und?.freeze ? ` Orders above ${und.freeze.toLocaleString("en-IN")} ${s.underlying} (${Math.floor(und.freeze / lot)} lots) go to the exchange in slices.` : ""}</p>}
          <div className="k-sentence" data-testid="vix-filter">
            <CheckField label={<>Enter only while India VIX is between{!vixOk && " (Basic)"}</>} checked={!!vf} disabled={!vixOk && !vf} onChange={(on) => patch({ vix: on ? { min: 11, max: 18 } : null })} />
            {vf && <> <InNum label="Lowest (0 = none)" value={vf.min} max={100} step={0.5} onChange={(v) => patch({ vix: { ...vf, min: v } })} /> and
              <InNum label="Highest (0 = none)" value={vf.max} max={100} step={0.5} onChange={(v) => patch({ vix: { ...vf, max: v } })} />.</>}
            <Info>{HELP.optVix}</Info>
            {vf && !vf.min && !vf.max && <span className="k-note"> Set a lowest or a highest value, or turn the filter off.</span>}
            {vf && vf.min > 0 && vf.max > 0 && vf.min >= vf.max && <span className="k-note"> The lowest value has to be below the highest.</span>}
          </div>
        </div>
          </BehindPart>) },
        // (the chain is read from the live quotes only once this box is opened)
        { id: "opt-more", icon: "sliders", tint: "grey", name: "More settings and option chain", what: `${moreOn ? `${moreOn} setting${moreOn === 1 ? "" : "s"} on; e` : "E"}very strike's bid and ask, IV and Greeks${offline ? ", from the last recorded close" : ""}`, now: "Entries a day, daily loss cap, trailing, re-centring, sizing and costs, then every strike's bid, ask, open interest, IV and Greeks.", body: () => (
          <BehindPart label="More settings">
          <FormGrid label="More settings" quad>
            <NumField label="Entries a day" value={t.maxEntries} min={1} max={20} whole onChange={(v) => setTiming({ maxEntries: Math.round(v) })} />
            <NumField label="Wait after a trade" value={t.cooldown} max={600} whole unit="minutes" onChange={(v) => setTiming({ cooldown: Math.round(v) })} />
            <NumField label="Daily loss cap" value={r.dailyLoss} step={1000} unit="₹" onChange={(v) => setRisk({ dailyLoss: v })} />
            {hasShort && <NumField label="Sold-leg stop" value={r.legStopPct} step={5} unit="+ %" info={HELP.optLegStop} onChange={(v) => setRisk({ legStopPct: v })} />}
            <NumField label="Trail once up" value={r.trailAfter} step={500} unit="₹" info={HELP.optTrail} onChange={(v) => setRisk({ trailAfter: v })} />
            <NumField label="…giving back" value={r.trailBy} step={500} unit="₹" onChange={(v) => setRisk({ trailBy: v })} />
            <FieldGroup label="Size" info={HELP.optSize}>
              <Seg label="Sizing" value={z.mode} options={[{ value: "lots", label: "Fixed units" }, { value: "margin", label: "Fit to margin" }]} onChange={(v) => setZ({ mode: v as "lots" | "margin" })} />
            </FieldGroup>
            <NumField label="Paper capital" value={z.capital} min={1000} step={50000} unit="₹" onChange={(v) => setZ({ capital: v })} />
            <NumField label="Brokerage per order" value={c.brokerage} max={1000} unit="₹" onChange={(v) => setC({ brokerage: v })} />
            <NumField label="Extra slippage" value={c.slippageTicks} max={100} whole unit="ticks" onChange={(v) => setC({ slippageTicks: Math.round(v) })} />
            {/* left empty, the exchange's own limit, shown in the box (DB-008: it read 0); one box in the grid like the rest (LIVE1A-018) */}
            <NumField label="Freeze limit" value={c.freeze} max={100000} whole unit={s.underlying} info={HELP.optFreeze}
              placeholder={und?.freeze ? und.freeze.toLocaleString("en-IN") : "the exchange's"} onChange={(v) => setC({ freeze: Math.round(v) })} />
            {hasShort && (
              <div className="k-field wide"><CheckField label={<>Re-centre when the market moves<Info>{HELP.optRecenter}</Info></>} checked={rc.enabled} onChange={(on) => setRc({ enabled: on })} /></div>
            )}
            {hasShort && rc.enabled && <>
              <NumField label="Check every" value={rc.every} min={5} max={240} unit="min" onChange={(v) => setRc({ every: Math.round(v) })} />
              <NumField label="After moving" value={rc.threshold} min={0.5} max={50} step={0.5} unit="strikes" onChange={(v) => setRc({ threshold: v })} />
              <FieldGroup label="Roll"><Seg label="What rolls" value={rc.roll} options={[{ value: "shorts", label: "Sold legs" }, { value: "all", label: "All legs" }]} onChange={(v) => setRc({ roll: v as "shorts" | "all" })} /></FieldGroup>
            </>}
          </FormGrid>
          {!c.freeze && und?.freeze ? <span className="k-note">Left empty, the freeze limit is the exchange's: {und.freeze.toLocaleString("en-IN")} {und.name} an order.</span> : null}
          <section className="opt-chain" id="opt-chain" aria-label="Option chain" data-testid="chain-card"><h3>Option chain</h3><Chain key={`${s.exchange}${s.underlying}${s.expiry}`} s={s} /></section>
          </BehindPart>) },
      ]} />
      <Behind page="options" rows={[
        !!rows?.length && { id: "opt-sessions", name: "Your options sessions", count: rows.length, now: live.length ? `${live.length} running` : undefined, body: () => (
          <BehindPart label="Your options sessions">
          {live.length ? <OptSessionCards rows={live} /> : <p className="k-small k-muted">None running.</p>}
          <Earlier label="Stopped sessions" count={rows.length - live.length}>
            <OptSessionCards rows={rows.filter((x) => !live.includes(x))} />
          </Earlier>
          </BehindPart>) },
      ]} />

      <SlimRow icon="warn" tint="orange" name="Most people lose money here." testId="opt-sebi">SEBI, the market's regulator, found that 87.7% of individual F&O traders lost money in 2025-26, after costs (<a className="link" href={SEBI_STUDY} target="_blank" rel="noreferrer">its study, August 2026</a>). Paper trading uses no real money.</SlimRow>
      <p className="k-link-line">Where the market is positioned, by participant and strike: <Link className="link" to="/trade/positioning">open Positioning</Link>.</p>

      {confirmStart && (
        <ConfirmDialog title={`Start paper trading "${s.name}"?`} confirmLabel="Start paper trading" danger={false} onConfirm={start} onClose={() => setConfirmStart(false)}>
          It enters {startWhen}, with fake money, on live {s.underlying} option prices: each leg fills at the bid when sold and the ask when bought{c.slippageTicks ? `, ${c.slippageTicks} tick${c.slippageTicks === 1 ? "" : "s"} worse` : ""}, or at its last trade when there's none, with brokerage of {inr(c.brokerage)} an order and the exchange's charges.{s.vix ? " Entries wait while India VIX is outside your band." : ""}
        </ConfirmDialog>
      )}
      {confirmReset && (
        <ConfirmDialog title="Start over?" confirmLabel="Start over" onConfirm={() => { setS({ ...blankOptions(), expiry: freshExpiry(unds ?? []) }); setPreview(null); setConfirmReset(false); setRestored(false); setNotes([]); }} onClose={() => setConfirmReset(false)}>
          This replaces what you have set up with a fresh bull call spread.
        </ConfirmDialog>
      )}
    </div>
  );
}

/** Options sessions, a row each, opening its page. */
function OptSessionCards({ rows }: { rows: LiveRow[] }) {
  return (
    <Rows label="Options sessions">
      {rows.map((x) => <BoxRow key={x.id} icon="pulse" tint={x.status === "running" ? "green" : "grey"} to={`/options/s/${x.id}`} name={x.name} tags={<FoBadges region="IN" symbol={foSymbol(x.instrument)} plain />}
        actions={<Badge tone={x.status === "running" ? "ok" : x.status === "paused" ? "warn" : "plain"}>{x.status}</Badge>}>started {fmtDateTime(x.started_at, { tz: IST, year: false, zone: true })}</BoxRow>)}
    </Rows>
  );
}
