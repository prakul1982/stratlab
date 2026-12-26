import { SendToZerodha } from "../components/SendToZerodha";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api, ApiError } from "../lib/api";
import { useApp } from "../lib/app";
import { money, pct, price, qtyShort, TF_NAME, tzOf, when, fmtDate } from "../lib/format";
import { sessionPath, upDown } from "../lib/tradeUi";
import type { LiveSnapshot } from "../lib/types";
import { PriceChart, strategyStudies, type Tf } from "../charts/price/lazy";
import type { PriceLevel } from "../charts/price/engine";
import { Info } from "../components/ui";
import { Badge, Card, ConfirmDialog, EmptyState, ErrorState, FactTable, Notice, Skeleton } from "../components/kit";
import { Behind, BehindPart, CalmHead } from "../components/viz";
import { PaperList } from "../components/paper/PaperList";
import { SessionPicture, SessionSwitch, usePaperFacts } from "../components/paper/SessionPicture";
import { gainText } from "../lib/paperView";
import { HELP } from "../lib/help";
import { sessionFeed } from "../lib/marketHours";
import { GroupSession, type GroupSnapshot } from "../components/GroupSession";
import { SurvBadges, survRegion } from "../components/Surveillance";
import { FoBadges } from "../components/FoBadges";
import { foSymbol } from "../lib/foChanges";
import { Earlier, splitToday } from "../components/Earlier";
import { OrderList, type PaperOrder } from "../components/OrderList";
import { fillsLine, rulesLines, STOP_DIALOG, stoppedOpenLine } from "../lib/paperText";
import { addedStop, opSay, refName, stopWords } from "../lib/rules";
import "./trade/trade.css";
import "./trade/paper.css";

/* /paper: every paper session together (components/paper/PaperList). /paper/:sid: one session as the same picture, larger: its value against holding the share, its
 * account beside it, then its live chart, its orders and its rules. */

/** The session's candles, updated in place every few seconds: the forming candle is the server's (its open, high and low from the
 * day's real figures, LIVE10B-013), else it grows from the prices seen so far (an older server sent the close alone). */
function LiveChart({ snap, cur, note }: { snap: LiveSnapshot; cur: string; note?: string }) {
  const forming = useRef<{ t: string; o: number; h: number; l: number } | null>(null);
  const f = snap.forming;
  if (f && (!forming.current || forming.current.t !== f.t)) forming.current = { t: f.t, o: f.o ?? f.c, h: f.h ?? f.c, l: f.l ?? f.c };
  if (f && forming.current) {
    if (f.o != null) forming.current.o = f.o;
    forming.current.h = Math.max(forming.current.h, f.h ?? f.c, f.c); forming.current.l = Math.min(forming.current.l, f.l ?? f.c, f.c);
  }
  const bars = useMemo(() => {
    const out: { t: string; o: number; h: number; l: number; c: number }[] = snap.bars.slice();
    const fm = forming.current;
    if (f && fm && (!out.length || f.t > out[out.length - 1].t)) out.push({ t: f.t, o: fm.o, h: fm.h, l: fm.l, c: f.c });
    return out;
  }, [snap.bars, f]);
  const markers = useMemo(() => snap.events.filter((e) => e.side).map((e) => ({ t: e.t, side: e.side })), [snap.events]);
  const a = snap.account;
  const levels = useMemo<PriceLevel[]>(() => [...(a.stop ? [{ price: a.stop, label: "Stop", tone: "down" as const }] : []),
    ...(a.target ? [{ price: a.target, label: "Target", tone: "up" as const }] : [])], [a.stop, a.target]);
  const s = snap.strategy;
  const studies = useMemo(() => strategyStudies([...s.entry, ...s.exit, ...(s.shortEntry ?? []), ...(s.shortExit ?? [])]), [s]);
  return <PriceChart symbol={snap.instrument.symbol} storageKey={(snap.instrument.id || snap.instrument.symbol).slice(0, 40)} currency={cur}
    bars={bars} tf={s.tf as Tf} timeframes={[s.tf as Tf]} markers={markers} levels={levels} pageStudies={studies} height={340} note={note} />;
}

/** A session's snapshot with every list it draws present: an older or other kind of session may leave one out (R7T-011: an
 * options session's snapshot has no candles, and `bars.length` crashed the page). */
export function withLists(s: LiveSnapshot): LiveSnapshot {
  return { ...s, bars: s.bars ?? [], events: s.events ?? [], equity_curve: s.equity_curve ?? [] };
}

function SessionView({ sid }: { sid: string }) {
  const { fail, refreshMe, markets } = useApp();
  const nav = useNavigate(), facts = usePaperFacts(), onDeleted = () => nav("/paper");
  const [snap, setSnap] = useState<LiveSnapshot | null>(null);
  const [ask, setAsk] = useState<"stop" | "delete" | null>(null);
  // one stop or delete at a time: a second click while it is in flight is dropped
  const acting = useRef(false);
  const once = async (f: () => Promise<void>) => {
    if (acting.current) return;
    acting.current = true;
    try { await f(); } finally { acting.current = false; }
  };

  const [error, setError] = useState<string | null>(null);
  const [missing, setMissing] = useState(false);
  const told = useRef(false);          // a failing poll is said once, not every 3 seconds
  const poll = useRef<number>(undefined);

  // `live` is false once the effect is cleaned up (another session, or the page left): a late answer is dropped
  const load = useCallback(async (live: () => boolean = () => true) => {
    try {
      const s = withLists(await api<LiveSnapshot>(`/live/sessions/${sid}`));
      if (live()) { setSnap(s); setError(null); told.current = false; }
    } catch (e) {
      if (!live()) return;
      setError((e as Error)?.message || "Something went wrong. Try again.");
      // no session at this address: nothing will come back, so the polling stops and the page says so
      if (e instanceof ApiError && (e.status === 404 || e.status === 400 || e.status === 422)) { setMissing(true); window.clearInterval(poll.current); return; }
      if (!told.current) { told.current = true; fail(e); }
    }
  }, [sid, fail]);

  useEffect(() => {
    let live = true;
    const on = () => live;
    setSnap(null);
    setError(null);
    setMissing(false);
    told.current = false;
    void load(on);
    poll.current = window.setInterval(() => { if (!document.hidden) void load(on); }, 3000);
    return () => { live = false; window.clearInterval(poll.current); };
  }, [load]);

  // an options or signal session's id here opens its own page (R7T-011)
  const own = snap ? sessionPath({ id: sid, kind: (snap as unknown as { kind?: string }).kind, instrument: snap.instrument as { type?: string; signal?: boolean } }) : null;
  useEffect(() => { if (own && own !== `/paper/${sid}`) nav(own, { replace: true }); }, [own, sid, nav]);

  if (!snap && missing) return <Card><EmptyState title="Session not found" action={{ label: "See your sessions", to: "/paper" }}>There's no paper session at this address. It may have been deleted, or the link may be from another account.</EmptyState></Card>;
  if (!snap && error) return <Card><ErrorState title="The session didn't load" action={{ label: "Try again", onClick: () => { void load(); } }}>{error}</ErrorState></Card>;
  if (!snap || (own && own !== `/paper/${sid}`)) return <Card><Skeleton label="Connecting to the session" /></Card>;
  if ((snap as unknown as GroupSnapshot).kind === "group") {
    const g = snap as unknown as GroupSnapshot;
    return <GroupSession snap={g} facts={facts}
      onStop={() => once(async () => { try { await api(`/live/sessions/${sid}/stop`, { method: "POST" }); await load(); refreshMe(); facts.again(); } catch (e) { fail(e); } })}
      onDelete={() => once(async () => { try { await api(`/live/sessions/${sid}`, { method: "DELETE" }); onDeleted(); } catch (e) { fail(e); } })} />;
  }
  const running = snap.status === "running";
  const cur = snap.instrument.currency || (snap.instrument.market === "IN" || !snap.instrument.market ? "INR" : "");
  const tz = tzOf(snap.instrument);
  const intraday = snap.strategy.tf !== "1d";
  const a = snap.account;
  const alwaysOpen = snap.instrument.market === "CRYPTO";
  const marketClose = markets.find((m) => m.id === snap.instrument.market)?.hours?.close ?? null;
  // orders: today's in view, the earlier ones open under them
  const orders: PaperOrder[] = snap.events.map((e) => ({ ...e, sym: snap.instrument.symbol }));
  const { today, earlier } = splitToday(orders, (e) => e.t, tz);
  // broker148: the newest of today's orders, for an Indian share (NSE or BSE, delivery); the quantity whole. Futures and options aren't
  // sent from here: a paper session's symbol is the share or index, not a Kite contract
  const inst = snap.instrument;
  const latest = today.length ? today[today.length - 1] : null;
  const exch = inst.exchange === "BSE" ? "BSE" : "NSE";
  const zerodhaOrder = latest && inst.market === "IN" && (inst.exchange === "NSE" || inst.exchange === "BSE") && inst.type !== "INDEX" && !inst.strike && !inst.expiry && Math.round(latest.qty) > 0
    ? { exchange: exch as "NSE" | "BSE", tradingsymbol: inst.symbol, transaction_type: latest.side === "sell" ? "SELL" as const : "BUY" as const,
        quantity: Math.round(latest.qty), order_type: "MARKET" as const, product: "CNC" as const }
    : null;
  const closedPnl = earlier.reduce((n, e) => n + (e.pnl ?? 0), 0);
  // the market's own hours first: after the close it's "Market closed · opens …", not a lost connection (lib/marketHours)
  const feed = sessionFeed({ feedConnected: snap.feed_connected, lastTickAt: snap.last_tick_at, alwaysOpen,
    market: markets.find((m) => m.id === snap.instrument.market) });

  const stop = () => {
    setAsk(null);
    return once(async () => { try { await api(`/live/sessions/${sid}/stop`, { method: "POST" }); await load(); refreshMe(); facts.again(); } catch (e) { fail(e); } });
  };

  const remove = () => {
    setAsk(null);
    return once(async () => { try { await api(`/live/sessions/${sid}`, { method: "DELETE" }); onDeleted(); } catch (e) { fail(e); } });
  };

  // every money figure to the cent, as the replay's are (DB-022: "$10" and "$9,985" beside "$0.00")
  const rows: [string, string, number | null, string | null][] = [
    ["Cash", money(a.cash, cur, 2), null, HELP.cash],
    ["Open position", a.qty ? `${qtyShort(a.qty, snap.instrument.market)} at ${price(a.entry ?? 0, cur)}` : "None", null, null],
    ["Unrealised P&L", money(a.unrealised, cur, 2), a.unrealised, `${HELP.unrealised} It already counts the costs of the entry.`],
    ["Realised P&L", money(a.realised, cur, 2), a.realised, HELP.realised],
    ["Closed trades", a.trades ? `${a.trades} (${a.wins} won)` : "0", null, null],
    ...(snap.charges != null ? [["Charges so far", money(snap.charges, cur, 2), null, "Brokerage, taxes and fees paid so far. Slippage is in the prices the orders filled at."] as [string, string, null, string]] : []),
  ];

  // one "now" price (DB-020): the header's is the latest trade, the chart's candles are closed ones unless one is forming,
  // and the chart says which; a stopped session's price is the last before the stop, with its time
  const lastBar = snap.bars[snap.bars.length - 1];
  // (said from what the chart draws: a forming candle is drawn whenever the snapshot has one, so the caption never calls it closed, RC1-008)
  const chartNote = snap.forming ? `${TF_NAME[snap.strategy.tf]} candles. The last one is still forming: it moves with each price until it closes.`
    : lastBar ? `${TF_NAME[snap.strategy.tf]} candles, closed ones only: the last closed ${when(lastBar.t, tz, intraday, true)}.${running && snap.last_price != null ? " The latest price is above the chart." : ""}` : undefined;
  const priceHead = snap.last_price == null ? undefined : running
    ? `${snap.instrument.symbol} ${price(snap.last_price, cur)}, latest price${snap.last_tick_at ? `, ${when(snap.last_tick_at, tz, true, true)}` : ""}`
    : `${snap.instrument.symbol} ${price(snap.last_price, cur)}, the last price before the stop${snap.last_tick_at ? ` (${when(snap.last_tick_at, tz, true, true)})` : ""}`;
  // the equity curve from the starting capital (DB-022: it began at the first candle, with no $10,000 point)
  const curve = snap.equity_curve.length && snap.equity_curve[0].t > snap.started_at ? [{ t: snap.started_at, eq: a.capital }, ...snap.equity_curve] : snap.equity_curve;
  const market = markets.find((m) => m.id === snap.instrument.market);
  const s = snap.strategy;
  const cond = (c: (typeof s.entry)[number]) => `${refName(c.l)} ${opSay(c.op)} ${refName(c.r)}`;
  const closedTrades = orders.filter((e) => e.side && e.pnl != null), gain = a.equity - a.capital;
  const away = (x: number) => (snap.last_price ? `${pct((x / snap.last_price - 1) * 100, 1)} from the price` : undefined);
  const figures = a.qty ? [{ label: "Stop", value: a.stop ? price(a.stop, cur) : "None", note: a.stop ? away(a.stop) : undefined }, { label: "Target", value: a.target ? price(a.target, cur) : "None", note: a.target ? away(a.target) : undefined }] : [];

  const pair = snap.events.length > 0;            // with no order yet its one line is a short card of its own, not a hole beside the rules
  return (
    <div className="k-page">
      <CalmHead eyebrow="Trade · Paper trading" title={snap.name} label="Paper trading"
        lede={<>{snap.instrument.symbol}, {TF_NAME[snap.strategy.tf].toLowerCase()} candles, {running ? "running" : snap.status} on fake money since {when(snap.started_at, tz, true, true)}.</>}
        actions={<><SurvBadges region={survRegion(snap.instrument)} symbol={snap.instrument.symbol} /><FoBadges region={survRegion(snap.instrument)} symbol={foSymbol(snap.instrument)} />
          {running ? <span className="k-row" data-testid="feed-line"><Badge tone={feed.tone}>{feed.text}</Badge><Info>{HELP.feed}</Info></span> : <Badge tone={snap.status === "paused" ? "warn" : "plain"}>{snap.status}</Badge>}</>}>
        <SessionSwitch facts={facts} sid={sid} />
        {running ? <button type="button" className="btn danger" onClick={() => setAsk("stop")}>Stop session</button> : <button type="button" className="btn danger" onClick={() => setAsk("delete")}>Delete</button>}
      </CalmHead>
      {!running && snap.stop_reason && <Notice>Stopped: {snap.stop_reason}</Notice>}
      {snap.notice && <Notice tone="warn">{snap.notice}</Notice>}
      {a.emptied_on && <Notice tone="warn"><b>Account emptied on {fmtDate(a.emptied_on)}.</b> The account reached zero, so the position was closed and nothing opens again; the loss stops at −100%.</Notice>}
      {!running && a.qty > 0 && (
        <Notice className="stopped-open">
          {stoppedOpenLine(a.side, a.qty, price(a.entry ?? 0, cur), a.valued_at != null ? price(a.valued_at, cur) : null)}
        </Notice>
      )}

      <SessionPicture sid={sid} facts={facts} capital={a.capital} curve={curve} cur={cur || "INR"} tz={tz} intraday={intraday} figures={figures} info={`From the starting ${money(a.capital, cur, 0)} of fake money.`}>
        <div data-testid="paper-account"><p className="pp-k">Equity <Info label="What is Equity?">{HELP.equityLive}</Info></p><p className="pp-big">{money(a.equity, cur, 2)}</p>
          <p className={`pp-ch ${upDown(gain)}`}>{gainText(gain, cur, 2)} ({pct((a.equity / a.capital - 1) * 100, 2)})</p></div>
        {/* TABLE-SWEEP: the account's figures as one table, item and figure (owner, 29 Oct) */}
        <FactTable label="Paper account" itemHead="Item" figureHead="Figure" numeric
          rows={rows.map(([k, v, sign, help]) => ({ id: k, k: <>{k}{help && <Info label={`What is ${k}?`}>{help}</Info>}</>, v: <span className={upDown(sign)}>{v}</span> }))} />
      </SessionPicture>

      <Behind page="paper-session" rows={[
        { id: "chart", name: running ? "Live chart" : "Chart", testId: "sess-chart", open: "wide", now: priceHead && <span data-testid="sess-price">{priceHead}</span>, body: () => (
          <BehindPart label={running ? "Live chart" : "Chart"} info={<span data-testid="sess-fills">{fillsLine(s.risk, market?.costs, money(s.risk.brokerage, cur, 2))}</span>}>
            <div className="sess-chart">{snap.bars.length ? <LiveChart snap={snap} cur={cur} note={chartNote} /> : <p className="k-small k-muted">The chart fills in as candles close.</p>}</div>
          </BehindPart>) },
        { id: "orders", name: "Orders", testId: "sess-orders", open: pair ? "main" : "wide", count: orders.length, body: () => (
          <BehindPart label="Orders">
            {today.length ? <OrderList events={today} cur={cur} tz={tz} newest tf={snap.strategy.tf} close={marketClose} />
              : <p className="k-small k-muted">{!snap.events.length ? "No orders yet. They appear when your rules fire on a closed candle." : "No orders today."}</p>}
            {/* broker148: your own rules' latest order, as a Kite order you review and place yourself (Indian shares only) */}
            {zerodhaOrder && <SendToZerodha source="paper_session" label="Place this order on Zerodha" orders={[zerodhaOrder]} />}
            <Earlier label="Earlier orders" count={earlier.length} className="in-card" open
              note={<><span className={upDown(closedPnl)}>{money(closedPnl, cur)}</span> on closed trades</>}>
              <OrderList events={earlier} cur={cur} tz={tz} newest tf={snap.strategy.tf} close={marketClose} />
            </Earlier>
          </BehindPart>) },
        { id: "rules", name: "Rules", open: pair ? "side" : "wide", testId: "sess-rules-card", body: () => (
          <BehindPart label="Rules">
            <ul className="k-list" data-testid="sess-rules">
              {rulesLines(s, cond).map((x) => <li key={x}>{x}</li>)}
              <li>{s.risk.sl ? `A ${stopWords(s.risk.sl, s.risk.stopType)}` : "No stop"}{s.risk.tgt ? `, a ${s.risk.tgt}${s.risk.tgtType === "points" ? "-point" : s.risk.tgtType === "r" ? "R" : "%"} target` : ", no target"}; {money(s.risk.capital, cur, 0)} of fake money.</li>
              {snap.instrument.stopDefault && s.risk.sl > 0 && <li data-testid="sess-default-stop">{addedStop(s.risk)}</li>}
            </ul>
          </BehindPart>) },
        // nothing to list until a trade has closed: the account beside the picture already says "Closed trades 0" (RC2A-033: a full-width card of "None yet")
        closedTrades.length > 0 && { id: "closed", name: "Closed trades", count: a.trades, body: () => <BehindPart label="Closed trades"><OrderList events={closedTrades} cur={cur} tz={tz} newest tf={snap.strategy.tf} close={marketClose} /></BehindPart> },
      ]} />
      {ask === "stop" && <ConfirmDialog title="Stop this session?" confirmLabel="Stop session" onConfirm={stop} onClose={() => setAsk(null)}>
        {STOP_DIALOG}</ConfirmDialog>}
      {ask === "delete" && <ConfirmDialog title={`Delete "${snap.name}"?`} confirmLabel="Delete session" onConfirm={remove} onClose={() => setAsk(null)}>
        Its orders go with it. This can't be undone.</ConfirmDialog>}
    </div>
  );
}

/** /paper: every session together (components/paper/PaperList). /paper/:sid: one of them. */
export function PaperPage() {
  const { sid } = useParams();
  return sid ? <SessionView key={sid} sid={sid} /> : <PaperList />;
}
