import { useEffect, useMemo, useState, type ReactNode } from "react";
import { api, type ApiError } from "../../lib/api";
import { useApp } from "../../lib/app";
import { scenario, type ModelLeg } from "../../lib/greeks";
import { money, price, fmtDate, tzLabel, when } from "../../lib/format";
import { moneyCompact } from "../../lib/chartFormat";
import { HELP } from "../../lib/help";
import { strike as strikeText } from "../../lib/positioning";
import { atExpiry, costsLine, legName, levelText, optMoney, priceGrid, STT_NOTE, type HeldLeg } from "../../lib/options";
import { levelList, pictureSums, profitZone, reachedAt, type Pictured } from "../../lib/optionPicture";
import { gainText } from "../../lib/paperView";
import { upDown } from "../../lib/tradeUi";
import type { HeldGreeks, OptionSnapshot } from "../../lib/types";
import { useViewState } from "../../lib/viewState";
import { ModelPanel, RollPreview, type ModelRow } from "../OptionModel";
import { contract, OrderList, ordersBetween } from "../OrderList";
import { OPT_VIEW, OPT_VIEW_ALLOWED, PayoffPicture } from "../OptionPicture";
import { CsvButton, DataTable, Disclosure, type Column } from "../kit";
import { Box, BoxRow, EmptyBox, FigureTiles, Tag, type FigureTile } from "../kit/blocks";
import { PairLines } from "../trade/PickBoxes";
import { BehindPart, Pick, RunBars, ViewControls } from "../viz";
import { Info } from "../ui";

/* An options session's own page (the overhaul, picture 107): what the open trade makes at each level, its legs beside its Greeks, and every trade the session finished. */

const TZ = "Asia/Kolkata";
const inr = (v: number | null | undefined, dp = 0) => money(v, "INR", dp);
const gain = (v: number) => gainText(v, "INR");
const tone = (v: number) => (v > 0 ? "up" as const : v < 0 ? "down" as const : undefined);
type Leg = OptionSnapshot["legs"][number];
type Trade = OptionSnapshot["trades"][number];

export interface HeldModel { g: HeldGreeks | null; err: string | null; held: HeldLeg[]; booked: number }
/** The open legs through the pricing model, read again every 30 seconds from the live quotes. */
export function useHeldModel(snap: OptionSnapshot | null): HeldModel {
  const p = snap?.position, s = snap?.strategy, inst = snap?.instrument, on = snap?.status === "running" && !!p && snap.legs.some((l) => l.open);
  const key = on ? JSON.stringify(snap!.legs.filter((l) => l.open).map((l) => ({ side: l.side, opt: l.opt, strike: l.strike, qty: l.qty, fill: l.entry }))) : "";
  const booked = on ? snap!.legs.filter((l) => !l.open).reduce((n, l) => n + l.pnl, 0) : 0;     // legs closed earlier in this trade
  const [g, setG] = useState<HeldGreeks | null>(null), [err, setErr] = useState<string | null>(null), held = useMemo<HeldLeg[]>(() => (key ? JSON.parse(key) : []), [key]);
  useEffect(() => {
    setG(null); setErr(null);
    if (!key) return;
    let alive = true;
    const load = () => api<HeldGreeks>("/options/greeks", { method: "POST", body: { exchange: inst!.exchange, underlying: inst!.underlying, expiry: p!.expiry,
      legs: JSON.parse(key), brokerage: s!.costs.brokerage, freeze: s!.costs.freeze } })
      .then((x) => { if (alive) { setG(x); setErr(null); } }).catch((e: ApiError) => { if (alive) setErr(e.message); });
    load();
    const h = window.setInterval(() => { if (!document.hidden) load(); }, 30_000);
    return () => { alive = false; window.clearInterval(h); };
  }, [key, inst?.exchange, inst?.underlying, p?.expiry, s?.costs.brokerage, s?.costs.freeze]); // eslint-disable-line react-hooks/exhaustive-deps
  return { g, err, held, booked };
}

/** The open legs as the options picture draws them. What legs closed earlier in this trade made is laid on the first open leg's price, which moves the whole line by that much
 * and no other way. Null while a leg's strike isn't known. */
export function pictured(snap: OptionSnapshot, m: HeldModel): Pictured | null {
  const spot = snap.spot ?? m.g?.spot, p = snap.position;
  if (!p || spot == null || !m.held.length || m.held.some((l) => l.strike == null || !l.qty)) return null;
  const off = (l: { side: "buy" | "sell"; qty: number }, i: number) => (i ? 0 : (l.side === "sell" ? 1 : -1) * m.booked / l.qty), x = m.g?.model;
  const model: ModelLeg[] = m.g?.complete ? m.g.model_legs.map((l, i) => ({ ...l, fill: l.fill + off(l, i) })) : [];
  return { spot, expiry: p.expiry, lot: 1, units: 1, tick: x?.tick, live: true, asOf: null, rate: x?.rate ?? 0, model, move: x?.atm_iv && x.t > 0 ? spot * x.atm_iv * Math.sqrt(x.t) : null,
    legs: m.held.map((l, i) => ({ side: l.side, opt: l.opt, lots: l.qty, strike: l.strike, fill: l.fill + off(l, i), iv: null })) };
}

/** The open trade's figures: what it made so far, the most it can make and lose at expiry, where it stops making money, the level now and the days left. */
export function openTiles(snap: OptionSnapshot, pic: Pictured | null): FigureTile[] {
  const p = snap.position!, f = pic ? pictureSums(pic) : null, z = pic && f ? profitZone(f, pic.spot, pic.tick) : null, name = snap.instrument.underlying, left = Math.max(0, Math.round((Date.parse(p.expiry) - Date.parse(new Date().toLocaleDateString("en-CA", { timeZone: TZ }))) / 86400_000));
  const at = (v: number) => { const t = pic && f ? reachedAt(pic, f, v) : ""; return t ? (t.startsWith("between") ? t : `at ${t}`) : "held to expiry"; }, lv = (v: number) => levelText(v, pic?.tick);
  return [
    { label: "Made so far", value: gain(p.net), tone: tone(p.net), note: `after charges of ${inr(p.costs)}` },
    { label: "Most it can make", value: !f ? "–" : f.maxProfit == null ? "No ceiling" : optMoney(f.maxProfit), note: !f ? "at expiry" : f.maxProfit == null ? "it grows with the move" : at(f.maxProfit) },
    { label: "Most it can lose", value: !f ? "–" : f.maxLoss == null ? "No limit" : f.maxLoss < 0 ? optMoney(Math.abs(f.maxLoss)) : "Nothing", tone: f && (f.maxLoss == null || f.maxLoss < 0) ? "down" : undefined, note: !f ? "at expiry" : f.maxLoss == null ? "a bought leg further out would cap it" : f.maxLoss < 0 ? at(f.maxLoss) : "held to expiry" },
    { label: z?.inside ? "Loses past" : "Ends even at", value: f?.breakevens.length ? levelList(f.breakevens.map(lv)) : f ? "No price" : "–", tone: z?.inside && f?.breakevens.length ? "due" : undefined, note: "at expiry, before charges" },
    { label: name, value: snap.spot != null ? price(snap.spot, "INR").replace("₹", "") : "–", note: `${p.spot_in.toLocaleString("en-IN")} when it opened` },
    { label: "Ends in", value: `${left} day${left === 1 ? "" : "s"}`, tone: left < 2 ? "due" : undefined, note: `expiry ${fmtDate(p.expiry, { weekday: true, year: false })}` },
  ];
}

const SHOW = [{ value: "expiry", label: "At expiry" }, { value: "today", label: "At expiry and today" }], REACH = [{ value: "fit", label: "What matters" }, { value: "5", label: "5% either side" }, { value: "10", label: "10% either side" }];
/** What the open trade makes or loses at each level, at expiry and today. */
export function OpenPayoff({ snap, pic, m }: { snap: OptionSnapshot; pic: Pictured | null; m: HeldModel }) {
  const { view: f, set } = useViewState("opt-session", { ...OPT_VIEW, line: "today" }, { reach: [...OPT_VIEW_ALLOWED.reach], line: [...OPT_VIEW_ALLOWED.line] }), name = snap.instrument.underlying;
  return (
    <Box title={`What it makes at each ${name} level`} label="What it makes at each level" testId="session-payoff" tools={<ViewControls><Pick label="Show" value={f.line} fallback="expiry" onChange={(x) => set({ line: x })} options={SHOW} /><Pick label="Levels" value={f.reach} fallback="fit" onChange={(x) => set({ reach: x })} options={REACH} /></ViewControls>}>
      {pic ? <PayoffPicture p={pic} name={name} view={f} /> : <div className="opt-payoff opt-wait"><p className="k-note">{m.err ?? "Reading the open legs"}</p></div>}
      <ul className="viz-keys"><li><i className="ses-exp" />At expiry</li>{f.line === "today" && <li><i className="ses-day" />{m.g?.complete ? "Today, a model estimate" : m.g ? "Today: waiting for a price of every leg" : m.err ? "Today: not priced" : "Today: being priced"}</li>}</ul>
      <p className="k-note">From the fills of the open legs{m.booked ? ", plus the legs already closed in this trade" : ""}, before charges. The session itself squares off at {snap.strategy.timing.squareoff}.</p>
    </Box>);
}

const legCols: Column<Leg>[] = [
  { key: "leg", header: "Leg", rowHeader: true, cell: (l) => <span title={l.sym}>{contract(l)}{!l.open && " (closed)"}</span> },
  { key: "side", header: "Side", cell: (l) => (l.side === "sell" ? "Sold" : "Bought") },
  { key: "qty", header: "Qty", numeric: true, cell: (l) => l.qty.toLocaleString("en-IN") },
  { key: "entry", header: "Entry", numeric: true, cell: (l) => price(l.entry, "INR") },
  { key: "now", header: "Now", numeric: true, cell: (l) => price(l.mark, "INR") },
  { key: "pnl", header: "P&L", numeric: true, cell: (l) => <span className={upDown(l.pnl)}>{inr(l.pnl)}</span> },
];
/** Each leg of the open trade: sold or bought, at what, its price now and what it made. */
export function OpenLegs({ snap, orders }: { snap: OptionSnapshot; orders: { slices?: number }[] }) {
  const p = snap.position!, lot = snap.lot || 0, name = (l: Leg) => (l.strike && l.opt ? `${levelText(l.strike)} ${l.opt === "CE" ? "call" : "put"}` : contract(l));
  const many = (l: Leg) => (lot && l.qty % lot === 0 ? `${(l.qty / lot).toLocaleString("en-IN")} lot${l.qty === lot ? "" : "s"} of ${lot}` : `${l.qty.toLocaleString("en-IN")} units`);
  return (
    <Box title={<>Open legs <Info>{HELP.optMark}</Info></>} label="Open legs" note={String(snap.legs.filter((l) => l.open).length)} testId="opt-now" tools={<CsvButton name="options session open legs" label="Open legs" text="CSV" columns={legCols} rows={snap.legs} />}>
      <ul className="ses-legs" aria-label="Open legs">
        {snap.legs.map((l, i) => (
          <li key={`${i}:${l.sym}:${l.side}`} data-closed={l.open ? undefined : "1"}><BoxRow lead={<Tag tint={l.side === "sell" ? "orange" : "blue"}>{l.side === "sell" ? "Sold" : "Bought"}</Tag>} name={<span title={l.sym}>{name(l)}, {fmtDate(p.expiry, { year: false })}</span>} tags={!l.open && <Tag>Closed</Tag>} value={gain(l.pnl)} tone={tone(l.pnl)}
            below={<p className="ses-ends"><span>In at <b>{price(l.entry, "INR")}</b></span><span>{l.open ? "Now" : "Out at"} <b>{price(l.mark, "INR")}</b></span><span>{many(l)}</span></p>} /></li>))}
      </ul>
      <PairLines rows={[[p.credit >= 0 ? `Premium collected${p.rolls ? ", re-centred legs included" : ""}` : "Premium paid", inr(Math.abs(p.credit))], ["Best and worst so far", <><span className={upDown(p.best)}>{gain(p.best)}</span> and <span className={upDown(p.worst)}>{gain(p.worst)}</span></>], p.rolls > 0 && ["Re-centred", `${p.rolls} time${p.rolls === 1 ? "" : "s"}`]]} />
      <p className="k-note">Open since {when(p.opened, TZ, true, true)} with {snap.instrument.underlying} at {p.spot_in.toLocaleString("en-IN")} (centre {strikeText(p.center)}). {costsLine(inr(p.costs), orders)}</p>
      {!snap.trades.length && <p className="k-note" data-testid="opt-stt-note">{STT_NOTE}</p>}
    </Box>);
}

const signed = (v: number, dp: number) => (v < 0 ? "−" : v > 0 ? "+" : "") + Math.abs(v).toLocaleString("en-IN", { minimumFractionDigits: dp, maximumFractionDigits: dp });
/** What moves the open trade now, in four figures. */
export function TradeGreeks({ m, name }: { m: HeldModel; name: string }) {
  const g = m.g, n = useMemo(() => (g?.complete ? scenario(g.model_legs, g.model.spot, 0, 0, g.model.rate) : null), [g]);
  const days = g ? Math.max(g.model.days, ...g.model_legs.map((l) => l.t * 365)) : 0, hourly = !!g && days < 1, th = n ? (hourly ? n.theta / 24 : n.theta) : 0;
  const v = (x: ReactNode) => (n ? x : "–");
  return (
    <Box title="The trade's Greeks" note="what moves it now" testId="session-greeks">
      <FigureTiles cols={2} label="The trade's Greeks" tiles={[
        { label: "Delta", value: v(n && signed(n.delta, 1)), note: `₹ for a point of ${name}` },
        { label: "Theta", value: v(gain(th)), tone: n ? tone(Math.round(th)) : undefined, note: hourly ? "an hour, from time" : "a day, from time" },
        { label: "Gamma", value: v(n && signed(n.gamma, Math.abs(n.gamma) < 0.1 ? 3 : 2)), note: `delta for a point of ${name}` },
        { label: "Vega", value: v(n && gain(n.vega)), tone: n ? tone(Math.round(n.vega)) : undefined, note: "for 1 point of volatility" }]} />
      <p className="k-note">{g ? (g.complete ? "Model estimates from the live option prices. Every leg's own, and what if it moves, are under The model." : "A leg has no price right now, so the sums wait for one.") : m.err ?? "Pricing the open legs…"}</p>
    </Box>);
}

/** The open trade through the pricing model, in full: its payoff today beside the one at expiry, before and after charges, every leg's Greeks, and (on Pro) the what-if sliders and
 * the roll preview. Model estimates. */
export function SessionModel({ snap, m }: { snap: OptionSnapshot; m: HeldModel }) {
  const { me } = useApp(), p = snap.position!, s = snap.strategy, inst = snap.instrument, { g, err, held, booked } = m, [rollOpen, setRollOpen] = useState(false);
  const view = useMemo(() => {
    if (!g) return null;
    let k = 0;
    const rows: ModelRow[] = held.map((h, i) => ({ label: legName(h.side, h.strike, h.opt), held: h, g: g.legs[i], m: g.legs[i]?.iv ? g.model_legs[k++] ?? null : null }));
    const xs = priceGrid(g.spot, held.map((h) => h.strike));
    return { rows, xs, ys: xs.map((x) => booked + atExpiry(held, x)) };
  }, [g, held, booked]);
  const charges = g?.close_charges ? p.costs + g.close_charges.total : null;
  return (
    <BehindPart label="Open trade: Greeks and payoff">
      {!g || !view ? <p className="k-small k-muted">{err ?? "Pricing the open legs…"}</p> : (
        <>
          <ModelPanel model={g.model} rows={view.rows} xs={view.xs} base={booked} charges={charges} chargesLabel="the charges paid and to close"
            whatif={!!me?.plan_info?.features?.options_whatif} plan="Pro" name={inst.underlying} testId="session-model-panel"
            ariaLabel="The open trade's profit or loss at expiry and today across prices"
            expiry={[{ id: "expiry", label: "At expiry", values: view.ys },
              ...(charges != null ? [{ id: "after", label: "After charges", values: view.ys.map((y) => y - charges), dash: "4 4", width: 1.4 }] : [])]}
            markers={[{ x: g.spot, label: `Spot ${levelText(g.spot, g.model.tick)}`, kind: "spot" }]} />
          <p className="k-note">From the fills of the open legs{booked ? ", plus the legs already closed in this trade" : ""}. After charges takes off {inr(p.costs)} paid so far
            {g.close_charges ? ` and about ${inr(g.close_charges.total)} to close what's open` : ""}. The session itself squares off at {s.timing.squareoff}.</p>
          {me?.plan_info?.features?.options_whatif && (
            <Disclosure className="opt-charge-lines" testId="roll-fold" summary="Roll a leg: preview" onToggle={setRollOpen}>
              {rollOpen && <RollPreview legs={view.rows.map(({ label, held: h }) => ({ label, held: h }))} exchange={inst.exchange} underlying={inst.underlying}
                expiry={p.expiry} brokerage={s.costs.brokerage} freeze={s.costs.freeze} />}
              <p className="k-note">A preview only: the session keeps trading its own rules.</p>
            </Disclosure>
          )}
        </>
      )}
    </BehindPart>);
}

/** "5 Oct, 09:30–11:30 IST", or both dates when a trade was held overnight. */
function span(x: Trade): string {
  const a = when(x.opened, TZ, true), b = when(x.closed, TZ, true), [da] = a.split(", "), [db, tb] = b.split(", ");
  return `${da === db ? `${a}–${tb}` : `${a} → ${b}`} ${tzLabel(TZ)}`;
}

/** Every trade the session finished: a bar each under the running result, then a row each, its orders under it once opened. */
export function SessionResults({ trades, events, realised, today }: { trades: Trade[]; events: OptionSnapshot["events"]; realised: number; /** how many of them closed today */ today: number }) {
  const rows = useMemo(() => [...trades].reverse(), [trades]), sum = trades.reduce((n, x) => n + x.pnl, 0), won = trades.filter((x) => x.pnl > 0).length, key = (x: Trade) => x.opened + x.closed;
  const cols: Column<Trade>[] = [
    { key: "trade", header: "Trade", rowHeader: true, wrap: true, sortValue: (x) => x.opened, cell: (x) => <>{span(x)}{/* why a stop came late: the prices were away (R81-012) */}
              {x.note && <span className="k-note" data-testid="trade-gap">{x.note}.</span>}</> },
    { key: "why", header: "Closed by", line: true, cell: (x) => <>{x.why}{x.rolls ? `, ${x.rolls} roll${x.rolls === 1 ? "" : "s"}` : ""}</> },
    { key: "in", header: "Premium", info: "What the legs brought in when they were sold, less what the bought ones cost. A minus is premium paid.", numeric: true, cell: (x) => inr(x.credit) },
    { key: "gross", header: "Before costs", numeric: true, cell: (x) => <span className={upDown(x.gross)}>{gain(x.gross)}</span> },
    { key: "costs", header: "Charges", numeric: true, cell: (x) => inr(x.costs) },
    { key: "pnl", header: "Made or lost", numeric: true, brief: true, cell: (x) => <b className={upDown(x.pnl)}>{gain(x.pnl)}</b> },
  ];
  return (
    <Box title="Session results" testId="session-results" note={`${trades.length.toLocaleString("en-IN")} trade${trades.length === 1 ? "" : "s"} finished${today ? `, ${today} today` : ""}`} tools={<CsvButton name="options session trades" label="Session results" text="CSV" columns={cols} rows={rows} />}>
      <p className="k-small"><b className={upDown(sum)}>{gain(sum)}</b> after costs, {won} won.</p>
      {trades.length > 1 && <RunBars bars={trades.map((x) => ({ id: key(x), day: x.closed.slice(0, 10), value: x.pnl, tone: x.pnl > 0 ? "up" : x.pnl < 0 ? "down" : "muted" }))} before={realised - sum} dated fmt={inr} mark={(n) => moneyCompact(n, "INR")} testId="session-bars"
        label={`The result of ${trades.length} trades added up, a bar for each`} tip={(id, run) => { const x = trades.find((q) => key(q) === id)!; return <><b>{span(x)}</b><span>{x.why} <strong>{gain(x.pnl)}</strong></span><span>Running <strong>{inr(run)}</strong></span></>; }} />}
      <DataTable label="Trades finished" columns={cols} rows={rows} rowKey={key} stack tap detail={{ label: "Its orders", render: (x) => { const own = ordersBetween(events, x.opened, x.closed); return own.length ? <OrderList events={own} cur="INR" tz={TZ} /> : <p className="k-note">Its orders are no longer kept.</p>; } }} />
      <p className="k-note" data-testid="opt-stt-note">{STT_NOTE}</p>
    </Box>);
}

/** While nothing is open: when the next trade may start. */
export function NothingOpen({ says, spot, name, note }: { says: string; spot: number | null; name: string; note?: boolean }) {
  return (
    <Box title="Open legs" note="nothing" testId="opt-now"><EmptyBox icon="clock" tint="grey" name={says}>{spot != null && `${name} is at ${price(spot, "INR")}.`}</EmptyBox>{note && <p className="k-note" data-testid="opt-stt-note">{STT_NOTE}</p>}</Box>);
}
