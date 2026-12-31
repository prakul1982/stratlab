import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api, ApiError, CFG } from "../../lib/api";
import { useApp } from "../../lib/app";
import { money, pct, price, fmtDateTime, tzOf } from "../../lib/format";
import type { Instrument } from "../../lib/types";
import { InstrumentSearch } from "../../components/InstrumentSearch";
import { useViewState } from "../../lib/viewState";
import { STATUS_NAME } from "../../components/ui";
import { capitalField, stoppable, testQty, testSignalId, upDown } from "../../lib/tradeUi";
import { Badge, Card, CheckField, ConfirmDialog, CsvButton, DataTable, ErrorState, Field, FormActions, FormGrid, Notice, PageHeader, Seg, Select, Skeleton, Spark, type Column } from "../../components/kit";
import { Box, BoxRow, FactBoxes, FigureTiles, IconSquare, KeptBox, Rows, Tag, type IconName, type Tint } from "../../components/kit/blocks";
import { OpenRow, PairLines, StepNo } from "../../components/trade/PickBoxes";
import { TradeBoxes } from "../../components/trade/TradeBoxes";
import { BehindPart, CalmHead } from "../../components/viz";
import { SAMPLE_NAME, SAMPLE_START, sampleSession, type SampleRow } from "../../lib/forwardTest";
import { LockedPreview } from "../../components/LockedPreview";
import { INDIA_FEED, offlineLine } from "../../lib/dataBack";
import "./trade.css";
import { SessionPicture, usePaperFacts, type PaperSessions } from "../../components/paper/SessionPicture";
import "./paper.css";
import "./signals.css";

/* /trade/signals: forward-test outside signals (Trade, Pro). A secret webhook URL for TradingView or Chartink alerts;
 * each signal moves one of the user's own paper sessions, filled at StratLab's live price (not the alert's) with the
 * usual charges. Every signal is logged with its arrival time and what happened to it, and after 30 closed trades the
 * verdict's luck checks run on the forward test. Paper only: no real orders. Facts, not advice.
 * The overhaul (30 Dec): what it does in three pictures, three numbered steps, the sessions (a marked sample until there is one), and the message's format in a box. */

type Hook = { created: string; hint: string; last_used: string | null } | null;
type Row = { id: string; name: string; symbol: string; status: string; started_at: string; stopped_at: string | null; market?: string | null; tz?: string | null };
type Miss = { at: string; status: string; reason: string; action?: string; session?: string };
type Overview = {
  allowed: boolean; plan: string; hook: Hook; sessions: Row[]; misses: Miss[]; format: Record<string, unknown>;
  limits: { per_minute: number; per_day: number; bytes: number; late_s: number; stale_s: number }; verdict_after: number;
};
type Sig = { at: string; action: string; qty?: number | null; status: string; reason?: string | null; px?: number; alert_px?: number | null;
  delay_s?: number; id?: string | null; note?: string | null; pnl?: number | null };
type Check = { id: string; title: string; status: string; detail: string };
type Snap = {
  id: string; name: string; status: string; stop_reason?: string; instrument: Instrument & { signal?: boolean }; started_at: string;
  settings: { capital: number; allow_short: boolean; leverage: number; slippage: number; brokerage: number; product: string };
  last_price: number | null; market_open: boolean; signals: Sig[];
  trade_list: { entry_t: string | null; exit_t: string; entry: number; exit: number; qty: number; pnl: number; costs: number; side: string; why?: string; ret?: number }[];
  account: { capital: number; equity: number; cash: number; qty: number; entry: number | null; side: string; unrealised: number; realised: number; trades: number; wins: number };
  costs: { label: string; amount: number }[]; equity_curve?: { t: string; eq: number }[];
  verdict: { ready: boolean; trades: number; need: number; headline?: string; summary?: string; checks?: Check[] };
  format: Record<string, unknown>;
};

const STATUS: Record<string, string> = { filled: "Filled", late: "Filled late", rejected: "Refused", duplicate: "Repeat", ignored: "Nothing to do" };
/** When a signal or hook event happened: the reader's own time, labelled with its zone. */
const at = (iso: string) => fmtDateTime(iso, { year: false, seconds: true, zone: true });
const signed = (v: number, cur: string) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${money(Math.abs(v), cur, 2)}`;
const curOf = (i: Instrument) => i.currency || "INR";

const statusTone = (s: string) => (s === "running" ? "ok" : s === "paused" ? "warn" : "plain") as "ok" | "warn" | "plain";

const KEY = "Paste it into a TradingView alert's Webhook URL (or a Chartink alert's webhook). Anyone who has it can move your signal sessions' paper positions, so keep it private. It's stored only as a fingerprint, so it can be shown once only.";

/** Step 2: the reader's private address, made after a yes and shown once. */
function AddressStep({ ov, reload, open, show }: { ov: Overview; reload: () => void; open: boolean; /** opens this step, or shuts it */ show: (on: boolean) => void }) {
  const { fail, notify } = useApp();
  const [fresh, setFresh] = useState<string | null>(null);
  const [ask, setAsk] = useState<"first" | "new" | "off" | null>(null);
  const make = async () => {
    setAsk(null);
    try {
      const r = await api<{ path: string }>("/trade/signals/hook", { method: "POST" });
      setFresh(CFG.API_BASE + r.path); show(true); reload();
      if (!ov.hook) notify("Your address is on.", { label: "Turn it off", run: () => void off() });
    } catch (e) { fail(e); }
  };
  const off = async () => {
    setAsk(null);
    try { await api("/trade/signals/hook", { method: "DELETE" }); setFresh(null); reload(); notify("The address is off."); } catch (e) { fail(e); }
  };
  const copy = () => { if (fresh) navigator.clipboard?.writeText(fresh).then(() => notify("Copied."), () => {}); };
  return (<>
    <OpenRow testId="sg-step-2" open={open} onOpen={() => show(!open)} lead={<StepNo n={2} now={open} done={!!ov.hook} />} name="Copy your address"
      actions={<button type="button" className="btn outline sm" onClick={() => setAsk(ov.hook || fresh ? "new" : "first")}>{ov.hook || fresh ? "Make a new one" : "Make my address"}</button>}
      detail={() => (
        <div className="k-stack k-tight" role="region" aria-label="Your webhook address">
          {fresh && <>
            <div className="k-row">
              <input className="k-input k-grow" readOnly value={fresh} aria-label="Webhook URL" onFocus={(e) => e.currentTarget.select()} />
              <button type="button" className="btn sm" onClick={copy}>Copy</button>
            </div>
            <p className="k-note" role="status">Copy it now: it isn't shown again. Make a new one any time.</p></>}
          <p className="k-note">{KEY}</p>
          <p className="k-note">At most {ov.limits.per_minute} signals a minute and {ov.limits.per_day.toLocaleString("en-IN")} a day, each up to {ov.limits.bytes.toLocaleString("en-IN")} bytes.</p>
          {(ov.hook || fresh) && <div className="k-row"><button type="button" className="btn sm quiet danger" onClick={() => setAsk("off")}>Turn off</button></div>}
        </div>)}>
      {ov.hook ? <span data-testid="sg-hook">One starting <code>…/hooks/signal/{ov.hook.hint}</code> is on, made {at(ov.hook.created)}. {ov.hook.last_used ? `Last signal ${at(ov.hook.last_used)}.` : "No signal yet."}</span> : "Your private link, where the alerts are sent. None made yet."}
    </OpenRow>
    {ask === "first" && <ConfirmDialog title="Make your address?" confirmLabel="Make my address" onConfirm={make} onClose={() => setAsk(null)} danger={false}>Anyone who has it can move your signal sessions' paper positions. It is shown once only, and can be turned off at any time.</ConfirmDialog>}
    {ask === "new" && <ConfirmDialog title="Make a new address?" confirmLabel="Make a new address" onConfirm={make} onClose={() => setAsk(null)}>The old one stops working at once, so alerts using it must be updated.</ConfirmDialog>}
    {ask === "off" && <ConfirmDialog title="Turn the address off?" confirmLabel="Turn it off" onConfirm={off} onClose={() => setAsk(null)}>Every signal sent to it is refused from now on.</ConfirmDialog>}
  </>);
}

function NewSession({ onStarted }: { onStarted: (id: string) => void }) {
  const { markets, fail, me } = useApp();
  // every market that has data, offline ones too (named so): India went missing from the list on a weekend while the
  // notes below spoke of F&O lots (DA-039); an offline one says when its data is back instead of searching
  const live = markets.filter((m) => (m.status === "live" || m.status === "offline") && m.id !== "CSV");
  const [mid, setMid] = useState("IN");
  const market = live.find((m) => m.id === mid) ?? live[0];
  const offline = market?.status === "offline";
  const [inst, setInst] = useState<Instrument | null>(null);
  const [name, setName] = useState("");
  const [capital, setCapital] = useState("");
  const [short, setShort] = useState(false);
  const [busy, setBusy] = useState(false);
  // the instrument's own currency, the market's until one is picked: never rupees on a US or crypto session
  const cap = capitalField(inst?.currency || market?.currency);
  const start = async () => {
    if (!inst) return;
    setBusy(true);
    try {
      const cap = Number(capital.replace(/,/g, ""));
      const r = await api<Snap>("/trade/signals/sessions", { method: "POST", body: { instrument: inst.id, name, allow_short: short, ...(capital.trim() && cap > 0 ? { capital: cap } : {}) } });
      onStarted(r.id);
    } catch (e) { fail(e); } finally { setBusy(false); }
  };
  return (
    <form className="sg-new" aria-label="New signal session" onSubmit={(e) => { e.preventDefault(); void start(); }}>
      <div className="sg-new-row">
        {live.length > 1 && <Field label="Market">{(id) => <Select id={id} value={market?.id ?? ""} onChange={(v) => { setMid(v); setInst(null); }} options={live.map((m) => ({ value: m.id, label: `${m.name}${m.status === "offline" ? " (offline)" : ""}` }))} />}</Field>}
        <div className="k-field sg-new-what"><span className="sg-new-label">Stock, index or F&amp;O</span>
          {inst ? (
            <div className="k-row sg-new-inst"><Badge tone="ok">{inst.symbol}</Badge><button type="button" className="btn quiet sm" onClick={() => setInst(null)}>Pick another</button></div>
          ) : market && offline ? (
            <Notice tone="warn">{INDIA_FEED.has(market.id) ? offlineLine(market.name, me?.data_note) : `Market data for ${market.name} is offline right now. Try again later.`}</Notice>
          ) : market ? <InstrumentSearch market={market} compact onPick={setInst} /> : <p className="k-small k-muted">Market data is offline right now.</p>}</div>
        <Field label="Name" value={name} maxLength={60} onChange={(e) => setName(e.target.value)} placeholder="My breakout alert" />
        <Field label="Pretend money" inputMode="decimal" value={capital} onChange={(e) => setCapital(e.target.value)} placeholder={cap.placeholder} unit={cap.unit} />
      </div>
      <div className="sg-new-go">
        <p className="k-note">Each session counts toward your plan's paper sessions. For F&amp;O and Indian commodity or currency futures, a signal's qty counts lots.</p>
        <CheckField label="Allow short positions" checked={short} onChange={setShort} />
        <button type="submit" className="btn" disabled={!inst || busy} title={inst ? undefined : "Pick a stock, index or future first"}>{busy ? "Starting…" : "Start session"}</button>
      </div>
    </form>
  );
}

/** Step 3, for each of the two services: where the address goes and what the alert says. */
function HowTo({ format, app }: { format: Record<string, unknown>; app: string }) {
  const step = (icon: IconName, tint: Tint, name: string, text: ReactNode) => ({ icon, tint, name, text });
  return app === "chartink" ? (
    <section className="k-stack k-tight" aria-label="Connect a Chartink alert">
      <FactBoxes label="Connect a Chartink alert" facts={[
        step("link", "blue", "The webhook box", <>Put your address in the alert's webhook, with <code>?session=your session's id&amp;action=buy&amp;qty=1</code> at its end.</>),
        step("mail", "teal", "The message", "Chartink sends its own message, so there is none to write; the signal counts when the scan names the session's stock."),
        step("list", "green", "After it fires", "The signal shows in the session's log with its fill.")]} />
    </section>
  ) : (
    <section className="k-stack sg-how" aria-label="Connect a TradingView alert">
      <FactBoxes label="Connect a TradingView alert" facts={[
        step("bell", "orange", "Make the alert", "In TradingView, create an alert on the chart of what your session follows."),
        step("link", "blue", "The Webhook URL box", "Under Notifications, tick Webhook URL and paste your address."),
        step("mail", "teal", "The Message box", <>Put the message below in it, with your session's id, and <code>buy</code>, <code>sell</code> or <code>exit</code> as the action.</>),
        step("list", "green", "After it fires", "The signal shows in the session's log with its fill.")]} />
      <pre className="sg-code" aria-label="The alert's message"><code>{JSON.stringify(format, null, 2)}</code></pre>
    </section>
  );
}

/** The three steps, one open at a time: the first until there is a session, then the address until there is one. */
function SetUp({ ov, reload, onStarted }: { ov: Overview; reload: () => void; onStarted: (id: string) => void }) {
  const [step, setStep] = useState(() => (!ov.sessions.length ? 1 : ov.hook ? 0 : 2)), { view: { app }, set } = useViewState("signals", { app: "tradingview" }, { app: ["tradingview", "chartink"] });
  const flip = (n: number) => setStep(step === n ? 0 : n);
  return (
    <KeptBox id="setup" testId="sg-setup" name="Set it up" note="three steps, a few minutes">
      <Rows label="The three steps">
        <OpenRow testId="sg-step-1" open={step === 1} onOpen={() => flip(1)} lead={<StepNo n={1} now={step === 1} done={ov.sessions.length > 0} />} name="Pick what to test" detail={() => <NewSession onStarted={onStarted} />}>One session for each stock, index or future</OpenRow>
        <AddressStep ov={ov} reload={reload} open={step === 2} show={(on) => setStep(on ? 2 : 0)} />
        <OpenRow testId="sg-step-3" open={step === 3} onOpen={() => flip(3)} lead={<StepNo n={3} now={step === 3} done={!!ov.hook?.last_used} />} name="Paste it in your alert"
          actions={<Seg label="Where your alert is" value={app} onChange={(x) => { set({ app: x }); setStep(3); }} options={[{ value: "tradingview", label: "TradingView" }, { value: "chartink", label: "Chartink" }]} />} detail={() => <HowTo format={ov.format} app={app} />}>
          TradingView: under Notifications, tick Webhook URL. Chartink: the alert's webhook box</OpenRow>
      </Rows>
    </KeptBox>);
}

const Line = () => (
  <Box label="What a forward test does" testId="sg-line">
    <ol className="sg-line">
      {([["bell", "orange", "Your alert fires", "in TradingView or Chartink"], ["wallet", "blue", "We act, with pretend money", "at the live price, with charges"], ["pulse", "green", "You see the result", "every trade, every rupee"]] as [IconName, Tint, string, string][]).map(([icon, tint, b, em]) => (
        <li key={b}><IconSquare icon={icon} tint={tint} size={56} /><b>{b}</b><em>{em}</em></li>))}
    </ol>
  </Box>);

const SAMPLE_COLS: Column<SampleRow>[] = [
  { key: "a", header: "Alert", rowHeader: true, cell: (r) => `${r.side === "in" ? `Bought ${r.qty}` : "Closed"}, ${r.at}` },
  { key: "p", header: "Our price", numeric: true, line: true, cell: (r) => price(r.price, "INR") },
  { key: "c", header: "Charges", numeric: true, line: true, cell: (r) => money(r.charges, "INR", 0) },
  { key: "r", header: "Result", numeric: true, brief: true, cell: (r) => (r.result == null ? "closed" : <span className={upDown(r.result)}>{signed0(r.result)}</span>) }];
const signed0 = (v: number) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${money(Math.abs(v), "INR", 0)}`;
/** What a session looks like, until the reader has one: made-up alerts, said to be so. */
function SampleOne() {
  const x = sampleSession();
  return (
    <KeptBox id="sample" testId="sg-sample" name="Your sessions" note="a sample, until you start your own" tools={<Tag>Sample</Tag>}>
      <div className="sg-sample">
        <BoxRow name={SAMPLE_NAME} below={<><p className={`sg-made ${upDown(x.made)}`}>{signed0(x.made)}</p><Spark values={x.curve} tone={x.made < 0 ? "down" : "up"} area height={64} label="The sample's value after each trade" />
          <PairLines rows={[["Started with", money(SAMPLE_START, "INR", 0)], ["Made money", `${x.won} of ${x.trades}`], ["Worst fall", <span className="k-down">−{x.fall.toFixed(1)}%</span>]]} /></>}>{x.rows.length} alerts since {x.rows[0].at.slice(0, -6)}</BoxRow>
        <DataTable stack tap sort={false} label="The sample's alerts" columns={SAMPLE_COLS} rows={[...x.rows].reverse()} rowKey={(r) => r.at} />
      </div>
      <p className="k-note">Made-up alerts, to show the page. The six add up as a real session's do.</p>
    </KeptBox>);
}

/** What each field of the alert's message means, in boxes. */
function Format({ format, ov }: { format: Record<string, unknown>; ov?: Overview }) {
  return (
    <div className="k-stack">
      <pre className="sg-code"><code>{JSON.stringify(format, null, 2)}</code></pre>
      <FactBoxes label="What each field means" facts={[
        { icon: "bolt", tint: "orange", name: "action", text: <><code>buy</code>, <code>sell</code> or <code>exit</code> (closes the whole position, with no <code>qty</code>).</> },
        { icon: "tag", tint: "blue", name: "symbol", text: "If sent, it must match the session's: a guard against pasting the address into the wrong alert." },
        { icon: "key", tint: "teal", name: "id, price and time", text: <><code>id</code> stops a repeated alert from filling twice; <code>price</code> and <code>time</code> are kept to compare with StratLab's fill and arrival time.</> },
        { icon: "clock", tint: "green", name: "When it fills", text: <>At StratLab's live price when the signal arrives, in market hours only. {ov ? `A signal more than ${ov.limits.late_s} seconds after its own time is marked late; over ${ov.limits.stale_s / 60} minutes it's refused.` : ""}</> },
        { icon: "shield", tint: "red", name: "Anything else", text: "Any other field, or anything that isn't plain JSON, refuses the whole signal. Nothing in a signal is ever run." },
        ov ? { icon: "scale", tint: "gold", name: "How many", text: `At most ${ov.limits.per_minute} signals a minute and ${ov.limits.per_day.toLocaleString("en-IN")} a day, each up to ${ov.limits.bytes.toLocaleString("en-IN")} bytes.` } : null]} />
    </div>
  );
}
const LIMITS = (ov: Overview | null) => (ov ? `The message format, what each field means, and the limits: ${ov.limits.per_minute} a minute, ${ov.limits.per_day.toLocaleString("en-IN")} a day` : "The message format and what each field means");

function SignalLog({ rows, cur }: { rows: Sig[]; cur: string }) {
  const cols: Column<Sig>[] = [
    { key: "at", header: "Arrived", rowHeader: true, cell: (s) => <>{at(s.at)}{s.delay_s != null && <span className="k-sub-line">{Math.round(s.delay_s)} s after the alert</span>}</> },
    { key: "sig", header: "Signal", wrap: true, brief: true, cell: (s) => <><code>{s.action}</code>{s.qty != null && ` ${s.qty}`}{s.note && <span className="k-sub-line">{s.note}</span>}</> },
    { key: "what", header: "What happened", wrap: true, line: true, cell: (s) => <>{STATUS[s.status] ?? s.status}{s.reason && <span className="k-sub-line">{s.reason}</span>}</> },
    { key: "fill", header: "Fill", numeric: true, line: true, cell: (s) => (s.px != null ? price(s.px, cur) : "–") },
    { key: "alert", header: "Alert's price", numeric: true, cell: (s) => (s.alert_px != null ? price(s.alert_px, cur) : "–") },
  ];
  if (!rows.length) return <p className="k-small k-muted">No signals yet. Send a test one, or fire your alert.</p>;
  return <DataTable sort={false} label="Signal log" stack tap columns={cols} rows={rows.slice().reverse()} rowKey={(s) => String(rows.indexOf(s))} rowAttrs={(s) => ({ "data-status": s.status })} />;
}

/** The reader's sessions as rows, each with what it has made. */
const SessionRows = ({ list, facts, sid, label }: { list: Row[]; facts: PaperSessions; sid?: string; label: string }) => (
  <Rows label={label}>{list.map((r) => { const f = facts.rows?.find((x) => x.id === r.id), made = f?.pnl ?? null; return (
    <BoxRow key={r.id} testId="sg-session" icon="pulse" tint={r.status === "running" ? "green" : "grey"} name={r.name} to={`/trade/signals/${r.id}`} on={r.id === sid} tags={<Tag tint={r.status === "running" ? "green" : r.status === "paused" ? "orange" : "grey"}>{STATUS_NAME?.[r.status as keyof typeof STATUS_NAME] ?? r.status}</Tag>}
      value={made == null ? undefined : signed(made, f!.currency)} tone={made ? (made > 0 ? "up" : "down") : undefined} under={f && f.trades > 0 ? `${f.wins} of ${f.trades} trades made money` : f ? "no closed trade yet" : undefined}>
      {`${r.symbol}${r.started_at ? ` · started ${fmtDateTime(r.started_at, { tz: tzOf({ market: r.market ?? undefined, tz: r.tz ?? undefined }), year: false, zone: true })}` : ""}`}</BoxRow>); })}</Rows>);

function SessionView({ sid, onGone, others }: { sid: string; onGone: () => void; /** the reader's other sessions, in a box at the foot */ others: Row[] }) {
  const { fail, notify, refreshMe } = useApp();
  const [snap, setSnap] = useState<Snap | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const facts = usePaperFacts();
  const [qty, setQty] = useState("1");
  const [qtyNote, setQtyNote] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const inFlight = useRef(false);    // a second click before the buttons are drawn disabled is dropped too
  const [ask, setAsk] = useState<"stop" | "delete" | null>(null);
  // the parent's "gone" handler changes on every render of the page (a toast, a reload): held in a ref, so the polling
  // below doesn't start over, and the snapshot isn't blanked, each time it does
  const gone = useRef(onGone);
  gone.current = onGone;
  const told = useRef(false);        // a failing poll is said once, not every 5 seconds
  const load = useCallback(() => api<Snap>(`/trade/signals/sessions/${sid}`).then((x) => { setSnap(x); setProblem(null); told.current = false; }).catch((e) => {
    // only a session that isn't there any more leaves the page; any other error keeps what is shown and tries again
    if (e instanceof ApiError && e.status === 404) { fail(e); gone.current(); return; }
    setProblem((e as Error)?.message || "The session couldn't be read.");
    if (!told.current) { told.current = true; fail(e); }
  }), [sid, fail]);
  useEffect(() => {
    load();
    const t = window.setInterval(() => { if (!document.hidden) load(); }, 5000);
    return () => window.clearInterval(t);
  }, [load]);
  if (!snap && problem) return <Card><ErrorState title="The session couldn't be opened" action={{ label: "Try again", onClick: () => { void load(); } }}>{problem}</ErrorState></Card>;
  if (!snap) return <Card><Skeleton label="Opening the session" /></Card>;
  const cur = curOf(snap.instrument);
  const a = snap.account;
  const running = snap.status === "running";
  const test = async (action: string) => {
    if (inFlight.current) return;
    let body: Record<string, unknown> = { action, id: testSignalId() };
    if (action !== "exit") {
      const q = testQty(qty);
      if ("error" in q) { setQtyNote(q.error); return; }
      body = { ...body, qty: q.qty };
    }
    setQtyNote(null);
    inFlight.current = true;
    setSending(true);
    try {
      await api(`/trade/signals/sessions/${sid}/test`, { method: "POST", body });
      await load();
    } catch (e) { fail(e); await load(); } finally { inFlight.current = false; setSending(false); }
  };
  const stop = async () => {
    setAsk(null);
    try { await api(`/live/sessions/${sid}/stop`, { method: "POST" }); refreshMe(); await load(); notify("Stopped. It can be deleted now."); } catch (e) { fail(e); }
  };
  const remove = async () => {
    setAsk(null);
    try { await api(`/live/sessions/${sid}`, { method: "DELETE" }); gone.current(); } catch (e) { fail(e); }
  };
  const v = snap.verdict;
  type Tr = Snap["trade_list"][number];
  const tradeCols: Column<Tr>[] = [
    { key: "closed", header: "Closed", rowHeader: true, cell: (t) => at(t.exit_t) },
    { key: "opened", header: "Opened", line: true, sortValue: (t) => t.entry_t, cell: (t) => (t.entry_t ? at(t.entry_t) : "–") },
    { key: "side", header: "Side", line: true, cell: (t) => (t.side === "short" ? "Short" : "Long") },
    { key: "qty", header: "Qty", numeric: true, cell: (t) => t.qty.toLocaleString("en-IN", { maximumFractionDigits: 6 }) },
    { key: "px", header: "Entry → exit", numeric: true, line: true, cell: (t) => `${price(t.entry, cur)} → ${price(t.exit, cur)}` },
    { key: "ch", header: "Charges", numeric: true, cell: (t) => money(t.costs, cur, 2) },
    { key: "net", header: "Made or lost", numeric: true, brief: true, cell: (t) => <span className={upDown(t.pnl)}>{signed(t.pnl, cur)}{t.ret != null && <span className="k-sub-line">{pct(t.ret, 2)}</span>}</span> },
  ];
  const charges = snap.costs.reduce((s, c) => s + c.amount, 0);
  const made = a.equity - a.capital, tone = (x: number) => (x > 0 ? "up" as const : x < 0 ? "down" as const : undefined), status = STATUS_NAME?.[snap.status as keyof typeof STATUS_NAME] ?? snap.status;
  const trades = snap.trade_list.slice().reverse();
  return (
    <>
      <CalmHead eyebrow="Trade · Practise" title={snap.name} label="Forward test" lede={`${snap.instrument.symbol}, ${running ? (snap.market_open ? "market open" : "market closed") : snap.status}. Pretend money, live prices.`}>
        {/* a paused session (saved as running, not attached anywhere right now) is stopped like a running one, then deleted */}
        {stoppable(snap.status)
          ? <div className="k-row"><Badge tone={statusTone(snap.status)}>{status}</Badge><button type="button" className="btn danger sm" onClick={() => setAsk("stop")}>Stop session</button></div>
          : <div className="k-row"><Badge tone={statusTone(snap.status)}>{status}</Badge><button type="button" className="btn danger sm" onClick={() => setAsk("delete")}>Delete</button></div>}
      </CalmHead>
      {!running && snap.stop_reason && <Notice>Stopped: {snap.stop_reason}</Notice>}
      {snap.status === "paused" && <Notice tone="warn" role="status">Paused: the session is saved as running, but nothing is running it right now, so signals sent to it are refused. Stop it to delete it.</Notice>}
      {problem && <Notice tone="warn" role="status">{problem} Showing the last figures read; trying again.</Notice>}
      <FigureTiles label="Paper account" testId="sg-account" cols={6} tiles={[
        { label: "Paper account", value: <span data-testid="sg-equity">{money(a.equity, cur, 2)}</span>, note: `${money(a.cash, cur, 0)} of it in cash, started with ${money(a.capital, cur, 0)}` },
        { label: "Made so far", value: signed(made, cur), tone: tone(made), note: `${pct((a.equity / a.capital - 1) * 100, 2)}, after ${money(charges, cur, 2)} of charges` },
        { label: "Position", value: <span data-testid="sg-position">{a.qty ? `${a.side === "short" ? "Short" : "Long"} ${a.qty.toLocaleString("en-IN", { maximumFractionDigits: 6 })}` : "None"}</span>, note: a.qty ? <>at <span data-testid="sg-entry">{price(a.entry ?? 0, cur)}</span>{snap.last_price != null && `, last ${price(snap.last_price, cur)}`}</> : snap.last_price != null ? `last price ${price(snap.last_price, cur)}` : "no price yet" },
        { label: "Open P&L", value: signed(a.unrealised, cur), tone: tone(a.unrealised), note: a.qty ? "on what is held now" : "nothing is held" },
        { label: "Closed P&L", value: signed(a.realised, cur), tone: tone(a.realised), note: "after its charges" },
        { label: "Closed trades", value: a.trades, note: `${a.wins} made money` }]} />
      <div className="sg-two-up">
        <SessionPicture boxed sid={sid} facts={facts} capital={a.capital} curve={snap.equity_curve ?? []} cur={cur} tz={tzOf(snap.instrument)} intraday step="signal" info={`From the starting ${money(a.capital, cur, 0)} of fake money.`} />
        <KeptBox id="test" name={running ? "Send a test signal" : "This session"}>
          {running && <>
            <FormGrid label="A test signal">
              <Field label="Test qty" aria-label="Test quantity" inputMode="decimal" value={qty} onChange={(e) => { setQty(e.target.value); setQtyNote(null); }}
                error={qtyNote ?? undefined}
                info="A test signal goes through every check a real alert does, and fills on paper the same way. It's marked as a test in the log." />
              <FormActions>
                {["buy", "sell", "exit"].map((x) => <button type="button" key={x} className="btn outline sm" disabled={sending} onClick={() => void test(x)} aria-label={`Send a test ${x} signal`}>Test <code>{x}</code></button>)}
                {sending && <span className="k-note" role="status">Sending…</span>}
              </FormActions>
            </FormGrid></>}
          <PairLines rows={[["Session id, for your alert's message", <code key="id" data-testid="sg-id" className="sg-id">{snap.id}</code>], ["Signals so far", snap.signals.length.toLocaleString("en-IN")], ["Started", at(snap.started_at)], ["How it trades", `${snap.settings.allow_short ? "Buys and shorts" : "Buys only"}${snap.settings.leverage > 1 ? `, ${snap.settings.leverage} times the money` : ""}, ${snap.settings.slippage}% slippage${snap.settings.brokerage ? `, ${money(snap.settings.brokerage, cur, 0)} an order` : ""}`]]} />
        </KeptBox>
      </div>
      <KeptBox id="log" name="Signal log" note={snap.signals.length ? `${snap.signals.length} signal${snap.signals.length === 1 ? "" : "s"}, newest first` : undefined}><SignalLog rows={snap.signals} cur={cur} /></KeptBox>
      <KeptBox id="closed" name="Closed trades" note={trades.length ? String(trades.length) : undefined} tools={trades.length > 0 && <CsvButton name={`${snap.name} trades`} label="Closed trades" columns={tradeCols} rows={trades} />}>
        {trades.length ? <DataTable stack tap label="Closed trades" columns={tradeCols} rows={trades} rowKey={(t) => String(trades.indexOf(t))} /> : <p className="k-small k-muted">None yet.</p>}
      </KeptBox>
      <KeptBox id="luck" name="Skill or luck" note="the verdict's checks on this forward test">
        {!v.ready ? <p className="k-small k-muted" data-testid="sg-verdict-wait">{v.trades} of {v.need} closed trades: the luck checks run once there are {v.need}.</p> : (
          <div className="k-stack">
            <p><b>{v.headline}</b> {v.summary}</p>
            <Rows label="The checks">
              {v.checks?.map((c) => <div key={c.id} data-check={c.id}><BoxRow icon={c.status === "pass" ? "check" : c.status === "fail" ? "warn" : "question"} tint={c.status === "pass" ? "green" : c.status === "fail" ? "red" : "grey"} name={c.title} value={STATUS_NAME?.[c.status as keyof typeof STATUS_NAME] ?? c.status}>{c.detail}</BoxRow></div>)}
            </Rows>
          </div>
        )}
      </KeptBox>
      <TradeBoxes page="forward-session" label="More about this session" rows={[
        { id: "sg-format", icon: "key", name: "For people who write their own messages", what: LIMITS(null), body: () => <BehindPart label="The alert's message"><Format format={snap.format} /></BehindPart> },
        others.length > 0 && { id: "sg-others", icon: "pulse", tint: "blue", name: "Your other sessions", count: others.length, what: "each with what it has made", body: () => <SessionRows label="Your other sessions" list={others} facts={facts} /> }]} />
      {ask === "stop" && <ConfirmDialog title="Stop this session?" confirmLabel="Stop session" onConfirm={stop} onClose={() => setAsk(null)}>Signals sent to it are refused from now on.</ConfirmDialog>}
      {ask === "delete" && <ConfirmDialog title={`Delete "${snap.name}"?`} confirmLabel="Delete session" onConfirm={remove} onClose={() => setAsk(null)}>Its signal log goes with it. This can't be undone.</ConfirmDialog>}
    </>
  );
}

/** The page before a session is opened: what it does, the steps, the sessions and the rest in boxes. */
function Home({ ov, reload, current, stopped, onStarted }: { ov: Overview; reload: () => void; current: Row[]; stopped: Row[]; onStarted: (id: string) => void }) {
  const facts = usePaperFacts(), own = ov.sessions.length > 0;
  const mine = own && (
    <KeptBox id="sessions" testId="sg-sessions" name="Your sessions" note={current.length ? `${current.length} running` : "none running"}>
      {current.length > 0 ? <SessionRows label="Your sessions" list={current} facts={facts} /> : <p className="k-note">The stopped ones are in the box at the foot of the page.</p>}
    </KeptBox>);
  return (
    <>
      <Line />
      {mine}
      <SetUp ov={ov} reload={reload} onStarted={onStarted} />
      {!own && <SampleOne />}
      <TradeBoxes page="forward" label="More about forward tests" rows={[
        { id: "sg-format", icon: "key", name: "For people who write their own messages", what: LIMITS(ov), body: () => <BehindPart label="The alert's message"><Format format={ov.format} ov={ov} /></BehindPart> },
        stopped.length > 0 && { id: "sg-stopped", icon: "clock", name: "Stopped sessions", count: stopped.length, what: "each with what it made", body: () => <SessionRows label="Stopped sessions" list={stopped} facts={facts} /> },
        ov.misses.length > 0 && { id: "sg-misses", icon: "warn", tint: "orange", name: "Signals that reached no session", count: ov.misses.length, what: "when each came, and why it was refused", body: () => (
          <Rows label="Signals that reached no session" scroll={420}>{ov.misses.map((m, i) => <BoxRow key={i} icon="warn" tint="orange" name={m.reason}>{at(m.at)}</BoxRow>)}</Rows>) }]} />
    </>);
}

export function SignalsPage() {
  const { sid } = useParams();
  const nav = useNavigate();
  const { fail, refreshMe, me } = useApp();
  const [ov, setOv] = useState<Overview | null>(null);
  // a plan without forward tests is shown its lock from the first frame, not a placeholder that the lock note then pushes down
  // (LIVE9B-013: layout shift 0.167 when the overview arrived)
  const lockedNow = me?.plan_info.features?.signal_webhooks === false;
  const [failed, setFailed] = useState(false);
  const load = useCallback(() => api<Overview>("/trade/signals").then((o) => { setOv(o); setFailed(false); }).catch((e) => { fail(e); setFailed(true); }), [fail]);
  useEffect(() => { load(); }, [load, sid]);
  const onGone = useCallback(() => { void load(); nav("/trade/signals"); }, [load, nav]);
  const current = (ov?.sessions ?? []).filter((r) => r.status === "running" || r.status === "paused");
  const stopped = (ov?.sessions ?? []).filter((r) => !current.includes(r));
  return (
    <div className="k-page">
      {!(sid && ov?.allowed) && <PageHeader eyebrow="Trade · Practise" title="Forward test"
        // what it is for, in the line itself and not only in the lock note (DA-039)
        lede="Try a strategy on days that have not happened yet, with pretend money"
        infoLabel="How this works"
        info="Point your TradingView or Chartink alerts at a secret address. Each signal fills at StratLab's own live price with charges, every signal is logged, and the verdict's checks run once there are enough trades. Paper only: no real orders. Facts, not advice." />}
      {failed && !ov ? <ErrorState title="Your signal sessions couldn't be read" action={{ label: "Try again", onClick: () => { void load(); } }}>Nothing was changed.</ErrorState>
        : !ov && !lockedNow ? <Card><Skeleton label="Opening signal sessions" /></Card> : lockedNow || !ov?.allowed ? (
        // the lock note above already offers the plans: one "See plans", not two (DA-040)
        <><Line /><LockedPreview title="Forward test" actions={false} points={[
          "A secret webhook address for your TradingView or Chartink alerts.",
          "Each alert fills on paper at StratLab's own live price, with charges, never as a real order.",
          "Every signal is logged with what was filled and why one was skipped.",
          "Once there are enough trades, the verdict's honesty checks run on the results.",
        ]} /></>
      ) : (
        sid ? <SessionView key={sid} sid={sid} onGone={onGone} others={ov.sessions.filter((r) => r.id !== sid)} /> : <Home ov={ov} reload={load} current={current} stopped={stopped} onStarted={(id) => { refreshMe(); load(); nav(`/trade/signals/${id}`); }} />
      )}
    </div>
  );
}
