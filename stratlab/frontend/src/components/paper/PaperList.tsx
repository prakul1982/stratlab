import { useCallback, useEffect, useMemo, useState, type CSSProperties } from "react";
import { Link } from "react-router-dom";
import { api } from "../../lib/api";
import { useApp } from "../../lib/app";
import { fmtDate, fmtDateTime, money, pct, price, qtyShort, TF_NAME, tzOf } from "../../lib/format";
import { viewedFreeKeepsSessions } from "../../lib/account";
import { marketState } from "../../lib/marketHours";
import { optionsMarket } from "../../lib/marketStamps";
import { OPTIONS_STOP_DIALOG, STOP_DIALOG, trialLastDay } from "../../lib/paperText";
import { foSymbol } from "../../lib/foChanges";
import { HELP } from "../../lib/help";
import { sessionPath, upDown } from "../../lib/tradeUi";
import { addUp, boxOf, daysOf, DRAW, drawing, gainText, holdRet, isOn, joinRows, KIND, LOOK, MARKET, PAPER_FILTERS, PAPER_VIEW, PERIOD, pickSessions, POSITION, RESULT, retOf, SINCE, VERSUS, type Overview, type PaperRow } from "../../lib/paperView";
import type { LiveRow } from "../../lib/types";
import { TYPED, useViewState } from "../../lib/viewState";
import { Plus } from "../Icons";
import { Badge, Card, ConfirmDialog, CsvButton, DataTable, EmptyState, ErrorState, Seg, usePhone, type Column } from "../kit";
import { Box, BoxRow, evenRows, FigureTiles, Tag } from "../kit/blocks";
import { PairLines } from "../trade/PickBoxes";
import { TradeBoxes } from "../trade/TradeBoxes";
import { FoBadges } from "../FoBadges";
import { SurvBadges, survRegion } from "../Surveillance";
import { BehindPart, CalmHead, ColumnPick, filterChips, FilterBar, FindBox, holdsOf, HowMade, Pair, Pick, PictureWait, PopButton, shownColumns, ViewControls } from "../viz";
import { dayLabel, paperFigures, PaperLines, PaperSide, several } from "./PaperPicture";
import "./paperpage.css";

/** Columns the table can add. */
const EXTRA = ["kind", "tf", "open", "share", "ret", "vs", "target", "qty", "charges", "won", "started", "stopped", "why"];
const ids = (xs: { value: string }[]) => xs.map((x) => x.value);
const tz = (r: PaperRow) => tzOf(r.instrument);
const day = (t: string | null | undefined, r: PaperRow) => (t ? fmtDate(t, { tz: tz(r) }) : "–");
const HAD = "stratlab.paper.had";
const pathOf = (r: PaperRow) => sessionPath({ id: r.id, kind: r.kind, instrument: r.instrument as { type?: string; signal?: boolean } });

/** The plan's own line: how many sessions run and how many may. */
function planLine(me: ReturnType<typeof useApp>["me"]): string {
  if (!me) return "";
  if (me.plan !== "free" || !me.trial) return `${me.live_running} of ${me.live_limit} running on the ${me.plan_info.name} plan`;
  return !me.trial.started ? "Free trial: 5 market days, starting with your first session"
    // the trial's last day in India's calendar, where it is counted, not "30 Oct, 18:30 UTC" (DP1-013)
    : me.trial.active && me.trial.ends_at ? `Free trial until the end of ${trialLastDay(me.trial.ends_at)} (India time)`
      : viewedFreeKeepsSessions(me) ? "Viewing as Free: your sessions keep running here; on a real Free plan they stop when the free trial ends"
        : "Free trial ended: sessions are stopped, upgrade to keep paper trading";
}

/** /paper: every paper session together, each one against holding its share, and the list with what each holds, stops at and has made. */
export function PaperList() {
  const { me, fail, markets, refreshMe } = useApp(), phone = usePhone();
  const [list, setList] = useState<LiveRow[] | null>(null), [over, setOver] = useState<Overview | null>(null), [read, setRead] = useState(false);
  const [failed, setFailed] = useState(false), [ask, setAsk] = useState<{ what: "stop" | "delete"; row: PaperRow } | "clear" | null>(null), [busy, setBusy] = useState(false);
  const { view: f, set, reset } = useViewState("paper", PAPER_VIEW, { show: ["", "stopped", "all"], market: undefined, kind: ["", ...Object.keys(KIND)], since: [...ids(SINCE), TYPED], pos: ids(POSITION), ret: [...ids(RESULT), TYPED], draw: ids(DRAW), period: [...ids(PERIOD), TYPED], vs: ids(VERSUS), look: ids(LOOK) }, ["q"]);
  const load = useCallback(async () => {
    try { setList(await api<LiveRow[]>("/live/sessions")); setFailed(false); } catch (e) { fail(e); setFailed(true); setList([]); }
  }, [fail]);
  const figures = useCallback(() => api<Overview>("/live/overview?rows=true").then((d) => { setOver(d); }).catch(() => undefined).finally(() => setRead(true)), []);
  useEffect(() => { void load(); }, [load]);
  // the bar and the page's buttons stand from the first frame for a reader who had sessions the last time, so nothing under the title moves when the list arrives
  const [hinted] = useState(() => { try { return localStorage.getItem(HAD) === "1"; } catch { return false; } });
  useEffect(() => { if (list) try { localStorage.setItem(HAD, list.length ? "1" : "0"); } catch { /* storage is off: the bar comes with the list */ } }, [list]);
  useEffect(() => {
    void figures();
    const t = window.setInterval(() => { if (!document.hidden) void figures(); }, 30000);
    return () => window.clearInterval(t);
  }, [figures]);

  const all = useMemo(() => joinRows(list ?? [], over), [list, over]);
  const today = new Date().toISOString().slice(0, 10), rows = useMemo(() => pickSessions(all, f, today), [all, f, today]);
  const curs = [...new Set(rows.map((r) => r.currency))], cur = curs.includes(f.cur) ? f.cur : curs[0] ?? "INR";
  const mine = useMemo(() => rows.filter((r) => r.currency === cur), [rows, cur]);
  const d = useMemo(() => drawing(mine, f.period), [mine, f.period]), whole = useMemo(() => drawing(mine), [mine]);
  const t = addUp(mine), stopped = all.filter((r) => !isOn(r)), on = all.some(isOn);
  // the server's own totals are of every running session in a currency: they are the strip's when exactly those are shown
  const c = over?.currencies.find((x) => x.currency === cur) ?? null, running = (over?.sessions ?? []).filter((s) => s.currency === cur).map((s) => s.id);
  const same = c && running.length > 0 && mine.filter((r) => r.capital != null).length === running.length && running.every((id) => mine.some((r) => r.id === id)) ? c : null;
  const drawn = useMemo(() => (whole && !whole.intraday ? daysOf(whole.at, whole.total, t.capital) : { worst: null, best: null, fall: null }), [whole, t.capital]);
  const boxes = useMemo(() => [...rows].sort((a, b) => (retOf(b) ?? -1e9) - (retOf(a) ?? -1e9)).map((r) => ({ r, line: boxOf(r), ret: retOf(r), hold: holdRet(r) })), [rows]);

  const act = async (what: "stop" | "delete", r: PaperRow) => {
    setAsk(null); if (busy) return; setBusy(true);
    try { await api(`/live/sessions/${r.id}${what === "stop" ? "/stop" : ""}`, { method: what === "stop" ? "POST" : "DELETE" }); await Promise.all([load(), figures()]); refreshMe(); } catch (e) { fail(e); } finally { setBusy(false); }
  };
  const clear = async () => { setAsk(null); try { await api("/live/sessions", { method: "DELETE" }); await load(); } catch (e) { fail(e); } };

  // a running session whose market is shut says so, as its page does (R90-011: "running" on a Saturday, nothing else)
  const shut = (r: PaperRow) => { const m = markets.find((x) => x.id === r.instrument.market) ?? optionsMarket(markets, r.instrument.exchange); return !!m && !marketState(m).open; };
  const p = (v: number | null | undefined, r: PaperRow) => (v ? price(v, r.currency) : "–");
  const open = rows.reduce((n, r) => (r.currency === cur ? n + Math.abs(r.open_value) : n), 0), label = dayLabel(c);
  const m = (v: number | null | undefined, r: PaperRow, dash = false) => (v == null || (dash && !v) ? "–" : <span className={upDown(v)}>{gainText(v, r.currency)}</span>);
  const num = (key: string, header: string, val: (r: PaperRow) => number | null | undefined, cell: Column<PaperRow>["cell"], more: Partial<Column<PaperRow>> = {}): Column<PaperRow> => ({ key, header, numeric: true, cell, csv: (r) => val(r) ?? null, sortValue: (r) => val(r) ?? null, ...more });
  const columns: Column<PaperRow>[] = [
    { key: "name", header: "Session", rowHeader: true, wrap: true, csv: (r) => r.name, sortValue: (r) => r.name, cell: (r) => (
      <><Link className="link" to={pathOf(r)}><b>{r.name}</b></Link>
        <span className="k-sub-line">{r.symbol} · started {fmtDateTime(r.started_at, { tz: tzOf(r.instrument), year: false, zone: true })}</span>
        <SurvBadges region={survRegion(r.instrument)} symbol={r.instrument.symbol} plain /><FoBadges region={survRegion(r.instrument)} symbol={foSymbol(r.instrument)} plain /></>) },
    { key: "state", header: "State", csv: (r) => (r.status === "running" ? (r.holding ? "holding" : "waiting") : r.status), sortValue: (r) => `${isOn(r) ? 0 : 1}${r.holding ? 0 : 1}`, cell: (r) => (
      <><span className={r.status === "running" && r.holding ? "k-up" : "k-muted"}>{r.status === "running" ? (r.holding ? "Holding" : "Waiting") : r.status === "paused" ? "Paused" : "Stopped"}</span>
        {r.status === "running" && shut(r) && <span className="k-sub-line" data-testid="sess-market-shut">Market closed</span>}
        {r.cap_hit && <><br /><Badge tone="warn">Loss cap hit today</Badge></>}</>) },
    num("entry", "Bought at", (r) => (r.qty ? r.entry : null), (r) => (r.qty ? <>{p(r.entry, r)}{r.side === "short" && <span className="k-sub-line">sold short</span>}</> : r.open ? `${r.open} open` : "–")),
    num("price", "Price now", (r) => r.price, (r) => p(r.price, r)),
    num("stop", "Stop", (r) => (r.qty ? r.stop : null), (r) => (r.qty ? p(r.stop, r) : "–")),
    num("target", "Target", (r) => (r.qty ? r.target : null), (r) => (r.qty ? p(r.target, r) : "–")),
    num("qty", "Quantity", (r) => r.qty || null, (r) => (r.qty ? qtyShort(r.qty, r.market) : "–")),
    num("open", "Open value", (r) => r.open_value, (r) => (r.open_value ? money(r.open_value, r.currency) : "–")),
    num("share", "Share of what is open", (r) => (r.currency === cur && open ? Math.abs(r.open_value) / open * 100 : null), (r) => (r.currency === cur && open ? `${Math.round(Math.abs(r.open_value) / open * 100)}%` : "–")),
    num("gain", "Open gain", (r) => (r.holding ? r.unrealised : null), (r) => m(r.holding ? r.unrealised : null, r)),
    num("today", label, (r) => r.today, (r) => m(r.today, r)),
    num("closed", "Closed", (r) => r.trades, (r) => r.trades),
    num("won", "Won", (r) => r.wins, (r) => (r.trades ? `${r.wins} of ${r.trades}` : "–")),
    num("charges", "Charges", (r) => r.charges, (r) => (r.charges == null ? "–" : money(r.charges, r.currency))),
    num("pnl", "Since the start", (r) => r.pnl, (r) => m(r.pnl, r), { up: true }),
    num("ret", "Return", retOf, (r) => { const x = retOf(r); return x == null ? "–" : <span className={upDown(x)}>{pct(x, 2)}</span>; }),
    num("vs", "Holding instead", holdRet, (r) => { const x = holdRet(r); return x == null ? "–" : <span className={upDown(x)}>{pct(x, 2)}</span>; }),
    { key: "kind", header: "Kind", cell: (r) => KIND[r.kind] ?? r.kind }, { key: "tf", header: "Candles", cell: (r) => (r.tf ? TF_NAME[r.tf] ?? r.tf : "–") },
    { key: "started", header: "Started", cell: (r) => day(r.started_at, r), sortValue: (r) => r.started_at }, { key: "stopped", header: "Stopped", cell: (r) => day(r.stopped_at, r), sortValue: (r) => r.stopped_at ?? "" }, { key: "why", header: "Why it stopped", wrap: true, cell: (r) => r.stop_reason ?? "–" },
    { key: "act", header: "", action: true, cell: (r) => (r.status === "running" ? <button type="button" className="btn quiet sm" aria-label={`Stop ${r.name}`} disabled={busy} onClick={() => setAsk({ what: "stop", row: r })}>Stop</button>
      : <button type="button" className="btn quiet sm" aria-label={`Delete ${r.name}`} disabled={busy} onClick={() => setAsk({ what: "delete", row: r })}>Delete</button>) },
  ];

  const plan = planLine(me), has = !!list?.length, bar = list ? has : hinted || (me?.live_running ?? 0) > 0, wait = list === null || (has && !read);
  const opts = (vals: (string | null | undefined)[], name: (v: string) => string, any: string) => [{ value: "", label: any }, ...[...new Set(vals.filter((v): v is string => !!v))].map((v) => ({ value: v, label: name(v) }))];
  const marketName = (v: string) => MARKET[v] ?? markets.find((x) => x.id === v)?.name ?? v, P = {
    show: [{ value: "", label: on ? "Running" : "All sessions" }, { value: "stopped", label: "Stopped" }, ...(on ? [{ value: "all", label: "All sessions" }] : [])],
    market: opts(all.map((r) => r.market), marketName, "All"), kind: opts(all.map((r) => r.kind), (v) => KIND[v] ?? v, "All"), tf: opts(all.map((r) => r.tf), (v) => TF_NAME[v] ?? v, "Any") };
  const off = (k: (typeof PAPER_FILTERS)[number]) => () => set({ [k]: "" }), clearAll = () => reset([...PAPER_FILTERS]), first = all.reduce((a, r) => (!a || r.started_at < a ? r.started_at : a), "").slice(0, 10);
  const chips = filterChips([{ label: "Show", value: f.show, options: P.show, onRemove: off("show") }, { label: "Find", value: f.q, onRemove: off("q") }, { label: "Market", value: f.market, options: P.market, onRemove: off("market") }, { label: "Kind", value: f.kind, options: P.kind, onRemove: off("kind") },
    { label: "Started", value: f.since, options: SINCE, onRemove: off("since") }, { label: "Position", value: f.pos, options: POSITION, onRemove: off("pos") }, { label: "Candles", value: f.tf, options: P.tf, onRemove: off("tf") }, { label: "Return", value: f.ret, options: RESULT, unit: "%", onRemove: off("ret") }]);
  const even = evenRows(boxes.length, 3), tracks = { "--t": even.tracks } as CSSProperties, spot = (i: number) => ({ "--s": even.span[i] }) as CSSProperties, nHeld = boxes.filter((b) => b.line?.hold).length;
  const clearButton = <button type="button" className="btn quiet sm" onClick={() => setAsk("clear")}>Clear stopped sessions</button>;
  /** one session in its box: its line against holding, what it holds and stops at, and its Stop */
  const box = ({ r, line: b, ret: x, hold: h }: (typeof boxes)[number], i: number) => {
    const own = b?.own ?? [], running = r.status === "running", state = running ? (r.holding ? "Holding" : "Waiting") : r.status === "paused" ? "Paused" : "Stopped", why = running ? "stop" : "delete";
    const now = p(r.price, r), since = r.holding && r.since ? ` since ${fmtDate(r.since, { tz: tz(r), year: false })}` : "";
    return (
      <li key={r.id} className="ps-one" style={spot(i)} data-session={r.id}>
        <BoxRow name={<Link className="k-title-link" to={pathOf(r)}>{r.name}</Link>} actions={<Tag tint={state === "Holding" ? "green" : state === "Paused" ? "orange" : "grey"}>{state}{since}</Tag>} below={<>
          <Link className="ps-pic" to={pathOf(r)} tabIndex={-1} aria-hidden="true">{/* the same way in as the name over it: said once */}<Pair b={{ own, against: b?.hold, base: b && !b.hold ? 0 : undefined, says: own.length < 2 ? "The line starts with the first closed candle." : `${r.name}: ${pct(x ?? 0, 1)}${h != null ? `, holding ${r.symbol} ${pct(h, 1)}` : ""}` }} /></Link>
          <p className="ps-ret"><b className={x == null || Math.abs(x) < 0.05 ? undefined : upDown(x)}>{x == null ? "–" : pct(x, 1)} {isOn(r) ? "so far" : "in all"}</b><span>{h != null ? `holding ${pct(h, 1)}` : r.kind === "group" || r.kind === "options" ? KIND[r.kind].toLowerCase() : ""}</span></p>
          <PairLines rows={!isOn(r) ? [["Made or lost", m(r.pnl, r)], ["Closed trades", r.trades ? `${r.trades}, ${r.wins} at a profit` : "none"], ["Why it stopped", r.stop_reason ?? "–"]]
            : [r.open && !r.qty ? ["Open now", several(r.open, "position")] : [`${r.side === "short" ? "Sold short" : "Bought"} at, now`, r.qty ? `${p(r.entry, r)}, ${now}` : now === "–" ? "none" : `none, ${now}`], ["Stop", r.qty && r.stop ? p(r.stop, r) : "none"], ["Open gain", r.holding ? m(r.unrealised, r) : <span className="k-muted">nothing open</span>]]} />
          <div className="ps-end"><span>{running && shut(r) && <span className="k-note" data-testid="sess-market-shut">Market closed</span>}{r.cap_hit && <Badge tone="warn">Loss cap hit today</Badge>}
            <SurvBadges region={survRegion(r.instrument)} symbol={r.instrument.symbol} plain /><FoBadges region={survRegion(r.instrument)} symbol={foSymbol(r.instrument)} plain /></span>
            <button type="button" className="btn outline sm" aria-label={`${running ? "Stop" : "Delete"} ${r.name}`} disabled={busy} onClick={() => setAsk({ what: why, row: r })}>{running ? "Stop" : "Delete"}</button></div></>}>
          {r.symbol}, {isOn(r) ? `since ${fmtDate(r.started_at, { tz: tz(r), year: false })}` : `stopped ${day(r.stopped_at, r)}`}</BoxRow>
      </li>);
  };

  return (
    <div className="k-page pp">
      <CalmHead eyebrow="Trade · Practise" title="Paper trading" lede={<>Your rules on live prices, with fake money.{plan && <span data-testid="paper-plan"> {plan}.</span>}</>} info={<>{HELP.paper} Each market runs in its own hours; crypto never closes.</>} infoLabel="About paper trading">
        {/* a second session starts from here: a notebook's rules or an options strategy built in the builder (owner, 28 Oct) */}
        {bar && <NewSessionButtons />}
      </CalmHead>
      {bar && <FilterBar onReset={clearAll} chips={chips} moreSet={[f.pos, f.tf, f.ret].filter(Boolean).length} more={[
        { name: "What it is doing", children: <><Pick label="Position" value={f.pos} fallback="" onChange={(x) => set({ pos: x })} options={POSITION} /><Pick label="Candles" value={f.tf} fallback="" onChange={(x) => set({ tf: x })} options={P.tf} /></> },
        { name: "What it has made", children: <Pick label="Return" value={f.ret} fallback="" onChange={(x) => set({ ret: x })} options={RESULT} custom={{ kind: "range", unit: "%", ...holdsOf(all.map(retOf)) }} testId="paper-return" /> }]}>
        <FindBox label="Find a session" value={f.q} onChange={(q) => set({ q })} />
        <Pick label="Show" value={f.show} fallback="" onChange={(x) => set({ show: x })} options={P.show} />
        <Pick label="Market" value={f.market} fallback="" onChange={(x) => set({ market: x })} options={P.market} />
        <Pick label="Kind" value={f.kind} fallback="" onChange={(x) => set({ kind: x })} options={P.kind} />
        <Pick label="Started" value={f.since} fallback="" onChange={(x) => set({ since: x })} options={SINCE} custom={{ kind: "dates", min: first || undefined, max: today }} />
      </FilterBar>}

      {wait ? <Box label="Opening your sessions"><PictureWait high={phone ? 620 : 470} label="Opening your sessions" /></Box>
        : failed ? <ErrorState title="Your sessions couldn't be read" action={{ label: "Try again", onClick: () => { void load(); } }}>Nothing was changed.</ErrorState>
        : !has ? (
          <EmptyState title="No paper trades yet" action={{ label: "Go to your notebooks", to: "/notebooks" }} also={{ label: "Build an options strategy", to: "/options" }}>
            A notebook is one trading idea written as rules: when to buy, when to sell. Open one and choose Paper trade, and its rules run on live prices with fake money. An options strategy can be paper traded too (same-day only).
          </EmptyState>)
        : !rows.length ? <Card><EmptyState title="No session matches these filters" action={{ label: "Clear filters", onClick: clearAll }}>Try another market or kind, or show the stopped ones.</EmptyState></Card>
        : (
          <>
          <Box label="All sessions together" testId="paper-picture">
            <div className="pp-top">
              <PaperSide title={mine.length === 1 ? mine[0].name : `${several(mine.length, on && !f.show ? "running session" : "session")} together${curs.length > 1 ? `, in ${cur === "INR" ? "rupees" : cur === "USD" ? "dollars" : cur}` : ""}`} t={t} cur={cur}>
                {curs.length > 1 && <ViewControls label="Which money"><Pick label="Money" value={cur} fallback={curs[0]} onChange={(x) => set({ cur: x === curs[0] ? "" : x })} options={curs.map((x) => ({ value: x, label: x === "INR" ? "Rupees" : x === "USD" ? "Dollars" : x }))} /></ViewControls>}
              </PaperSide>
              <div className="pp-main">
                <div className="viz-headline"><h3>{f.draw === "each" ? "Return of each session" : mine.length > 1 ? "Value of all sessions" : "Value of the session"}</h3>
                  <ViewControls>
                    <Pick label="Draw" value={f.draw} fallback="" onChange={(x) => set({ draw: x })} options={DRAW} />
                    <Pick label="Period" value={f.period} fallback="" onChange={(x) => set({ period: x })} options={PERIOD} custom={{ kind: "dates", min: whole?.intraday ? undefined : whole?.at[0], max: whole?.intraday ? undefined : whole?.at[whole.at.length - 1] }} />
                    <Pick label="Compare" value={f.vs} fallback="" onChange={(x) => set({ vs: x })} options={VERSUS} disabled={f.draw === "each"} />
                  </ViewControls></div>
                {d ? <PaperLines d={d} rows={mine} each={f.draw === "each"} vs={f.vs} cur={cur} base={t.capital} name="All sessions" />
                  : <p className="k-note pp-none">{over ? "The line starts with the first closed candle." : "The figures couldn't be read just now. They are asked for again in half a minute."}</p>}
                {d && f.vs === "hold" && f.draw !== "each" && <p className="k-note">{!d.held ? "There is no share to hold for these sessions, or no close of their first day: the line is set against the money they started with."
                  : d.unheld ? `${several(d.unheld, "session")} with no one share to hold ${d.unheld === 1 ? "stands" : "stand"} at the money ${d.unheld === 1 ? "it" : "they"} started with in the grey line.` : "The grey line is the same money in each session's share from its first day."}</p>}
              </div>
            </div>
            <FigureTiles label={`Totals in ${cur}`} tiles={paperFigures(same, t, cur, drawn, label)} />
          </Box>
          <Box title={nHeld ? "Each session against simply holding" : "Each session"} label="Your sessions" testId="behind-sessions" note={chips.length ? `${rows.length} with these filters` : on ? `${rows.length} running` : rows.length} tools={<>
            <Seg label="How the sessions are shown" value={f.look} onChange={(x: string) => set({ look: x })} options={LOOK} />
            {f.look === "table" && <ColumnPick all={columns} value={f.cols} extra={EXTRA} onChange={(x) => set({ cols: x })} />}
            <CsvButton name="paper sessions" label="Paper sessions" columns={columns.filter((x) => !x.action)} rows={rows} text="CSV" />
            {stopped.length > 0 && (f.show || !on) && clearButton}</>}>
            {f.look === "table" ? <DataTable stack label="Your sessions" rows={rows} rowKey={(r) => r.id} columns={shownColumns(columns, f.cols, EXTRA)} rowAttrs={(r) => ({ "data-session": r.id })} />
              : <ul className="ps-list" aria-label="Each session against holding its share" data-testid="paper-boxes" style={tracks}>{boxes.map(box)}</ul>}
            {f.look !== "table" && nHeld > 0 && <ul className="viz-keys"><li><i className="s1" />The session</li><li><i className="pp-grey" />Holding the share</li></ul>}
          </Box>
          </>)}

      {!wait && !failed && has && <TradeBoxes page="paper" label="More about paper trading" rows={[
        on && !f.show && stopped.length > 0 && { id: "stopped", icon: "list", tint: "grey", name: "Stopped sessions", count: stopped.length, what: "Open one for its chart, orders and closed trades", body: () => (
          <BehindPart label="Stopped sessions" tools={<>{clearButton}<button type="button" className="btn quiet sm" onClick={() => set({ show: "stopped" })}>Show them in the picture</button></>}>
            <DataTable stack label="Stopped sessions" rows={stopped} rowKey={(r) => r.id} columns={columns.filter((x) => ["name", "pnl", "ret", "closed", "stopped", "why", "act"].includes(x.key))} rowAttrs={(r) => ({ "data-stopped": r.id })} />
          </BehindPart>) },
        { id: "made", icon: "news", tint: "purple", name: "How these figures are made", what: "What is added up, and what holding means", body: () => (
          <HowMade><p className="k-note">{HELP.paper}</p>
            <p className="k-note">Sessions are added up per currency: rupees and dollars are never mixed. The line has each day's closing value; a session counts at the money it started with before it began, and at its last value once it was stopped. Open value is what the open positions are worth now at the latest prices; a sold option or a short position counts as minus, what buying it back would cost. The worst day and the worst fall are for all of them together, which is what you'd feel if this were one account.</p>
            <p className="k-note">Holding is the same money put into the session's own share at the close of the day it started. A group, an options structure and a share with no close of that day have no such line. Charges are brokerage, taxes and fees; slippage is in the prices the orders filled at.</p></HowMade>) }]} />}

      {ask === "clear" && (
        <ConfirmDialog title={`Delete ${stopped.length} stopped session${stopped.length === 1 ? "" : "s"}?`} confirmLabel="Delete stopped sessions" onConfirm={clear} onClose={() => setAsk(null)}>
          Their orders go with them. Running ones stay. This can't be undone.
        </ConfirmDialog>)}
      {ask && ask !== "clear" && ask.what === "stop" && <ConfirmDialog title={`Stop "${ask.row.name}"?`} confirmLabel="Stop session" onConfirm={() => act("stop", ask.row)} onClose={() => setAsk(null)}>{ask.row.kind === "options" ? OPTIONS_STOP_DIALOG : STOP_DIALOG}</ConfirmDialog>}
      {ask && ask !== "clear" && ask.what === "delete" && <ConfirmDialog title={`Delete "${ask.row.name}"?`} confirmLabel="Delete session" onConfirm={() => act("delete", ask.row)} onClose={() => setAsk(null)}>Its orders go with it. This can't be undone.</ConfirmDialog>}
    </div>
  );
}

/** Start another session from the paper trading page: a notebook's rules, or an options strategy from the builder. */
function NewSessionButtons() {
  return (
    <>
      <PopButton filled label="New session" text="New session" icon={<Plus size={16} />} testId="new-session">
        <p className="k-note">A session runs a notebook's rules on live prices. Open the notebook and choose Paper trade.</p>
        <Link className="btn sm" to="/notebooks">Paper trade a notebook</Link>
      </PopButton>
      <Link className="btn quiet" to="/options">Build an options strategy</Link>
    </>
  );
}
