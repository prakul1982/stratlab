import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../../lib/api";
import { findPrefill } from "../../lib/prefill";
import { closestSafe } from "../../lib/closestSafe";
import { useApp } from "../../lib/app";
import { usePersisted } from "../../lib/persist";
import { money, price, qty as qtyText, TF_NAME, fmtDate, fmtDateTime } from "../../lib/format";
import { upDown } from "../../lib/tradeUi";
import { CANDLE_LIMITS, CANDLE_SIZES, CANDLE_UNITS, candleCheck } from "../../lib/intervals";
import type { Instrument } from "../../lib/types";
import { parseQty, qtyProblem, simulate, type Action, type RBar, type ROrder, type Rates } from "../../lib/replay";
import { PriceChart, type Tf } from "../../charts/price/lazy";
import type { PriceLevel } from "../../charts/price/engine";
import { InstrumentSearch } from "../../components/InstrumentSearch";
import { Badge, Card, ChipBar, type Column, ConfirmDialog, DataTable, DateField, ErrorState, Field, FieldGroup, PageHeader, Seg, Select, Signed, Skeleton, usePhone } from "../../components/kit";
import { Box, BoxRow, EmptyBox, FactBoxes, FigureTiles, KeptBox, Rows, Tag } from "../../components/kit/blocks";
import { PairLines } from "../../components/trade/PickBoxes";
import { TradeBoxes } from "../../components/trade/TradeBoxes";
import { Pick } from "../../components/viz";
import "./trade.css";
import "./replay.css";
import { Info } from "../../components/ui";
import { LockedPreview } from "../../components/LockedPreview";
import { DemergerNote, type DemergerSaid } from "../../components/DemergerNote";

/* /trade/replay: chart replay practice (Trade, Basic). A past stretch of candles on StratLab's own price chart, the
 * future hidden: step or play, go long or short with a stop and a target, and see the result after charges. The page
 * runs the same fill rules as the server (lib/replay.ts); finishing sends the orders back, the server fills them again
 * against the real candles, reveals a hidden symbol and date, and saves the trades to the journal as practice. A
 * historical simulation: facts, not advice. */

type Session = {
  id: string; tf: Tf; hidden: boolean; label: string; symbol: string | null; name: string | null; currency: string; market: string;
  bars: RBar[]; first: number; step: number; fno: boolean; kind: string; rates: Rates; brokerage: number; index: boolean; created: string; note: string;
};
type Overview = {
  allowed: boolean; plan: string; note: string; tfs: string[];
  sessions: { id: string; label: string; tf: string; created: string; hidden: boolean; symbol?: string | null; start?: string | null; first?: number; candles?: number; currency?: string }[];
  practice: { n: number; wins: number; net: number; charges: number; last: string | null; trades?: Practice[] };
};
/** One practice trade saved to the journal: `why` and `played` are null on one saved before those were kept. */
type Practice = { id: string; symbol: string; side: string; qty: number; entry: number; exit: number; entry_t: string; exit_t: string; charges: number; net: number; why: string | null; played: string | null };
type Finished = {
  trades: { side: string; qty: number; entry: number; exit: number; entry_t: string; exit_t: string; why: string; gross: number; charges: number; net: number }[];
  summary: { n: number; wins: number; gross: number; charges: number; net: number };
  reveal: { symbol: string; name: string; start: string; from: string; to: string; candles: number };
  demerger_note?: DemergerSaid | null;
  saved: number; why_not_saved: string | null; currency: string; skipped: { why: string }[];
};

const SPEEDS = [1, 5, 20];
/** How a trade closed, in plain words: the fill rules (lib/replay.ts) name the order. */
const CLOSED: Record<string, string> = { Flat: "You closed it", Long: "You bought it back", Short: "You sold", "End of replay": "The replay ended" };
const closedBy = (why: string) => CLOSED[why] ?? why;
const KEY = (id: string) => `stratlab.replay.${id}`;

function saved(id: string): { cursor: number; orders: ROrder[] } | null {
  try {
    const v = JSON.parse(localStorage.getItem(KEY(id)) ?? "null");
    return v && Number.isInteger(v.cursor) && Array.isArray(v.orders) ? v : null;
  } catch { return null; }
}
function keep(id: string, v: { cursor: number; orders: ROrder[] } | null) {
  try { if (v) localStorage.setItem(KEY(id), JSON.stringify(v)); else localStorage.removeItem(KEY(id)); } catch { /* not kept in this browser */ }
}
const signed = (v: number, cur: string) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${money(Math.abs(v), cur, 2)}`;
const dayText = (iso: string) => fmtDate(iso.slice(0, 10));

const tone = (n: number) => (n === 0 ? undefined : n > 0 ? ("up" as const) : ("down" as const));
/** The journal keeps rupees: a replay in another currency isn't saved to it, and the page says so up front (DB-031). */
const JOURNAL_RUPEES = "The journal keeps trades in rupees, so a replay in another currency isn't saved to it; you still see its result.";
/** A quantity grouped the way its currency's money is (DB-032: "Long 1,00,00,00,000" for dollars). */
const qtyIn = (q: number, cur: string) => qtyText(q, undefined, cur === "INR" ? "IN" : "US");

function Setup({ ov, onStart }: { ov: Overview; onStart: (s: Session) => void }) {
  const { markets, fail, me } = useApp();
  const live = markets.filter((m) => m.status === "live" && m.id !== "CSV");
  // the market and the candles last used, kept on this device for the next replay
  const [mid, setMid] = usePersisted("stratlab.replay.market", "IN");
  const market = live.find((m) => m.id === mid) ?? live[0];
  // a random replay is a NIFTY 50 stock: with India's data offline it can't start, and the button says why (DB-030)
  const indiaLive = live.some((m) => m.id === "IN");
  const [problem, setProblem] = useState<string | null>(null);
  const rupees = (market?.currency ?? "INR") === "INR";
  const [inst, setInst] = useState<Instrument | null>(null);
  const [tf, setTf] = usePersisted<string>("stratlab.replay.tf", "1d");
  const [start, setStart] = useState(() => new Date(Date.now() - 400 * 86400_000).toISOString().slice(0, 10));
  const [busy, setBusy] = useState(false);
  // a chart's "Practise on it" hands over what to replay (/trade/replay?market=IN&symbol=INFY)
  const [q] = useSearchParams(), want = { market: (q.get("market") ?? "").toUpperCase(), symbol: q.get("symbol") ?? "" }, wants = /^[A-Z]{2,6}$/.test(want.market) && /^[A-Za-z0-9&._=-]{1,40}$/.test(want.symbol);
  useEffect(() => {
    if (!wants) return;
    let on = true;
    setMid(want.market);
    void findPrefill(want, api).then((i) => { if (on && i) setInst(i); });
    return () => { on = false; };
  }, [wants, want.market, want.symbol]); // eslint-disable-line react-hooks/exhaustive-deps
  const go = async (random: boolean) => {
    setBusy(true);
    setProblem(null);
    try {
      onStart(await api<Session>("/trade/replay", { method: "POST", body: random ? { random: true, tf } : { instrument: inst?.id, tf, start } }));
    } catch (e) { setProblem((e as Error)?.message || "The replay couldn't start. Try again in a minute."); fail(e); } finally { setBusy(false); }
  };
  const sizes = CANDLE_SIZES.filter((c) => ov.tfs.includes(c.value));
  return (
    <KeptBox id="new-replay" testId="rp-new" name="Start a replay" note="pick, or let us surprise you">
      <form className="rpl-new" aria-label="Pick a stock and a date" onSubmit={(e) => { e.preventDefault(); void go(false); }}>
        <div className="rpl-line">
          {live.length > 1 && (
            <Field label="Market">{(id) => <Select id={id} value={market?.id ?? ""} onChange={(v) => { setMid(v); setInst(null); }} options={live.map((m) => ({ value: m.id, label: m.name }))} />}</Field>
          )}
          <FieldGroup label={market?.id === "IN" ? "Stock, index or F&O" : "What to replay"} wide>
            {inst ? (
              <div className="k-row rpl-picked"><Badge tone="ok">{inst.symbol}</Badge><button type="button" className="btn quiet sm" onClick={() => setInst(null)}>Pick another</button></div>
            ) : market ? <InstrumentSearch market={market} compact onPick={setInst} placeholder={market.id === "IN" ? "RELIANCE, NIFTY 50" : undefined} /> : <p className="k-small k-muted">Market data is offline right now.</p>}
          </FieldGroup>
          <DateField label="From" value={start} max={new Date(Date.now() - 86400_000).toISOString().slice(0, 10)} onChange={setStart} />
          <div className="rpl-go">
            <button type="submit" className="btn" disabled={busy || !inst || !start}>{busy ? "Loading candles…" : "Start replay"}</button>
            <button type="button" className="btn outline" disabled={busy || !indiaLive} onClick={() => go(true)}>Surprise me</button>
            <Info>A NIFTY 50 stock on a random past date. The name and the dates stay hidden until you finish, so you can't remember what happened next.</Info>
          </div>
        </div>
        <FieldGroup label="Each candle is" info={`Smaller candles go back only a few months (5-minute about four), daily candles years. ${CANDLE_LIMITS}`} infoLabel="About candle sizes">
          <ChipBar wrap label="Candle size" value={tf} onChange={setTf} options={sizes.map((c) => ({ value: c.value, label: TF_NAME[c.value] ?? c.label }))}
            custom={{ storageKey: `stratlab.chips.replay.${me?.id ?? "anon"}`, units: CANDLE_UNITS, defaultUnit: "min", validate: candleCheck(ov.tfs) }} />
        </FieldGroup>
        {!busy && (!inst || !start) && <p className="k-note">{!inst ? "To start one of your own, pick what to replay first." : "Choose a date to start from first."}</p>}
        {!indiaLive && <p className="k-note" data-testid="rp-random-off">A surprise picks a NIFTY 50 stock, and India's market data is offline right now, so it can't start. Pick something from another market.</p>}
        {!rupees && <p className="k-note" data-testid="rp-not-saved">{JOURNAL_RUPEES}</p>}
        {problem && <p className="k-note k-bad" role="alert" data-testid="rp-problem">{problem}</p>}
      </form>
    </KeptBox>
  );
}

function Player({ s, onDone, onDiscard }: { s: Session; onDone: (f: Finished) => void; onDiscard: () => void }) {
  const { fail, notify } = useApp(), phone = usePhone();
  const was = useMemo(() => saved(s.id), [s.id]);
  const last = s.bars.length - 1;
  const [cursor, setCursor] = useState(() => Math.min(Math.max(was?.cursor ?? s.first - 1, s.first - 1), last));
  const [orders, setOrders] = useState<ROrder[]>(() => was?.orders ?? []);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);
  const [qty, setQty] = useState(String(s.step >= 1 ? s.step : 1));
  const [side, setSide] = useState<"long" | "short">("long");
  const [picking, setPicking] = useState<"stop" | "target" | null>(null);
  const [near, setNear] = useState({ stop: "", target: "" });          // the two prices of the order, as typed or as picked on the chart
  const [busy, setBusy] = useState(false);
  const [discarding, setDiscarding] = useState(false);
  const cur = s.currency;

  useEffect(() => { keep(s.id, { cursor, orders }); }, [s.id, cursor, orders]);
  useEffect(() => {
    if (!playing) return;
    const t = window.setInterval(() => setCursor((c) => { if (c >= last) { setPlaying(false); return c; } return c + 1; }), 1000 / speed);
    return () => window.clearInterval(t);
  }, [playing, speed, last]);

  // → steps one candle, as the Next candle button does, when the keys aren't busy elsewhere: typing in a box, a menu
  // or dialog that is open, or the chart's own keys (R5O-029)
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "ArrowRight" || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey || playing) return;
      if (closestSafe(e.target, "input, textarea, select, [contenteditable='true'], [role='dialog'], [role='menu'], [role='slider'], [role='radiogroup'], [role='tablist'], .k-chart, canvas")) return;
      e.preventDefault();
      setCursor((c) => Math.min(c + 1, last));
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [playing, last]);

  const sim = useMemo(() => simulate(s.bars, orders, s.first, cursor, s.kind, s.rates, s.step, false), [s, orders, cursor]);
  const shown = useMemo(() => s.bars.slice(0, cursor + 1), [s.bars, cursor]);
  const markers = useMemo(() => sim.fills.map((f) => ({ t: f.t, side: f.side })), [sim.fills]);
  const pos = sim.position;
  const levels = useMemo<PriceLevel[]>(() => pos ? [
    { price: pos.avg, label: pos.side === "long" ? "Bought" : "Sold", tone: "muted" as const },
    ...(pos.stop != null ? [{ price: pos.stop, label: "Stop", tone: "down" as const }] : []),
    ...(pos.target != null ? [{ price: pos.target, label: "Target", tone: "up" as const }] : []),
  ] : [], [pos]);
  const closedNet = sim.trades.reduce((n, t) => n + t.net, 0);
  const closePx = s.bars[cursor].c;
  const atEnd = cursor >= last;

  const act = (action: Action, extra: Partial<ROrder> = {}) => setOrders((o) => [...o, { i: cursor, action, ...extra }]);
  // a number only ("1e3" and "abc" refused), above 0 and worth no more than one practice order may be, said under the box
  // with Long and Short off until it is (DB-032)
  const qtyBad = qtyProblem(qty, closePx, cur, (v) => money(v, cur));
  const saves = cur === "INR";
  /** What's wrong with a stop or target for a position held this way at the last close, or null. */
  const lineBad = (kind: "stop" | "target", p: number, long: boolean) => {
    if (!Number.isFinite(p) || p <= 0) return `Enter the ${kind} as a price above 0.`;
    const ok = kind === "stop" ? (long ? p < closePx : p > closePx) : (long ? p > closePx : p < closePx);
    return ok ? null : `${long ? "After buying" : "After selling first"}, a ${kind} goes ${(kind === "stop") === long ? "below" : "above"} the last close (${price(closePx, cur)}).`;
  };
  const typed = (kind: "stop" | "target") => (near[kind].trim() ? Number(near[kind].replace(/,/g, "")) : null);
  /** The typed stop and target as orders for a position held this way; null when one of them is on the wrong side, which is said. */
  const lines = (long: boolean): [Action, number][] | null => {
    const out: [Action, number][] = [];
    for (const k of ["stop", "target"] as const) {
      const p = typed(k);
      if (p == null) continue;
      const bad = lineBad(k, p, long);
      if (bad) { notify(bad); return null; }
      out.push([k, Math.round(p * 100) / 100]);
    }
    return out;
  };
  const trade = () => {
    const q = parseQty(qty);
    if (qtyBad || q == null) { notify(qtyBad ?? "Enter a quantity above 0."); return; }
    // what is held after this order: its stop and target are that position's, and an order that closes the whole of it needs none
    const after = (pos ? (pos.side === "long" ? pos.qty : -pos.qty) : 0) + (side === "long" ? q : -q);
    const near2 = Math.abs(after) < 1e-9 ? [] : lines(after > 0);
    if (!near2) return;
    act(side, { qty: q });
    for (const [k, p] of near2) act(k, { price: p });
    setNear({ stop: "", target: "" }); setPicking(null);
  };
  const setLines = () => {
    const got = pos && lines(pos.side === "long");
    if (!got) return;
    for (const [k, p] of got) act(k, { price: p });
    setNear({ stop: "", target: "" });
  };
  /** A price pressed on the chart: the open position's stop or target at once, else written into the order. */
  const picked = (kind: "stop" | "target", p: number) => {
    const at = Math.round(p * 100) / 100;
    if (pos) { const bad = lineBad(kind, at, pos.side === "long"); if (bad) { notify(bad); return; } act(kind, { price: at }); }
    else setNear((n) => ({ ...n, [kind]: String(at) }));
    setPicking(null);
  };
  const finish = async (save: boolean) => {
    setPlaying(false); setBusy(true);
    try {
      const f = await api<Finished>(`/trade/replay/${s.id}/finish`, { method: "POST", body: { cursor, orders, save } });
      keep(s.id, null);
      onDone(f);
    } catch (e) { fail(e); } finally { setBusy(false); }
  };
  const discard = async () => {
    setDiscarding(false);
    try { await api(`/trade/replay/${s.id}`, { method: "DELETE" }); } catch { /* already gone */ }
    keep(s.id, null);
    onDiscard();
  };

  const won = sim.trades.filter((t) => t.net > 0).length, soFar = closedNet + (pos?.unrealised ?? 0), left = last - s.first + 1;
  const shares = /^in_(eq|etf)/.test(s.kind) && !s.index, anyTyped = !!(near.stop.trim() || near.target.trim());

  return (
    <Box id="replay" testId="rp-player" title={<><span data-testid="rp-label">{s.hidden ? "Hidden stock" : s.symbol}</span>, {(TF_NAME[s.tf] ?? s.tf).toLowerCase()} candles</>}
      note={s.hidden ? "its name and its dates show when you finish" : s.name && s.name !== s.symbol ? s.name : undefined} tools={<Tag tint="orange">Unfinished</Tag>}>
      <div className="rpl">
        <div className="rpl-chart">
          <div className="rpl-stage"><PriceChart symbol={s.hidden ? "Hidden" : s.symbol ?? ""} storageKey={`REPLAY-${s.id}`.slice(0, 40)} currency={cur} bars={shown} tf={s.tf} replay hideDates={s.hidden}
            timeframes={[s.tf]} markers={markers} levels={levels} height={phone ? 380 : 480}
            onPickPrice={picking ? (p) => picked(picking, p) : null}
            note={picking ? `Click the chart at the ${picking} price, or type it.` : "Orders fill at the last close shown."} />
            <div className="rpl-next">{atEnd ? "That was the last candle" : "What came next is hidden"}</div></div>
          <div className="rpl-bar">
            <button type="button" className="btn" onClick={() => setCursor((c) => Math.min(c + 1, last))} disabled={atEnd || playing} aria-keyshortcuts="ArrowRight" title="Next candle (→)">Next candle</button>
            <button type="button" className="btn outline" onClick={() => setPlaying(!playing)} disabled={atEnd} aria-pressed={playing}>{playing ? "Pause" : "Play"}</button>
            <Pick label="Speed" value={String(speed)} onChange={(v) => setSpeed(Number(v))} options={SPEEDS.map((x) => ({ value: String(x), label: `${x} a second` }))} />
            <span className="k-small k-muted" data-testid="rp-progress">{Math.max(0, cursor - s.first + 1)} of {left} candles</span>
          </div>
        </div>
        <aside className="rpl-side">
          <section className="rpl-box" aria-label="Practice account">
            <p className="rpl-k">Practice account, made so far<Info>Your closed trades after charges, and the open one at the last close before the charges to close it. No starting amount is asked for.</Info></p>
            <p className={`rpl-big ${upDown(soFar)}`} data-testid="rp-sofar">{signed(soFar, cur)}</p>
            <PairLines rows={[
              ["Holding", <span data-testid="rp-position">{pos ? `${qtyIn(pos.qty, cur)}${s.fno ? " units" : shares ? ` share${pos.qty === 1 ? "" : "s"}` : ""}${pos.side === "long" ? "" : ", sold first"}` : "Nothing"}</span>],
              pos && [pos.side === "long" ? "Bought at" : "Sold at", price(pos.avg, cur)],
              pos && ["Open now", <span className={upDown(pos.unrealised)}>{signed(pos.unrealised, cur)}</span>],
              pos?.stop != null && ["Stop", <>{price(pos.stop, cur)} <button type="button" className="link" onClick={() => act("cancel_stop")}>Remove stop</button></>],
              pos?.target != null && ["Target", <>{price(pos.target, cur)} <button type="button" className="link" onClick={() => act("cancel_target")}>Remove target</button></>],
              ["Closed trades", <span data-testid="rp-closed">{sim.trades.length}{sim.trades.length > 0 && `, ${won || "none"} made money`}</span>],
              sim.trades.length > 0 && ["Closed, after charges", <span className={upDown(closedNet)}>{signed(closedNet, cur)}</span>],
              sim.trades.length > 0 && ["Charges on those", money(sim.trades.reduce((n, t) => n + t.charges, 0), cur, 2)],
            ]} />
            {s.index && <p className="k-note">An index can't be traded itself, so no charges are counted on it.</p>}
            {sim.skipped.length > 0 && <p className="k-note">{sim.skipped.length} order{sim.skipped.length === 1 ? "" : "s"} did nothing ({sim.skipped[sim.skipped.length - 1].why.toLowerCase()}).</p>}
          </section>
          <form className="rpl-box rpl-order" aria-label="Practice order" onSubmit={(e) => { e.preventDefault(); trade(); }}>
            <h3>Practice order</h3>
            <Seg label="Buy or sell" value={side} onChange={(v) => setSide(v as "long" | "short")} options={[{ value: "long", label: "Buy" }, { value: "short", label: "Sell" }]} />
            <div className="rpl-three">
              <Field label={s.fno ? "Units" : shares ? "Shares" : "Quantity"} aria-label="Quantity" inputMode="decimal" value={qty} onChange={(e) => setQty(e.target.value)} error={qty.trim() ? qtyBad : null} />
              {(["stop", "target"] as const).map((k) => <Field key={k} label={k === "stop" ? "Stop" : "Target"} aria-label={`${k === "stop" ? "Stop" : "Target"} price`} inputMode="decimal" value={near[k]} placeholder="None"
                onChange={(e) => setNear((n) => ({ ...n, [k]: e.target.value }))} />)}
            </div>
            <div className="rpl-pick">
              <button type="button" className="btn quiet sm" aria-pressed={picking === "stop"} onClick={() => setPicking(picking === "stop" ? null : "stop")}>Stop on chart</button>
              <button type="button" className="btn quiet sm" aria-pressed={picking === "target"} onClick={() => setPicking(picking === "target" ? null : "target")}>Target on chart</button>
            </div>
            <button type="submit" className="btn" disabled={!!qtyBad}>{side === "long" ? "Buy" : "Sell"} at the last close, {price(closePx, cur)}</button>
            {pos && anyTyped && <button type="button" className="btn outline" onClick={setLines}>Set them on what you hold</button>}
            {pos && <button type="button" className="btn outline" onClick={() => act("flat")}>Close the trade</button>}
            {side === "short" && pos?.side !== "long" && <p className="k-note">Selling first, to buy back later: it gains when the price falls, and a rising price has no limit to what it can lose.</p>}
          </form>
        </aside>
        <div className="rpl-end">
          {!saves && <p className="k-note" data-testid="rp-not-saved">{JOURNAL_RUPEES}</p>}
          <button type="button" className="btn quiet danger" disabled={busy} onClick={() => setDiscarding(true)}>Throw it away</button>
          {saves ? <>
            <button type="button" className="btn quiet" disabled={busy} onClick={() => finish(false)}>Finish without saving</button>
            <button type="button" className="btn outline" disabled={busy} onClick={() => finish(true)}>{busy ? "Finishing…" : "Finish and save to journal"}</button>
          </> : <button type="button" className="btn" disabled={busy} onClick={() => finish(false)}>{busy ? "Finishing…" : "Finish"}</button>}
        </div>
      </div>
      {discarding && <ConfirmDialog title="Throw this replay away?" confirmLabel="Throw it away" onConfirm={discard} onClose={() => setDiscarding(false)}>Nothing is saved.</ConfirmDialog>}
    </Box>
  );
}

function Result({ f, onNew }: { f: Finished; onNew: () => void }) {
  const cur = f.currency;
  const r = f.reveal;
  type T = Finished["trades"][number];
  const cols: Column<T>[] = [
    { key: "side", header: "First", rowHeader: true, cell: (t) => (t.side === "long" ? "Bought" : "Sold") },
    { key: "qty", header: "Qty", numeric: true, cell: (t) => qtyIn(t.qty, cur) },
    { key: "px", header: "Entry → exit", numeric: true, cell: (t) => `${price(t.entry, cur)} → ${price(t.exit, cur)}` },
    { key: "why", header: "Closed by", wrap: true, cell: (t) => closedBy(t.why) },
    { key: "ch", header: "Charges", numeric: true, cell: (t) => money(t.charges, cur, 2) },
    { key: "net", header: "After charges", numeric: true, brief: true, cell: (t) => <span className={upDown(t.net)}>{signed(t.net, cur)}</span> },
  ];
  return (
    <Box id="replay" testId="rp-done" title={`Replay finished: ${r.symbol}`} note={r.name && r.name !== r.symbol ? r.name : undefined} tools={<button type="button" className="btn outline" onClick={onNew}>Another replay</button>}>
      <p className="k-small" data-testid="rp-reveal">{r.candles} candle{r.candles === 1 ? "" : "s"} played from {dayText(r.from)} to {dayText(r.to)}.</p>
      <DemergerNote note={f.demerger_note} />
      <FigureTiles label="Result" cols={4} tiles={[
        { label: "After charges", value: signed(f.summary.net, cur), tone: tone(f.summary.net) },
        { label: "Trades", value: f.summary.n, note: `${f.summary.wins || "none"} made money` },
        { label: "Before charges", value: signed(f.summary.gross, cur), tone: tone(f.summary.gross) },
        { label: "Charges", value: money(f.summary.charges, cur, 2) },
      ]} />
      {f.trades.length > 0 && <DataTable stack tap label="This replay's trades" columns={cols} rows={f.trades} rowKey={(t) => `${t.entry_t}${t.exit_t}${t.qty}`} />}
      <p className="k-small" role="status">
        {f.saved ? <>{f.saved} practice trade{f.saved === 1 ? "" : "s"} saved to your <Link className="link" to="/trade/journal">trade journal</Link>, marked as practice.</>
          : f.why_not_saved ?? (f.trades.length ? "Not saved to the journal." : "No trades to save.")}
      </p>
    </Box>
  );
}

/** The practice trades of the replays that were finished, the last played first: what each was bought and sold at, how it closed and what it made. */
function PracticeTrades({ p }: { p: Overview["practice"] }) {
  const rows = p.trades ?? [], inr = (v: number) => price(v, "INR");
  const cols: Column<Practice>[] = [
    { key: "t", header: "Trade", rowHeader: true, cell: (t) => <><b>{t.symbol}</b><span className="rpl-sub">{qtyIn(t.qty, "INR")}{t.side === "long" ? "" : ", sold first"}</span></>, sortValue: (t) => t.symbol },
    { key: "played", header: "Played", numeric: true, info: "The day you played the replay. The candles are older.", cell: (t) => (t.played ? dayText(t.played) : "–"), sortValue: (t) => t.played },
    { key: "in", header: "Bought", numeric: true, cell: (t) => inr(t.side === "long" ? t.entry : t.exit) },
    { key: "out", header: "Sold", numeric: true, cell: (t) => inr(t.side === "long" ? t.exit : t.entry) },
    { key: "why", header: "Closed by", numeric: true, wrap: true, cell: (t) => (t.why ? closedBy(t.why) : "–") },
    { key: "ch", header: "Charges", numeric: true, cell: (t) => money(t.charges, "INR", 2), sortValue: (t) => t.charges },
    { key: "net", header: "Result", numeric: true, brief: true, cell: (t) => <span className={upDown(t.net)}>{signed(t.net, "INR")}</span>, sortValue: (t) => t.net },
  ];
  return (
    <KeptBox id="practice" testId="rp-practice-box" name="Practice trades" note="from replays you finished" tools={p.n > 0 && <Link className="btn outline" to="/trade/journal">Open the journal</Link>}>
      {p.n > 0 ? <>
        {rows.length > 0 && <DataTable stack tap compact label="Practice trades" columns={cols} rows={rows} rowKey={(t) => t.id} />}
        <p className="k-small k-muted" data-testid="rp-practice">{p.n} practice trade{p.n === 1 ? "" : "s"} in your journal, <Signed value={p.net}>{signed(p.net, "INR")}</Signed> after {money(p.charges, "INR", 2)} of charges{p.last ? `, the latest closed ${dayText(p.last)}` : ""}.{rows.length > 0 && rows.length < p.n && ` The last ${rows.length} are listed.`}</p>
      </> : <EmptyBox icon="book" tint="purple" name="No practice trades yet">Finish a replay of an Indian market (India, MCX or NSE currency) and its trades show here and in your journal, where the verdict's checks can run on them. Replays in other currencies show their result but aren't saved to the rupee journal.</EmptyBox>}
    </KeptBox>);
}

export function ReplayPage() {
  const { fail } = useApp();
  const [ov, setOv] = useState<Overview | null>(null);
  const [failed, setFailed] = useState(false);
  const [s, setS] = useState<Session | null>(null);
  const [done, setDone] = useState<Finished | null>(null);
  const top = useRef<HTMLDivElement>(null);
  const load = useCallback(() => api<Overview>("/trade/replay").then((o) => { setOv(o); setFailed(false); }).catch((e) => { fail(e); setFailed(true); }), [fail]);
  useEffect(() => { load(); }, [load]);
  const [query] = useSearchParams(), asked = query.has("symbol");
  const [opening, setOpening] = useState(false), [another, setAnother] = useState(asked), phone = usePhone(), was = useRef(false);
  const open = useCallback(async (id: string) => {
    setOpening(true);
    try { setS(await api<Session>(`/trade/replay/${id}`)); setDone(null); } catch (e) { fail(e); void load(); } finally { setOpening(false); }
  }, [fail, load]);
  // the last one left unfinished stands open when the page opens, where it was left
  useEffect(() => {
    if (was.current || !ov?.allowed) return;
    was.current = true;
    if (ov.sessions[0] && !asked) void open(ov.sessions[0].id);
  }, [ov, open]); // eslint-disable-line react-hooks/exhaustive-deps
  const waiting = (ov?.sessions ?? []).filter((x) => x.id !== s?.id);
  const start = (x: Session) => { setS(x); setDone(null); setAnother(false); void load(); };
  const started = useRef(false);          // one just started comes into view; one opened by itself leaves the page at its top
  useEffect(() => { if (s && started.current) { started.current = false; top.current?.scrollIntoView({ block: "start" }); } }, [s]);

  return (
    <div className="k-page">
      <PageHeader eyebrow="Trade · Practise" title="Trade the past, without seeing the future" lede="One candle at a time, practice orders, and the result after charges" />
      {failed && !ov ? <ErrorState title="Chart replay couldn't be opened" action={{ label: "Try again", onClick: () => { void load(); } }}>Nothing was changed.</ErrorState>
        : !ov ? <Card><Skeleton label="Opening chart replay" /></Card> : !ov.allowed ? (
        // the lock note above already offers the plans: one "See plans", not two (DA-040)
        <LockedPreview title="Chart replay" actions={false} points={[
          "Pick a stock, an index or a coin and a past date: the chart stops there, with the candles after it hidden.",
          "Step forward one candle at a time and place practice orders, each with a stop and a target.",
          "See each trade's result after charges, and how you did against simply holding.",
          "Finished replays of Indian markets go to your trade journal as practice trades, where the verdict's checks can run on them.",
        ]} />
      ) : (
          <>
            {/* on a phone the replay being played comes first, and the form to start another is one row until it is asked for */}
            {phone && s && !another ? <BoxRow icon="play" tint="purple" name="Start another replay" onOpen={() => setAnother(true)}>This one is kept as unfinished</BoxRow>
              : <Setup ov={ov} onStart={(x) => { started.current = true; start(x); }} />}
            <div ref={top} className="rpl-top">
              {done ? <Result f={done} onNew={() => { setDone(null); document.querySelector('[data-section="new-replay"]')?.scrollIntoView({ block: "start" }); }} />
                : s ? <Player key={s.id} s={s} onDone={(f) => { setDone(f); setS(null); void load(); }} onDiscard={() => { setS(null); void load(); }} />
                : opening ? <Card><Skeleton label="Opening your replay" /></Card> : null}
            </div>
            {waiting.length > 0 && !opening && (
              <KeptBox id="unfinished" testId="rp-unfinished" name="Unfinished" note={s ? "others you can go on with" : "go on where you left"}>
                <Rows label="Unfinished replays">
                  {/* the date written as dates are, when it was opened and how far it got, so two replays of one start tell
                      apart (DB-033) */}
                  {waiting.map((x) => { const at = saved(x.id); const done = at && x.first != null ? Math.max(0, at.cursor - x.first + 1) : 0; return (
                    <BoxRow key={x.id} icon="candles" tint="orange" name={x.symbol && x.start ? `${x.symbol} from ${dayText(x.start)}` : x.label} tags={<Tag tint="grey">{TF_NAME[x.tf] ?? x.tf}</Tag>}
                      actions={<button type="button" className="btn sm outline" onClick={() => open(x.id)}>Continue</button>}>
                      Opened {fmtDateTime(x.created, { year: false })}{x.candles ? `, candle ${done} of ${x.candles}` : ""}{at?.orders.length ? `, ${at.orders.length} order${at.orders.length === 1 ? "" : "s"}` : ""}</BoxRow>
                  ); })}
                </Rows>
              </KeptBox>
            )}
            <PracticeTrades p={ov.practice} />
            <TradeBoxes page="replay" label="More about chart replay" rows={[{ id: "how", icon: "doc", tint: "purple", name: "How practice orders fill", what: "At the last close shown. Rupee markets save to your journal as practice", body: () => (
              <FactBoxes label="How practice orders fill" facts={[
                { icon: "candles", tint: "blue", name: "Buying and selling", text: "An order fills at the close of the last candle shown. What's open when you finish closes at the last candle shown." },
                { icon: "target", tint: "orange", name: "Stop and target", text: "They work from the next candle on. After buying, the stop fills when a candle's low reaches it (at the open if it opened below), the target when the high does; after selling first, the other way round. When one candle reaches both, the stop counts first." },
                { icon: "book", tint: "purple", name: "Your journal", text: "Finished replays in rupees (India, MCX and NSE currency) go to your journal as practice; the journal keeps rupees only." },
                { icon: "doc", tint: "grey", name: "What this is", text: ov.note },
              ]} />) }]} />
          </>
        )}
    </div>
  );
}
