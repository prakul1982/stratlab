import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, ApiError } from "../lib/api";
import { useApp } from "../lib/app";
import { fmtDate, money, pct, price, when } from "../lib/format";
import { dayStat, upDown } from "../lib/tradeUi";
import { HELP } from "../lib/help";
import type { OptionSnapshot } from "../lib/types";
import { OPTIONS_STOP_DIALOG } from "../lib/paperText";
import { flatLine, legWords } from "../lib/options";
import { NothingOpen, OpenLegs, OpenPayoff, openTiles, pictured, SessionModel, SessionResults, TradeGreeks, useHeldModel } from "../components/paper/OptionSession";
import { SessionPicture, SessionSwitch, todayTile, useDeepest, usePaperFacts } from "../components/paper/SessionPicture";
import { daysRun } from "../lib/paperTrades";
import { gainText } from "../lib/paperView";
import { Info } from "../components/ui";
import { Badge, Card, ConfirmDialog, ErrorState, FactTable, Notice, PageHeader, Skeleton } from "../components/kit";
import { BoxRow, FigureTiles, Tag } from "../components/kit/blocks";
import { BehindPart, CalmHead } from "../components/viz";
import { TradeBoxes } from "../components/trade/TradeBoxes";
import { splitToday } from "../components/Earlier";
import { OrderList, ordersSince } from "../components/OrderList";
import "./trade/trade.css";
import "./trade/options.css";
import "./trade/paper.css";
import "../components/paper/session.css";
import { optionsMarket, sessionFeed } from "../lib/marketStamps";

const TZ = "Asia/Kolkata";
const inr = (v: number | null | undefined) => money(v, "INR");

/* /options/s/:sid: one options paper session: what the open trade makes at each level, its legs beside its Greeks, every trade it finished, then the model in full, the account's
 * curve, its rules, its orders and what the VIX filter held back in boxes (components/paper/OptionSession). */

export function OptionsSession() {
  const { sid = "" } = useParams();
  const { fail, refreshMe, markets } = useApp();
  const nav = useNavigate();
  const [snap, setSnap] = useState<OptionSnapshot | null>(null);
  const [ask, setAsk] = useState<"stop" | "delete" | null>(null);
  const facts = usePaperFacts(), model = useHeldModel(snap), deep = useDeepest(facts, sid, snap?.account?.capital ?? 0);

  // why there's nothing to show: no session at this address (polling stops), or it couldn't be read (said once, retried)
  const [problem, setProblem] = useState<{ missing: boolean; text: string } | null>(null);
  const told = useRef(false);
  const poll = useRef<number>(undefined);
  const load = useCallback(async () => {
    try { setSnap(await api<OptionSnapshot>(`/live/sessions/${sid}`)); setProblem(null); told.current = false; } catch (e) {
      const missing = e instanceof ApiError && (e.status === 404 || e.status === 400 || e.status === 422);
      setProblem({ missing, text: (e as Error)?.message || "Something went wrong." });
      if (missing) { window.clearInterval(poll.current); return; }        // nothing will come back at this address
      if (!told.current) { told.current = true; fail(e); }
    }
  }, [sid, fail]);
  useEffect(() => {
    setSnap(null);
    setProblem(null);
    told.current = false;
    load();
    poll.current = window.setInterval(() => { if (!document.hidden) load(); }, 3000);
    return () => window.clearInterval(poll.current);
  }, [load]);

  if (!snap && problem?.missing) return (
    <div className="k-page">
      <PageHeader eyebrow="Not found" title="Options session not found" lede="There's no options session at this address. It may have been deleted, or the link may be from another account." />
      <div className="gate-actions"><Link className="btn" to="/options">Go to the options builder</Link></div>
    </div>
  );
  if (!snap && problem) return <div className="k-page"><PageHeader eyebrow="Trade · Practise" title="Options session" />
    <ErrorState title="The session couldn't be opened" action={{ label: "Try again", onClick: () => { void load(); } }}>{problem.text} It is tried again every few seconds.</ErrorState></div>;
  if (!snap) return <div className="k-page"><PageHeader eyebrow="Trade · Practise" title="Options session" /><Card><Skeleton label="Connecting to the session" /></Card></div>;
  const running = snap.status === "running";
  const a = snap.account, p = snap.position, s = snap.strategy;
  const { today } = splitToday(snap.trades, (x) => x.closed, TZ);
  // the order log also keeps a line when the India VIX filter held an entry back; those aren't orders
  const orders = snap.events.filter((e) => e.kind !== "skip");
  const skips = snap.events.filter((e) => e.kind === "skip").slice(-5).reverse();
  const openOrders = p ? ordersSince(orders, p.opened) : [];
  // the strategy's own exchange's hours first (lib/marketHours): after the close it says so and when it opens, not "Reconnecting"
  const closed = sessionFeed({ feedConnected: snap.feed_connected, lastTickAt: null, market: optionsMarket(markets, s.exchange) });
  const feed = closed.text.startsWith("Market closed") ? closed
    : !snap.feed_connected ? { text: "Reconnecting to prices", tone: "plain" as const } : snap.fresh ? { text: "Live option prices", tone: "live" as const }
      // fills are in, so prices have been read: not "waiting for the first" (RC2A-032, the page opened before the first tick settled)
      : orders.length > 0 || p ? { text: "Reading the latest prices", tone: "plain" as const } : { text: "Waiting for the first prices", tone: "plain" as const };

  const stop = async () => {
    setAsk(null);
    try { await api(`/live/sessions/${sid}/stop`, { method: "POST" }); await load(); refreshMe(); } catch (e) { fail(e); }
  };
  const remove = async () => {
    setAsk(null);
    try { await api(`/live/sessions/${sid}`, { method: "DELETE" }); nav("/options"); } catch (e) { fail(e); }
  };

  // today's result is the open trade alone before any trade has closed: one figure, not the same one twice (RC2A-037)
  const day = running && p && !(a.today ?? 0) && !today.length ? null : dayStat(running, snap.status, a.today, p ? p.net : 0);
  const fig = (k: string, v: number | null, text?: string | null) => ({ id: k, k, v: <span className={upDown(v ?? 0)}>{text ?? inr(v)}</span> });
  const results = [fig("Open trade, after costs", p ? p.net : null, p ? null : "No open trade"), ...(day ? [fig(day.label, day.value ?? null, day.text)] : []), fig("All closed trades", a.realised)];

  const live = running && !!p && snap.legs.some((l) => l.open), pic = live ? pictured(snap, model) : null, name = snap.instrument.underlying, gain = a.equity - a.capital;
  const ran = daysRun(snap.started_at, running ? Date.now() : snap.stopped_at ?? Date.now());

  return (
    <div className="k-page">
      <CalmHead eyebrow="Trade · Practise" title={snap.name} label="Options session"
        lede={<><Link to="/options" className="link">← Options builder</Link> · {snap.instrument.underlying} options · {snap.instrument.exchange}{snap.expiry ? ` · expiry ${fmtDate(snap.expiry, { weekday: true })}` : ""} · started {when(snap.started_at, TZ, true, true)}</>}
        actions={running ? <span className="k-row"><Badge tone={feed.tone}>{feed.text}</Badge><Info>{HELP.optFeed}</Info></span> : <Badge tone={snap.status === "paused" ? "warn" : "plain"}>{snap.status}</Badge>}>
        <SessionSwitch facts={facts} sid={sid} />
        {running ? <button type="button" className="btn danger" onClick={() => setAsk("stop")}>Stop session</button> : <button type="button" className="btn danger" onClick={() => setAsk("delete")}>Delete</button>}
      </CalmHead>
      {!running && snap.stop_reason && <Notice>Stopped: {snap.stop_reason}</Notice>}
      {snap.notice && <Notice tone="warn">{snap.notice}</Notice>}
      {p?.held && <Notice tone="warn">{p.held}</Notice>}
      {/* "the next market day", not "tomorrow": a holiday or a weekend can come first (R67-003: "tomorrow" was Tue 20 Oct, a
          holiday); and the engine's own note saying the same is not shown under it */}
      {running && a.halted && <Notice tone="warn">The daily loss cap was hit. No more trades today; it trades again from the next market day.</Notice>}
      {/* a "waiting for prices" note left from the last tick isn't shown while the market is shut: nothing is awaited (R92-005) */}
      {running && snap.note && !p && !(a.halted && /loss cap/i.test(snap.note)) && !(feed === closed && /^Waiting for (live prices|the option chain)/.test(snap.note)) && <Notice>{snap.note}</Notice>}
      {snap.signal && (
        <BoxRow icon="bell" tint={snap.signal.position === "long" ? "green" : snap.signal.position === "short" ? "orange" : "grey"} name={<>Signal: {snap.signal.name}</>} testId="opt-signal"
          tags={<Tag tint={snap.signal.position === "long" ? "green" : snap.signal.position === "short" ? "orange" : "grey"}>{snap.signal.position === "long" ? "Rules long" : snap.signal.position === "short" ? "Rules short" : "Rules flat"}</Tag>}
          tone={snap.signal.ok ? undefined : "down"}>
          on {name} {snap.signal.tf} candles{snap.signal.last_candle && <>, last candle {new Date(snap.signal.last_candle).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", timeZone: "Asia/Kolkata" })} IST{snap.signal.price != null ? ` at ${price(snap.signal.price, "INR")}` : ""}</>}
          {!snap.signal.ok && <span className="k-down">. Couldn't fetch the latest candles; retrying.</span>}</BoxRow>
      )}

      <div className="ses-tiles"><FigureTiles label="The session in figures" cols={6} testId="opt-tiles" tiles={live ? openTiles(snap, pic) : [
        { label: "Paper account", value: inr(a.equity), note: `started with ${inr(a.capital)}` },
        { label: "Made so far", value: gainText(gain, "INR"), tone: gain > 0 ? "up" : gain < 0 ? "down" : undefined, note: `${pct((a.equity / a.capital - 1) * 100, 2)}, after charges` },
        day?.value != null ? todayTile(facts, deep.row && { ...deep.row, today: day.value }, "INR", a.capital) ?? { label: day.label, value: gainText(day.value, "INR") } : { label: "Today", value: "–", note: day?.text ?? undefined },
        { label: "Closed trades", value: String(a.trades), note: a.trades ? `${a.wins} made money` : "none yet" },
        { label: "Worst fall", value: deep.fall ? pct(deep.fall.pct, 1) : "–", tone: deep.fall ? "due" : undefined, note: deep.fall ? `on ${fmtDate(deep.fall.date, { year: false })}` : "none yet" },
        { label: running ? "Running for" : "Ran for", value: `${ran} day${ran === 1 ? "" : "s"}`, note: `since ${fmtDate(snap.started_at, { tz: TZ, year: false })}` }]} /></div>

      {live && <OpenPayoff snap={snap} pic={pic} m={model} />}
      {live ? <div className="ses-pair"><OpenLegs snap={snap} orders={openOrders} /><TradeGreeks m={model} name={name} /></div>
        : p ? <OpenLegs snap={snap} orders={openOrders} /> : <NothingOpen says={flatLine(snap, today.length, optionsMarket(markets, s.exchange))} spot={snap.spot} name={name} note={!snap.trades.length} />}
      {snap.trades.length > 0 && <SessionResults trades={snap.trades} events={orders} realised={a.realised} today={today.length} />}

      <TradeBoxes page="options-session" label="More about this session" rows={[
        live && { id: "model", icon: "sliders", tint: "blue", name: "The model", testId: "session-model", what: "What if it moves, each leg's Greeks, rolling a leg", body: () => <SessionModel snap={snap} m={model} /> },
        { id: "account", icon: "line", tint: "green", name: "The account, day by day", what: `${inr(a.equity)}, from ${inr(a.capital)}`, body: () => (
          <BehindPart label="The account, day by day">
            <div data-testid="opt-account"><SessionPicture boxed sid={sid} facts={facts} capital={a.capital} curve={snap.equity_curve} cur="INR" tz={TZ} intraday step="minute" info={`From the starting ${money(a.capital, "INR", 0)} of fake money, after costs.`} />
              <p className="k-small"><b>Paper account {inr(a.equity)}</b>, <span className={upDown(gain)}>{gainText(gain, "INR")} ({pct((a.equity / a.capital - 1) * 100, 2)})</span></p>
              <FactTable label="Session results" itemHead="Item" figureHead="Figure" numeric rows={results} /></div>
          </BehindPart>) },
        { id: "rules", icon: "flag", tint: "purple", name: "Its rules", what: "When it enters, exits and stops", body: () => (
          <BehindPart label="Its rules">
            <ul className="ses-list" data-testid="opt-rules">
              <li>{s.legs.map((l) => `${l.side === "sell" ? "Sell" : "Buy"} ${legWords(l, s.offsetUnit)}${l.lots > 1 ? ` × ${l.lots}` : ""}`).join(", ")}</li>
              {s.vix && <li data-testid="rule-vix">Enter only while India VIX is {s.vix.min && s.vix.max ? `between ${s.vix.min} and ${s.vix.max}` : s.vix.max ? `at or below ${s.vix.max}` : `at or above ${s.vix.min}`}</li>}
              <li>Enter {s.timing.entry}–{s.timing.lastEntry}, up to {s.timing.maxEntries} a day{s.timing.cooldown ? `, ${s.timing.cooldown} min apart` : ""}</li>
              <li>Square off {s.timing.squareoff}</li>
              {s.risk.stopType !== "none" && s.risk.stop > 0 && <li>Stop at {s.risk.stopType === "amount" ? inr(s.risk.stop) : `${s.risk.stop}% of premium`}</li>}
              {s.risk.tgtType !== "none" && <li>Target {s.risk.tgtType === "amount" ? inr(s.risk.tgt) : `${s.risk.tgt}% of premium`}</li>}
              {s.risk.trailAfter > 0 && s.risk.trailBy > 0 && <li>Trail after {inr(s.risk.trailAfter)} by {inr(s.risk.trailBy)}</li>}
              {s.risk.legStopPct > 0 && <li>Stop a sold leg at +{s.risk.legStopPct}%</li>}
              {s.risk.dailyLoss > 0 && <li>Daily loss cap {inr(s.risk.dailyLoss)}</li>}
              {s.recenter.enabled && <li>Re-centre every {s.recenter.every} min after a {s.recenter.threshold}-strike move ({s.recenter.roll === "all" ? "every leg" : "sold legs"})</li>}
              <li>{s.sizing.mode === "margin" ? `As much as margin allows on ${inr(s.sizing.capital)}` : `${s.sizing.lots} unit${s.sizing.lots === 1 ? "" : "s"}`}</li>
            </ul>
            {((s.risk.stopType !== "none" && s.risk.stop > 0) || s.risk.dailyLoss > 0) && <p className="k-small k-muted">A stop or the daily cap is checked on each price update and closes at the next prices the market shows, so a fast move can close past it.</p>}
          </BehindPart>) },
        p && { id: "orders", icon: "list", tint: "orange", name: "Orders in this trade", count: openOrders.length, what: "Each leg, with its time", body: () => <BehindPart label="Orders in this trade"><OrderList events={openOrders} cur="INR" tz={TZ} /></BehindPart> },
        skips.length > 0 && { id: "skips", icon: "warn", tint: "gold", name: "Entries the India VIX filter held back", count: skips.length, what: "The newest, each with its reason", body: () => (
          <BehindPart label="Entries the India VIX filter held back"><ul className="ses-list" data-testid="vix-skips">
            {skips.map((e) => <li key={e.t}>{when(e.t, TZ, true, true)}: {e.why}</li>)}
          </ul></BehindPart>) },
      ]} />

      {ask === "stop" && <ConfirmDialog title="Stop this session?" confirmLabel="Stop session" onConfirm={stop} onClose={() => setAsk(null)}>
        {OPTIONS_STOP_DIALOG}</ConfirmDialog>}
      {ask === "delete" && <ConfirmDialog title={`Delete "${snap.name}"?`} confirmLabel="Delete session" onConfirm={remove} onClose={() => setAsk(null)}>
        Its orders go with it. This can't be undone.</ConfirmDialog>}
    </div>
  );
}
