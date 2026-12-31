import { useState, type ReactNode } from "react";
import { STOP_DIALOG } from "../lib/paperText";
import { useApp } from "../lib/app";
import { fmtDate, money, pct, price, qtyShort, TF_NAME, tzOf, when } from "../lib/format";
import { HELP } from "../lib/help";
import { dayStat, upDown } from "../lib/tradeUi";
import { Badge, ConfirmDialog, CsvButton, DataTable, Notice, type Column } from "./kit";
import { Box, EmptyBox, FigureTiles } from "./kit/blocks";
import { TradeBoxes } from "./trade/TradeBoxes";
import { PairLines } from "./trade/PickBoxes";
import { ClosedTrades } from "./paper/ClosedTrades";
import { SessionRules } from "./paper/SessionRules";
import type { Strategy } from "../lib/types";
import { daysRun } from "../lib/paperTrades";
import { gainText } from "../lib/paperView";
import { BehindPart, CalmHead } from "./viz";
import { SessionPicture, SessionSwitch, useDeepest, type PaperSessions } from "./paper/SessionPicture";
import { Info } from "./ui";
import { Earlier, splitToday } from "./Earlier";
import { OrderList } from "./OrderList";
import "../pages/trade/trade.css";
import "../pages/trade/paper.css";
import "./paper/session.css";
import { sessionFeed } from "../lib/marketStamps";

export interface GroupSnapshot {
  id: string; name: string; kind: "group"; status: "running" | "stopped" | "paused"; stop_reason?: string | null; notice?: string | null;
  instrument: { symbol: string; market: string; currency?: string; tz?: string; maxOpen?: number };
  strategy: { tf: string; risk: { capital: number } }; started_at: string; last_tick_at?: string | null; feed_connected?: boolean;
  members: { symbol: string; id: string; price: number; trades: number; pnl: number; skipped?: number; spread?: number | null;
    position: { side: "long" | "short"; qty: number; entry: number; unrealised: number; stop: number | null; target: number | null } | null }[];
  skipped: string[]; events: { t: string; side: "buy" | "sell"; qty: number; px: number; why: string; sym: string; pnl?: number; kind?: "corp" }[];
  equity_curve: { t: string; eq: number }[]; charges?: number | null;
  account: { capital: number; equity: number; realised: number; unrealised: number; open: number; max_open: number; halted: boolean;
    today: number; trades: number; wins: number; skipped?: { spread: number; price: number }; emptied_on?: string | null };
  fast?: { ticks?: boolean; maxSpreadPct?: number; minPrice?: number };
}
type Member = GroupSnapshot["members"][number];

/** A group's own page: one pot of paper money over many shares. */
export function GroupSession({ snap, facts, onStop, onDelete }: { snap: GroupSnapshot; facts: PaperSessions; onStop: () => void; onDelete: () => void }) {
  const [ask, setAsk] = useState<"stop" | "delete" | null>(null);
  const running = snap.status === "running";
  const cur = snap.instrument.currency || (snap.instrument.market === "IN" ? "INR" : "");
  const tz = tzOf(snap.instrument as never);
  const a = snap.account;
  const holding = snap.members.filter((m) => m.position);
  const { today, earlier } = splitToday(snap.events, (e) => e.t, tz);     // today's orders in view, the earlier ones folded
  const closedPnl = earlier.reduce((n, e) => n + (e.pnl ?? 0), 0);
  const { markets } = useApp();
  const feed = sessionFeed({ feedConnected: snap.feed_connected, lastTickAt: snap.last_tick_at, market: markets.find((m) => m.id === snap.instrument.market) });
  const holdCols: Column<Member>[] = [
    { key: "sym", header: "Symbol", rowHeader: true, cell: (m) => <b>{m.symbol}</b> },
    { key: "side", header: "Side", cell: (m) => (m.position!.side === "short" ? "Short" : "Long") },
    { key: "qty", header: "Qty", numeric: true, cell: (m) => qtyShort(m.position!.qty, snap.instrument.market) },
    { key: "entry", header: "Entry", numeric: true, line: true, cell: (m) => price(m.position!.entry, cur) },
    { key: "now", header: "Now", numeric: true, line: true, cell: (m) => price(m.price, cur) },
    { key: "stop", header: "Stop", numeric: true, cell: (m) => (m.position!.stop ? price(m.position!.stop, cur) : "–") },
    { key: "tgt", header: "Target", numeric: true, cell: (m) => (m.position!.target ? price(m.position!.target, cur) : "–") },
    { key: "pnl", header: "P&L", numeric: true, brief: true, cell: (m) => <span className={upDown(m.position!.unrealised)}>{money(m.position!.unrealised, cur)}</span> },
  ];
  const allCols: Column<Member>[] = [
    { key: "sym", header: "Symbol", rowHeader: true, cell: (m) => <b>{m.symbol}</b> },
    { key: "price", header: "Price", numeric: true, line: true, cell: (m) => price(m.price, cur) },
    ...(snap.fast?.maxSpreadPct ? [{ key: "spread", header: "Spread", numeric: true, cell: (m: Member) => (m.spread == null ? "–" : `${m.spread.toFixed(2)}%`) }] : []),
    { key: "trades", header: "Trades", numeric: true, cell: (m) => m.trades },
    { key: "skipped", header: "Skipped", numeric: true, cell: (m) => m.skipped || "–" },
    { key: "pnl", header: "Closed P&L", numeric: true, brief: true, cell: (m) => <span className={upDown(m.pnl)}>{money(m.pnl, cur)}</span> },
  ];
  const f = snap.fast || {}, sk = a.skipped || { spread: 0, price: 0 };
  const on = [f.ticks && "faster entries on the live price", f.maxSpreadPct && `spread limit ${f.maxSpreadPct}%`, f.minPrice && `nothing under ${price(f.minPrice, cur)}`].filter(Boolean);
  const skipped = [sk.spread && `${sk.spread} for a wide or unknown spread`, sk.price && `${sk.price} for price`].filter(Boolean);
  const d = dayStat(running, snap.status, running ? a.today : null, 0), gain = a.equity - a.capital, close = markets.find((m) => m.id === snap.instrument.market)?.hours?.close ?? null;
  const deep = useDeepest(facts, snap.id, a.capital).fall, ran = daysRun(snap.started_at, running ? Date.now() : (snap as { stopped_at?: string | null }).stopped_at ?? Date.now());
  const side: [string, ReactNode][] = [["Made on closed trades", <span className={upDown(a.realised)}>{money(a.realised, cur)}</span>],
    ["Open gain", <span className={upDown(a.unrealised)}>{money(a.unrealised, cur)}</span>], ...(snap.charges != null ? [["Charges so far", money(snap.charges, cur)] as [string, string]] : [])];
  return (
    <div className="k-page">
      <CalmHead eyebrow="Trade · Paper trading" title={snap.name} label="Paper trading" lede={<>{snap.instrument.symbol}, {TF_NAME[snap.strategy.tf].toLowerCase()} candles, {running ? "running" : snap.status} on fake money since {when(snap.started_at, tz, true, true)}.</>}
        actions={running ? <span className="k-row"><Badge tone={feed.tone}>{feed.text}</Badge><Info>{HELP.feed}</Info></span> : <Badge tone="plain">{snap.status}</Badge>}>
        <SessionSwitch facts={facts} sid={snap.id} />
        {running ? <button type="button" className="btn danger" onClick={() => setAsk("stop")}>Stop session</button> : <button type="button" className="btn danger" onClick={() => setAsk("delete")}>Delete</button>}
      </CalmHead>
      {!running && snap.stop_reason && <Notice>Stopped: {snap.stop_reason}</Notice>}
      {!running && a.open > 0 && <Notice className="stopped-open">{a.open === 1 ? "1 position was" : `${a.open} positions were`} open at the stop and stay open, each valued at its last price before the stop. Nothing more is traded.</Notice>}
      {snap.notice && <Notice tone="warn">{snap.notice}</Notice>}
      {a.emptied_on && <Notice tone="warn"><b>Account emptied on {fmtDate(a.emptied_on)}.</b> The account reached zero, so every position was closed and nothing opens again; the loss stops at −100%.</Notice>}
      {running && a.halted && <Notice tone="warn">The group's daily loss cap was hit: everything was closed and nothing new opens until the next market day.</Notice>}
      <div className="ses-tiles"><FigureTiles label="The session in figures" cols={6} tiles={[
        { label: "Paper account", value: money(a.equity, cur, 0), note: `started with ${money(a.capital, cur, 0)}` },
        { label: "Made so far", value: gainText(gain, cur, Math.abs(gain) < 100 ? 2 : 0), tone: gain > 0 ? "up" : gain < 0 ? "down" : undefined, note: `${pct(gain / a.capital * 100, 2)}, after charges` },
        // a stopped group isn't trading today: its page doesn't read "Today ₹0"
        d.value != null ? { label: d.label, value: gainText(d.value, cur), tone: d.value > 0 ? "up" : d.value < 0 ? "down" : undefined, note: pct(d.value / a.capital * 100, 2) } : { label: d.label, value: "–", note: d.text ?? undefined },
        { label: "Closed trades", value: String(a.trades), note: a.trades ? `${a.wins} made money` : "none yet" },
        { label: "Worst fall", value: deep ? pct(deep.pct, 1) : "–", tone: deep ? "due" : undefined, note: deep ? `on ${fmtDate(deep.date, { year: false })}` : "none yet" },
        { label: running ? "Running for" : "Ran for", value: `${ran} day${ran === 1 ? "" : "s"}`, note: `since ${fmtDate(snap.started_at, { tz, year: false })}` }]} /></div>
      <div className="ses-pair">
        <SessionPicture boxed fall={false} sid={snap.id} facts={facts} capital={a.capital} curve={snap.equity_curve} cur={cur || "INR"} tz={tz} intraday info={`Started with ${money(a.capital, cur, 0)} of fake money.`} />
        <Box title="The pot" note={`${a.open} of ${a.max_open} places in use`}><PairLines testId="group-account" rows={[...side, on.length > 0 && ["Switched on", on.join(", ")], skipped.length > 0 && ["Entries skipped", skipped.join(", ")]]} />
          {(snap.strategy as Strategy).entry && <SessionRules s={snap.strategy as Strategy} cur={cur} />}
          {snap.skipped.length > 0 && <p className="k-note">Left out (not enough live history): {snap.skipped.join(", ")}</p>}</Box>
      </div>
      <Box title="Open positions" note={String(holding.length)} testId="group-positions" tools={holding.length ? <CsvButton name="paper session open positions" label="Open positions" text="CSV" columns={holdCols} rows={holding} /> : undefined}>
        {holding.length === 0 ? <EmptyBox icon="clock" tint="grey" name={running ? "None right now" : "None"}>{running && `Positions open as the rules fire, up to ${a.max_open} at once.`}</EmptyBox>
          : <DataTable label="Open positions" columns={holdCols} rows={holding} rowKey={(m) => m.id} stack tap />}</Box>
      <ClosedTrades many events={snap.events} total={a.trades} cur={cur} tz={tz} intraday tf={snap.strategy.tf} close={close} market={snap.instrument.market} name="paper session closed trades" />
      <TradeBoxes page="paper-group" label="More about this session" rows={[
        { id: "orders", icon: "list", tint: "blue", name: "Orders today", testId: "group-orders", count: today.length, what: earlier.length ? `and ${earlier.length.toLocaleString("en-IN")} earlier, with their times` : "Every order, with its time", body: () => (
          <BehindPart label="Orders today">
            {today.length ? <OrderList events={today} cur={cur} tz={tz} newest tf={snap.strategy.tf} close={close} />
              : <p className="k-small k-muted">{snap.events.length ? "No orders today." : "None yet."}</p>}
            <Earlier label="Earlier orders" count={earlier.length} className="in-card" open
              note={<><span className={upDown(closedPnl)}>{money(closedPnl, cur)}</span> on closed trades</>}>
              <OrderList events={earlier} cur={cur} tz={tz} newest tf={snap.strategy.tf} close={close} />
            </Earlier>
          </BehindPart>) },
        snap.members.length > 0 && { id: "members", icon: "building", tint: "gold", name: "Every member", count: snap.members.length, what: "Its price, its trades and what they made", csv: { name: "paper session members", label: "Every member", columns: allCols, rows: snap.members }, body: () => (
          <BehindPart label="Every member"><DataTable label="Every member" columns={allCols} rows={snap.members} rowKey={(m) => m.id} /></BehindPart>) },
        { id: "account", icon: "wallet", tint: "grey", name: "What Equity means", what: "Cash plus what is open", body: () => <BehindPart label="What Equity means"><p className="k-small"><b>Equity {money(a.equity, cur, 2)}.</b> {HELP.equityLive} It is one pot over all the shares: its cash and every open position at that candle's prices.</p></BehindPart> },
      ]} />
      {ask === "stop" && <ConfirmDialog title="Stop this session?" confirmLabel="Stop session" onConfirm={() => { setAsk(null); onStop(); }} onClose={() => setAsk(null)}>
        {STOP_DIALOG}</ConfirmDialog>}
      {ask === "delete" && <ConfirmDialog title={`Delete "${snap.name}"?`} confirmLabel="Delete session" onConfirm={() => { setAsk(null); onDelete(); }} onClose={() => setAsk(null)}>
        Its orders go with it. This can't be undone.</ConfirmDialog>}
    </div>
  );
}
