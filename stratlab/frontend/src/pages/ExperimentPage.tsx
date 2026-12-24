import { isLegacyEmptied, legacyNote } from "../lib/legacyRun";
import { Fragment, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, dataUrl } from "../lib/api";
import { useApp } from "../lib/app";
import { candleSpan, charge, fall, fmtDate, money, monthYear, num, pct, periodName, price, priceDp, qty, TF_NAME, tzOf, when } from "../lib/format";
import { CHECKS, checkTone, checksLine, heroSummary, qtyNote, readablePoints, SHARPE_MIN_DAYS, runDays, tradeListFacts, unseenAccount, upDown, holdFall, verdictLines } from "../lib/tradeUi";
import { isCurrentSetup, rulesTested } from "../lib/compare";
import { runName } from "../lib/rules";
import type { Basket, BasketRow, Check, Experiment, Notebook, Trade, WalkForward, WFWindow } from "../lib/types";
import { DrawdownBand, Heatmap, SplitBars, XYChart } from "../components/Charts";
import { pctTick, moneyCompact } from "../lib/chartFormat";
import { instrumentLoader, PriceChart, strategyStudies, type Tf } from "../charts/price/lazy";
import { Info, Modal, STATUS_NAME } from "../components/ui";
import { Badge, Card, CardHead, ChartFrame, ConfirmDialog, DataTable, Disclosure, EmptyState, FactTable, Field, FormActions, FormGrid, Notice, PageHeader, ScrollList, Seg, Signed, Skeleton, Stat, StatRow, usePhone, type Column } from "../components/kit";
import { usePersisted } from "../lib/persist";
import { HELP, testFills } from "../lib/help";
import { NotebookProblem, useNotebook } from "./NotebookPage";
import { cardFromExperiment, renderCard, shareVerdict } from "../components/shareImage";
import { libraryDraft } from "../lib/shareText";
import { MoreMenu } from "../components/MoreMenu";
import { track } from "../lib/analytics";
import { siteUrl, download } from "../lib/share";
import { withShareFrom } from "../lib/shareIntents";
import { ShareSheet } from "../components/ShareSheet";
import { Book, Download, Globe, Layers, Pencil, Pulse, Share, Trash } from "../components/Icons";
import { usePlansToast } from "../components/PlanInterest";
import "./trade/trade.css";

/* /n/:id/e/:v: one experiment's verdict, its four checks, the money, every trade and the extra tests. Built from the
 * kit (components/kit); the big verdict headline and the checks grid keep their own layout. */

const shortDate = monthYear;

/** Re-tune on the past, trade the next unseen block, slide forward, repeat. */
function WalkForwardCheck({ nb, e }: { nb: Notebook; e: Experiment }) {
  if (e.group) return null;
  return <WalkForwardInner nb={nb} e={e} />;
}

function WalkForwardInner({ nb, e }: { nb: Notebook; e: Experiment }) {
  const { fail, refreshMe } = useApp();
  const [w, setW] = useState<WalkForward | undefined>(e.walkforward);
  const [busy, setBusy] = useState(false);
  if (!e.instrument.market || e.instrument.market === "CSV") return null;
  const run = async () => {
    setBusy(true);
    try { setW((await api<{ walkforward: WalkForward }>(`/notebooks/${nb.id}/experiments/${e.v}/walkforward`, { method: "POST" })).walkforward); refreshMe(); }
    catch (err) { fail(err); }
    finally { setBusy(false); }
  };
  const s = w?.series;
  const cols: Column<WFWindow>[] = [
    { key: "tuned", header: "Tuned on", cell: (x) => `${shortDate(x.train_from)} – ${shortDate(x.train_to)}` },
    { key: "traded", header: "Then traded", cell: (x) => `${shortDate(x.test_from)} – ${shortDate(x.test_to)}` },
    { key: "set", header: "Settings picked", wrap: true, cell: (x) => x.chosen.map((c) => `${c.label} ${c.value}${c.value === c.yours ? "" : ` (yours ${c.yours})`}`).join(" · ") },
    { key: "train", header: "Tuned return", numeric: true, cell: (x) => <span className={upDown(x.train_ret)}>{pct(x.train_ret)}</span> },
    { key: "test", header: "Unseen return", numeric: true, cell: (x) => <b className={upDown(x.test_ret)}>{pct(x.test_ret)}</b> },
    { key: "fixed", header: "Yours, unseen", numeric: true, cell: (x) => <span className={upDown(x.fixed_ret)}>{pct(x.fixed_ret)}</span> },
  ];
  return (
    <Card label="Walk-forward test">
      <CardHead title="Walk-forward test" info={HELP.walkforward} infoLabel="About the walk-forward test"
        actions={<button type="button" className="btn quiet sm" disabled={busy} onClick={run}>{busy ? "Walking forward…" : w ? "Run again" : "Run a walk-forward test"}</button>} />
      {!w && <p className="k-small k-muted">Would this idea still work if you kept re-tuning it? Walk-forward tunes the settings on the past, trades them on the next stretch it never saw, then slides forward and repeats. It's the strictest test of a tuned strategy. Counts as one experiment.</p>}
      {w && <>
        <div className="k-row"><Badge tone={checkTone(w.status)}>{STATUS_NAME[w.status]}</Badge><span className="k-sub">{w.headline}</span></div>
        <p className="k-small">{w.detail}</p>
        {w.windows.length > 0 && <>
          <StatRow label="Walk-forward results">
            {([["Walk-forward return", w.wf_ret!, "Tuned on the past each time, traded only on unseen blocks."],
              ["Your settings, same blocks", w.fixed_ret!, "Your exact settings, never re-tuned, over the same unseen blocks."],
              ["Buy and hold, same span", w.buy_hold_ret!, "Just buying and holding over the same unseen span."]] as [string, number, string][]).map(([k, v, h]) => (
              <Stat key={k} item label={<>{k}<Info>{h}</Info></>} value={pct(v)} tone={v > 0 ? "up" : v < 0 ? "down" : undefined} />
            ))}
            <Stat item label={<>Unseen blocks in profit<Info>{`Each block was traded with settings chosen only from the data before it. ${w.trades} trades in all.`}</Info></>} value={`${w.profitable} of ${w.total}`} />
          </StatRow>
          {s && s.t.length > 1 && (
            <XYChart ariaLabel="Walk-forward return against your fixed settings" height={220} times={s.t} tz={tzOf(e.instrument)}
              series={[{ id: "wf", values: s.wf, color: "var(--series-1)", label: "Walk-forward (re-tuned each block)" },
                { id: "fixed", values: s.fixed, color: "var(--muted)", width: 1.5, dash: "5 4", label: "Your settings, never re-tuned" }]}
              format={(v) => pct(v)} signedTip axisFormat={(v) => pctTick(v, true, 0)} refs={[{ v: 0, strong: true }]} />
          )}
          <p className="k-note">
            Each step tried {w.grid_size} nearby settings around your {w.tuned?.join(" and ")} on the past and kept the best.
            {w.efficiency != null && ` Unseen blocks earned ${Math.round(w.efficiency * 100)}% of the yearly return the tuning showed`}
            {w.efficiency != null && (w.efficiency >= 0.5 ? " (50% or more means most of it carried over)." : " (under 50% means most of it did not carry over).")}
            {w.settings_used! > 3 && " The best settings changed from one step to the next."}
          </p>
          <DataTable label="Walk-forward windows" columns={cols} rows={w.windows} rowKey={(x) => x.test_from} />
        </>}
      </>}
    </Card>
  );
}

const PEERS: Record<string, string> = { CRYPTO: "coins", FX: "currency pairs", MCX: "MCX commodities", CDS: "currency pairs", CMDTY: "global commodities" };

/** Same rules, same period, ~10 similar instruments: does the edge travel, or is it one lucky chart? */
function BasketCheck({ nb, e }: { nb: Notebook; e: Experiment }) {
  if (e.group) return null;
  return <BasketInner nb={nb} e={e} />;
}

function BasketInner({ nb, e }: { nb: Notebook; e: Experiment }) {
  const { fail, refreshMe } = useApp();
  const [b, setB] = useState<Basket | undefined>(e.basket);
  const [busy, setBusy] = useState(false);
  const peers = PEERS[e.instrument.market || ""] || "stocks";
  if (!e.instrument.market || e.instrument.market === "CSV") return null;
  const run = async () => {
    setBusy(true);
    try { setB((await api<{ basket: Basket }>(`/notebooks/${nb.id}/experiments/${e.v}/basket`, { method: "POST" })).basket); refreshMe(); }
    catch (err) { fail(err); }
    finally { setBusy(false); }
  };
  const cols: Column<BasketRow>[] = [
    { key: "sym", header: "Instrument", rowHeader: true, cell: (r) => <><b title={r.name || undefined}>{r.symbol}</b>
      {r.short && r.from ? <span className="k-sub-line">Prices from {fmtDate(r.from)}: not counted</span> : null}</> },
    { key: "ret", header: "Return", numeric: true, cell: (r) => (r.error ? "" : r.n ? <span className={upDown(r.ret)}>{pct(r.ret!)}</span> : "No trades") },
    { key: "bh", header: "Buy and hold", numeric: true, cell: (r) => (r.error ? "" : pct(r.buy_hold!)) },
    { key: "n", header: "Trades", numeric: true, cell: (r) => (r.error ? "" : r.n) },
    { key: "win", header: "Win rate", numeric: true, cell: (r) => (r.error ? "" : r.n ? `${r.win!.toFixed(0)}%` : "–") },
    { key: "mdd", header: "Worst fall", numeric: true, cell: (r) => (r.error ? "" : r.n ? pct(-Math.abs(r.mdd!)) : "–") },
  ];
  return (
    <Card label="Similar instruments">
      <CardHead title={`Does it work on similar ${peers}?`} info={HELP.basket} infoLabel={`About the test on similar ${peers}`}
        actions={<button type="button" className="btn quiet sm" disabled={busy} onClick={run}>{busy ? `Testing ${peers}…` : b ? "Run again" : `Test on 10 similar ${peers}`}</button>} />
      {!b && <p className="k-small k-muted">An edge that only works on one chart is often luck. This runs the same rules over the same period on about 10 well-known {peers} and counts how many make money. Counts as one experiment.</p>}
      {b && <>
        <div className="k-row"><Badge tone={checkTone(b.status)}>{STATUS_NAME[b.status]}</Badge><span className="k-sub">{b.headline}</span></div>
        {b.tested > 0 && <p className="k-small k-muted">Median return <Signed value={b.median_ret ?? 0}>{pct(b.median_ret ?? 0)}</Signed> · beat buy and hold on {b.beat_buy_hold} of {b.tested}.</p>}
        <DataTable label="Similar instruments" columns={cols} rows={b.rows} rowKey={(r) => r.id} rowNote={(r) => r.error || undefined} />
        {/* a row over a shorter window isn't like for like, so the count above leaves it out and says so (DA-030) */}
        {(b.shorter?.length ?? 0) > 0 && (
          <p className="k-note" data-testid="basket-shorter">
            Not counted: {b.shorter!.map((x) => `${x.symbol} (prices from ${fmtDate(x.from)})`).join(", ")}. {b.shorter!.length === 1 ? "Its prices start" : "Their prices start"} well after this test's first day, so {b.shorter!.length === 1 ? "its figures cover" : "their figures cover"} a shorter period than the others.
          </p>
        )}
      </>}
    </Card>
  );
}

const yearSpan = (a: string, b: string) => (a === b ? a : `${a}–${b}`);
const tradeCount = (n: number) => `${n.toLocaleString("en-IN")} trade${n === 1 ? "" : "s"}`;
/** "5 trades", or "5 trades + 1 still open": the open trade is counted the same way everywhere on the page. */
const withOpen = (n: number, open: number) => `${tradeCount(n)}${open ? ` + ${open} still open` : ""}`;

/** A trade's return after costs: its P&L as a share of what it put in (so P&L and Return always agree in sign). */
const tradeRet = (t: Trade) => (t.qty && t.entry ? (t.pnl / (t.qty * t.entry)) * 100 : t.ret);

export function CheckCard({ c, cur, capital, account }: { c: Check; cur: string;
  /** the starting capital and the account over the unseen part, to say what each figure is a share of (Release 226, trader 8) */
  capital?: number; account?: ReturnType<typeof unseenAccount> }) {
  const d = c.data;
  return (
    <Card label={c.title}>
      <CardHead level={3} title={c.title} info={HELP[c.id]} infoLabel={`About ${c.title.toLowerCase()}`} />
      <div className="k-row"><Badge tone={checkTone(c.status)}>{STATUS_NAME[c.status]}</Badge></div>
      {c.id === "unseen" && d && (
        <SplitBars built={d.built_ret} unseen={d.unseen_ret}
          builtLabel={`Built on ${yearSpan(d.built_from, d.built_to)} · ${withOpen(d.built_trades, d.open_built ?? 0)}`}
          unseenLabel={`Tested on ${yearSpan(d.unseen_from, d.unseen_to)} · ${withOpen(d.unseen_trades, d.open_unseen ?? 0)}`} />
      )}
      {/* the two parts are shares of the starting capital, so they add up to the total; buying and holding is measured from the day the unseen part
          began. Said, with the account's own change beside them: after a big gain or loss before that day the two are far apart (trader 8) */}
      {c.id === "unseen" && d && capital ? (
        <div className="k-stack k-tight" data-testid="unseen-basis">
          <p className="k-small k-muted">Both figures are profit as a share of the starting {money(capital, cur)}, so they add up to the total return.
            {d.hold != null && <> Buying and holding made {pct(d.hold)} from the first day of the unseen part.</>}</p>
          {account && <p className="k-small" data-testid="unseen-account">Over the unseen part the account itself went from {money(account.from, cur, 0)} to {money(account.to, cur, 0)}: <Signed value={account.ret}>{pct(account.ret)}</Signed>.
            {d.hold != null && (d.unseen_ret > d.hold) !== (account.ret > d.hold) && <> Measured that way it {account.ret > d.hold ? "beat" : "trailed"} buying and holding, the other way round from the check.</>}</p>}
        </div>
      ) : null}
      {c.id === "unseen" && d?.spanning > 0 && (
        <span className="k-note">{d.spanning === 1 ? "1 trade was opened in the built period and closed in the unseen one; it counts" : `${d.spanning} trades were opened in the built period and closed in the unseen one; they count`} with the built part (marked in Every trade).</span>
      )}
      {c.id === "nearby" && d && (
        <>
          <Heatmap grid={d.grid} yours={d.yours} hold={d.hold ?? null} label={d.hold != null ? `Returns for ${d.total} nearby settings; ${d.beat} beat buy and hold` : `Returns for ${d.total} nearby settings; ${d.profitable} profitable`} />
          <div className="k-spread k-note">
            <span>{d.col_label} {d.cols[0]} → {d.cols[d.cols.length - 1]}</span>
            {d.row_label && <span>{d.row_label} {d.rows[0]} → {d.rows[d.rows.length - 1]}</span>}
          </div>
          {/* the check's line below already counts how many made money; this says only which cell is yours (DA-023) */}
          <p className="k-small k-muted">Yours is outlined.</p>
        </>
      )}
      {c.id === "shuffle" && d && <DrawdownBand yours={d.yours} p95={d.p95} worst={d.worst} />}
      {c.id === "sample" && d && <div className="k-big">{d.trades}</div>}
      {/* a run stored without its check's words says the count's meaning, never an empty line (LIVE10B-031: "Warning 16" then nothing) */}
      {(c.detail || (c.id === "sample" && d)) && <p className="k-small k-muted">{c.detail || sampleWords(d!.trades)}</p>}
      {/* why a bad-luck drawdown is a warning, for a run saved before its own words said so (R45A-002) */}
      {c.id === "shuffle" && c.status === "warn" && d && !String(c.detail ?? "").includes("worse order") && (
        <p className="k-small k-muted" data-testid="shuffle-why">A warning because at least 5 of 100 reshuffles fell more than one and a half times as far as yours: with the same trades in a worse order, the fall could have been much deeper.</p>
      )}
      {c.id === "sample" && <span className="k-note">Under 15 trades, luck dominates. 30 or more is a fair sample.</span>}
      {c.id === "shuffle" && d && <span className="k-note">{d.by === "days"
        ? `From ${d.runs.toLocaleString("en-IN")} reshuffles of the group's day-by-day changes in value (its trades overlap, so their order can't be shuffled)${cur ? ", after costs" : ""}.`
        : `From ${d.runs.toLocaleString("en-IN")} reshuffles of your trades${cur ? ", after costs" : ""}${d.daily ? ", falls measured day by day as in Worst fall" : ""}.`}</span>}
    </Card>
  );
}

/** How each member of a group did, best first. */
function GroupMembers({ e, cur }: { e: Experiment; cur: string }) {
  const g = e.group!;
  // a position still open at the end is in its stock's P&L, valued at the last close and marked, so the column adds up to
  // the total (R11C-014); an older experiment that left it out says how much is missing in the last line
  const sum = g.members.reduce((n, m) => n + m.pnl, 0);
  // members that never traded are one line, not a row each: 50 cards of "0 trades ₹0" on a phone (R54-017)
  const traded = g.members.filter((m) => m.trades > 0 || m.open || m.pnl !== 0);
  const quiet = g.members.filter((m) => !traded.includes(m));
  const missing = Math.round((e.stats.pnl - sum) * 100) / 100;
  const cols: Column<(typeof g.members)[number]>[] = [
    { key: "sym", header: "Symbol", rowHeader: true, cell: (m) => <b>{m.symbol}</b> },
    { key: "n", header: "Trades", numeric: true, cell: (m) => <>{m.trades}{m.open ? <span className="k-sub-line">+ 1 still open</span> : null}</> },
    { key: "win", header: "Win rate", numeric: true, cell: (m) => (m.win == null ? "–" : `${m.win.toFixed(0)}%`) },
    { key: "pnl", header: "P&L after costs", numeric: true, cell: (m) => <><span className={upDown(m.pnl)}>{money(m.pnl, cur)}</span>
      {m.open ? <span className="k-sub-line">{money(m.open_pnl ?? 0, cur)} still open</span> : null}</> },
    { key: "bh", header: "Buy and hold", numeric: true, cell: (m) => (m.buy_hold == null ? "–" : <span className={upDown(m.buy_hold)}>{pct(m.buy_hold)}</span>) },
  ];
  return (
    <Card label="Group members">
      <CardHead title={`${g.name}: one by one`} info={HELP.group} infoLabel="About the group"
        actions={<span className="k-note">Up to {g.max_open} positions at once · most at once: {g.most_open}</span>} />
      {g.skipped.length > 0 && <p className="k-note">Left out ({g.skipped.length}): {g.skipped.slice(0, 6).join(" · ")}{g.skipped.length > 6 ? " …" : ""}</p>}
      {quiet.length > 0 && <p className="k-note" data-testid="group-no-trades">No trades ({quiet.length}): {quiet.map((m) => m.symbol).join(" · ")}</p>}
      <DataTable label="Group members" columns={cols} rows={traded} rowKey={(m) => m.id} stack
        foot={Math.abs(missing) >= 0.5
          ? { sym: "Still open at the end, not in the rows above", pnl: <span className={upDown(missing)}>{money(missing, cur)}</span> }
          : { sym: "Total", pnl: <span className={upDown(sum)}>{money(sum, cur)}</span> }} />
    </Card>
  );
}

/** Each trade's entry and exit on the chart: a buy below the candle, a sell above it (a short enters with a sell). */
function tradeMarks(e: Experiment): { t: string; side: "buy" | "sell" }[] {
  const out: { t: string; side: "buy" | "sell" }[] = [];
  for (const t of e.trades) {
    const short = t.side === "short";
    out.push({ t: t.entry_t, side: short ? "sell" : "buy" });
    if (t.exit_t) out.push({ t: t.exit_t, side: short ? "buy" : "sell" });
  }
  return out;
}

/** The instrument's candles with the test's trades and the indicators its rules use. Uploaded data is drawn from
 *  the closes the experiment kept. */
function TradesChart({ e, cur }: { e: Experiment; cur: string }) {
  const csv = !e.instrument.market || e.instrument.market === "CSV" || !e.instrument.id;
  const load = useMemo(() => (csv ? undefined : instrumentLoader(e.instrument.id)), [csv, e.instrument.id]);
  const bars = useMemo(() => (csv ? e.series.t.map((t, i) => ({ t, c: e.series.close[i] })) : undefined), [csv, e]);
  const marks = useMemo(() => tradeMarks(e), [e]);
  const studies = useMemo(() => strategyStudies([...e.strategy.entry, ...e.strategy.exit, ...(e.strategy.shortEntry ?? []), ...(e.strategy.shortExit ?? [])]), [e]);
  const tfs: Tf[] = e.tf === "1d" ? ["1d", "1w", "1mo"] : [e.tf as Tf, "1d"];
  return (
    <PriceChart symbol={e.instrument.symbol} storageKey={(e.instrument.id || e.instrument.symbol).slice(0, 40)} currency={cur}
      load={load} bars={bars} tf={e.tf as Tf} timeframes={csv ? [e.tf as Tf] : tfs} range={null} markers={marks} pageStudies={studies} height={380} closesOnly={csv}
      openFrom={e.series.t[0] ?? null}
      decimals={priceDp(e.instrument)} noVolume={e.instrument.market === "FX"} rangesKeepTf
      history={e.days <= 366 ? "1y" : e.days <= 1100 ? "3y" : e.days <= 1830 ? "5y" : "max"}
      note={csv ? "Your uploaded data: the closes this experiment kept." : "Markers: entries and exits of this test. Lines from your rules are listed in the legend."} />
  );
}

type Unadjusted = { id: string; ex_date: string; label: string; text: string };

/** A demerger in the test window, which the as-traded prices aren't adjusted for (R6O-010: RELIANCE's JioFin demerger
 *  inside a five-year test): said as a fact beside the chart, with its ex-date. Indian stocks only; nothing when none. */
function UnadjustedNote({ e }: { e: Experiment }) {
  const [rows, setRows] = useState<Unadjusted[]>([]);
  const from = e.series.t[0]?.slice(0, 10), to = e.series.t[e.series.t.length - 1]?.slice(0, 10);
  const sym = e.instrument.symbol;
  useEffect(() => {
    if (e.instrument.market !== "IN" || e.instrument.fno || e.instrument.type === "INDEX" || !from || !to || !sym) return;
    let live = true;
    api<{ rows: Unadjusted[] }>(`/research/corp-actions/IN/${encodeURIComponent(sym)}/unadjusted?start=${from}&end=${to}`)
      .then((x) => live && setRows(x.rows)).catch(() => undefined);           // a note, never a failure on the page
    return () => { live = false; };
  }, [e.instrument.market, e.instrument.fno, sym, from, to]);
  if (!rows.length) return null;
  return (
    <p className="k-note" data-testid="unadjusted-note">
      Prices here are as traded. {rows.map((r) => `${sym}'s ${r.label.toLowerCase()} (ex-date ${fmtDate(r.ex_date)})`).join(" and ")}{" "}
      {rows.length > 1 ? "aren't" : "isn't"} adjusted for: the price falls by the value moved to the new company on that day, which this
      test and buy and hold count as a loss.
    </p>
  );
}

/** The one place for what to do next: the step the verdict points to as the main button, the other steps beside it,
 *  and the rarer ones behind More. */
function NextSteps({ nb, e, onDelete }: { nb: Notebook; e: Experiment; onDelete: () => void }) {
  const nav = useNavigate();
  // on a run the notebook has moved on from, a button acts on the run's own rules and market: the notebook takes them back first (Release 226:
  // "Only buy above the 200-period average" on v1, RSI 30 on RELIANCE, changed v3's RSI 35 on the NIFTY 50 stocks)
  const current = isCurrentSetup(e, nb);
  const go = (action: string) => nav(`/n/${nb.id}`, { state: { action, ...(current || action === "note" ? {} : { use: e.v }) } });
  const steps = e.verdict.suggestions.filter((s) => s.action !== "note");
  const [main, ...rest] = steps.length ? steps : [{ action: "edit_rules", text: "Change the rules" }];
  const prev = nb.experiments.filter((x) => x.v < e.v).map((x) => x.v);
  return (
    <Card label="Next step" compact>
      <CardHead title="Next step" level={3} info={HELP.nextSteps} infoLabel="About next steps" />
      <div className="k-toolbar next-steps" role="toolbar" aria-label="Next step">
        <button type="button" className="btn" onClick={() => go(main.action)}>{main.action === "paper_trade" ? <Pulse size={17} /> : null}{main.text}</button>
        {rest.map((s) => <button type="button" key={s.action} className="btn quiet sm" onClick={() => go(s.action)}>{s.action === "paper_trade" ? <Pulse size={17} /> : null}{s.text}</button>)}
        {main.action !== "edit_rules" && <button type="button" className="btn quiet sm" onClick={() => go("edit_rules")}><Pencil size={17} />Change the rules</button>}
        {/* "Compare with vN" is behind More, so More never stands alone on a second row (LIVE1A-007) */}
        <MoreMenu items={[
          ...(prev.length > 0 ? [{ label: `Compare with v${Math.max(...prev)}`, icon: <Layers size={17} />, run: () => nav(`/n/${nb.id}/compare?a=${Math.max(...prev)}&b=${e.v}`) }] : []),
          ...(steps.some((s) => s.action === "paper_trade") ? [] : [{ label: "Paper trade it", icon: <Pulse size={17} />, run: () => go("paper_trade") }]),
          { label: "Try another market", icon: <Globe size={17} />, run: () => (current ? nav(`/n/${nb.id}/market`) : go("other_instrument")) },
          ...(!e.group ? [{ label: "Test on a group", icon: <Layers size={17} />, run: () => (current ? nav(`/n/${nb.id}/market#group`) : go("group")) }] : []),
          ...((e.instrument.market ?? nb.instrument?.market) === "IN" && !e.group
            ? [{ label: "Trade it with options", icon: <Layers size={17} />, run: () => (current ? nav(`/options?enter=rules&nb=${nb.id}`) : go("options")) }] : []),
          { label: "Write a lab note", icon: <Book size={17} />, run: () => go("note") },
          { label: "Delete this experiment", icon: <Trash size={17} />, run: onDelete, danger: true },
        ]} />
      </div>
      {!current && <p className="k-note" data-testid="old-run-note">The notebook has moved on since v{e.v}. These buttons use v{e.v}'s own rules on {e.instrument.symbol}: the notebook takes them back first, and you can put back what it holds now.</p>}
    </Card>
  );
}

/** What the run tested, so a result can be traced to its rules, and the way to use them again (Release 226: a verdict's page named no rule, and
 *  an older version's rules could not be brought back). */
function RulesTested({ nb, e }: { nb: Notebook; e: Experiment }) {
  const nav = useNavigate();
  const current = isCurrentSetup(e, nb);
  return (
    <Card label="Rules tested">
      <CardHead title="Rules tested" actions={current
        ? <Link className="btn quiet sm" to={`/n/${nb.id}`}><Pencil size={16} />Change these rules</Link>
        : <button type="button" className="btn quiet sm" onClick={() => nav(`/n/${nb.id}`, { state: { use: e.v } })}>Use these rules again</button>} />
      <FactTable label="Rules tested" itemHead="Rule" figureHead="As tested" inOrder rows={rulesTested(e)} />
      {current && <p className="k-note">The notebook still holds these rules.</p>}
    </Card>
  );
}

function ExperimentView({ nb, e }: { nb: Notebook; e: Experiment }) {
  const nav = useNavigate();
  const { fail, refreshNotebooks, markets } = useApp();
  const [removing, setRemoving] = useState(false);
  const remove = async () => {
    setRemoving(false);
    try {
      await api(`/notebooks/${nb.id}/experiments/${e.v}`, { method: "DELETE" });
      await refreshNotebooks();
      nav(`/n/${nb.id}`);
    } catch (err) { fail(err); }
  };
  const pub = usePublicLink(nb, e);
  const { me } = useApp();
  const plansToast = usePlansToast();
  const canExport = !!me?.plan_info.features?.export;
  // the trades as a CSV file: the "rules and trades" export Plans promises Pro, beside the rules' own export (DA-041)
  const downloadTrades = async () => {
    if (!canExport) { plansToast("Trade export is on the Pro plan."); return; }
    try {
      const r = await api<Response>(`/notebooks/${nb.id}/experiments/${e.v}/trades.csv`, { raw: true });
      download(await r.blob(), `${nb.name.replace(/[^a-z0-9]+/gi, "-").replace(/^-+|-+$/g, "") || "trades"}-v${e.v}-trades.csv`);
    } catch (x) { fail(x); }
  };
  const cur = e.instrument.currency || "";
  const tz = tzOf(e.instrument);
  const intraday = e.tf !== "1d";
  const v = e.verdict;
  const head = verdictLines(v.headline, v.verdict);
  const unseen = v.checks.find((c) => c.id === "unseen")?.data;
  const cap = e.strategy.risk.capital;
  const st = e.stats;
  const heldFall = holdFall(e);
  const legacy = isLegacyEmptied(e);
  const allTrades = [...e.trades].reverse();
  const open = e.trades.filter((t) => !t.exit_t).length;
  const closed = e.trades.length - open;
  // the closed trades kept as rows are the newest ones: how many more there were and their P&L, so the caption agrees with
  // the header and the rows plus that line add up to the total (R11C-003)
  const list = tradeListFacts(e);
  // an intraday trade's times are its candles, start to close (R11C-011): a rule's order fills at the open, a stop or target inside it
  const close = markets.find((m) => m.id === e.instrument.market)?.hours?.close ?? null;
  const at = (iso: string | null | undefined) => (intraday ? candleSpan(iso, e.tf, tz, close) : when(iso, tz, false));
  const twoWay = e.strategy.side === "both" || e.strategy.side === "short" || e.trades.some((t) => t.side === "short");
  const dp = priceDp(e.instrument);
  const step = e.instrument.step;

  const tradeCols: Column<Trade>[] = [
    ...(e.group ? [{ key: "sym", header: "Symbol", rowHeader: true, cell: (t: Trade) => <b>{t.symbol}</b> }] : []),
    { key: "open", header: intraday ? "Opened (candle)" : "Opened", cell: (t) => <>{t.spans_split ? <span className="unseen-mark split" role="img" aria-label="Closed in the unseen period: counts as built" title="Closed in the unseen period: counts as built" />
      : t.part === "unseen" ? <span className="unseen-mark" role="img" aria-label="Unseen part" title="Unseen part" /> : null}{at(t.entry_t)}</> },     // a marker, one legend line under the table: a note under the date made 8 rows taller than the rest (VR1-064)
    { key: "close", header: intraday ? "Closed (candle)" : "Closed", cell: (t) => (t.exit_t ? at(t.exit_t) : "Still open") },
    ...(twoWay ? [{ key: "side", header: "Side", cell: (t: Trade) => (t.side === "short" ? "Short" : "Long") }] : []),
    { key: "qty", header: "Qty", numeric: true, cell: (t) => <>{qty(t.qty, step, e.instrument.market)}{qtyNote(t) && <span className="k-sub-line">{qtyNote(t)}</span>}</> },
    { key: "in", header: "In", numeric: true, cell: (t) => price(t.entry, cur, dp) },
    { key: "out", header: "Out", numeric: true, cell: (t) => price(t.exit, cur, dp) },
    { key: "pnl", header: "P&L", numeric: true, cell: (t) => <span className={upDown(t.pnl)}>{money(t.pnl, cur)}</span> },
    { key: "ret", header: "Return", numeric: true, cell: (t) => { const r = tradeRet(t); return <span className={upDown(r)}>{pct(r, 2)}</span>; } },
    { key: "why", header: "Why it closed", wrap: true, cell: (t) => (t.exit_t ? t.why : "Valued at the last close") },
  ];
  // on a phone each trade was a card of nine figures, about 240px, so 15 trades were a long scroll (DA-027): the short card
  // is one line of when, then P&L and Return; every detail is one tap away, and the choice is kept on this device
  const phone = usePhone();
  const [tradeCards, setTradeCards] = usePersisted<"short" | "full">("stratlab.tradeCards", "short");
  const shortCards = phone && tradeCards === "short";
  const shortCols: Column<Trade>[] = [
    { key: "trade", header: "Trade", rowHeader: true, cell: (t) => <>{e.group && t.symbol ? <b>{t.symbol} · </b> : null}{twoWay ? `${t.side === "short" ? "Short" : "Long"} · ` : ""}{at(t.entry_t)} → {t.exit_t ? at(t.exit_t) : "still open"}</> },
    tradeCols.find((c) => c.key === "pnl")!,
    tradeCols.find((c) => c.key === "ret")!,
  ];
  const shownCols = shortCards ? shortCols : tradeCols;
  const stats: [string, string, number | null, string, string?][] = [
    ["Total return", pct(st.ret), st.ret, HELP.totalReturn],
    ["Buy and hold", pct(st.buy_hold_ret), st.buy_hold_ret, HELP.buyHold],
    // bt114: buy and hold matched to the share of the account the strategy had invested on average
    ...(st.buy_hold_matched_ret != null && st.exposure != null
      ? [["Buy and hold, same capital in use", pct(st.buy_hold_matched_ret), st.buy_hold_matched_ret, `${HELP.buyHoldMatched} This run had on average ${st.exposure.toFixed(0)}% of the account invested.`] as [string, string, number | null, string]]
      : []),
    ["Worst fall", fall(st.mdd), st.mdd, HELP.worstFall],
    // the other half of the comparison: +80.1% beside +49.1% says nothing of what holding went through (trader 18)
    ...(heldFall ? [["Buy and hold's worst fall", `${heldFall.near ? "about " : ""}${fall(heldFall.v)}`, heldFall.v, `${HELP.holdFall}${heldFall.near ? " This run was saved before it was kept, so it is read off the chart's line, which leaves days out: the true fall can be a little deeper." : ""}`] as [string, string, number | null, string]] : []),
    ["Win rate", st.n ? `${st.win.toFixed(0)}%` : "–", null, HELP.winRate],
    ["Profit factor", st.pf == null ? "∞" : !st.n ? "–" : st.pf > 100 ? "> 100" : st.pf.toFixed(2), null, HELP.profitFactor],
    // a yearly ratio worked out from under six months of days is not a measure (LIVE1A-028: -9.69 from two months of a re-test)
    ["Sharpe ratio", runDays(e) < SHARPE_MIN_DAYS ? "–" : num(st.sharpe, 2), null, runDays(e) < SHARPE_MIN_DAYS ? `${HELP.sharpe} Not shown for a test under six months: a yearly ratio from so few days is not a measure.` : HELP.sharpe],
    ["Average trade", money(st.avg, cur), st.avg, HELP.avgTrade],
    // the period as the value, the candles in its (i): a note under one stat made its row taller than the first and lifted this card
    // above "What you'd keep" beside it (VR1-061, VR2-014)
    ["Period", e.req_range ? `${monthYear(e.range.from.slice(0, 10))} to ${monthYear(e.range.to.slice(0, 10))}` : periodName(e.days), null, `${HELP.period} This run used ${e.candles.toLocaleString("en-IN")} candles.`],
  ];

  return (
    <div className="k-page">
      <PageHeader eyebrow="Trade · Strategies" title={nb.name}
        lede={<>{[
          <Link key="back" to={`/n/${nb.id}`} className="link back-link">← Back to the notebook</Link>,
          /^Experiment v\d+$/.test(e.label) ? e.label : `v${e.v}: ${e.label}`, e.instrument.symbol, TF_NAME[e.tf], e.req_range ? `${fmtDate(e.range.from.slice(0, 10))} to ${fmtDate(e.range.to.slice(0, 10))}` : yearSpan(e.range.from.slice(0, 4), e.range.to.slice(0, 4)), withOpen(st.n, open),
        ].map((f, i, all) => (
          // each fact keeps its dot at its own end and wraps whole, so a line never starts with a dot or leaves "9 trades" alone (LIVE1A-007); the run's name may wrap inside itself
          <Fragment key={i}><span className={i === 1 ? undefined : "nowrap"}>{f}{i < all.length - 1 ? " ·" : ""}</span>{i < all.length - 1 ? " " : ""}</Fragment>
        ))}</>}
        actions={<ShareMenu nb={nb} e={e} pub={pub} />} />
      <PublicLinkNote pub={pub} />
      {legacy && (
        <Notice tone="warn">
          {legacyNote(e)}
        </Notice>
      )}
      {!legacy && st.emptied_on && (
        <Notice tone="warn">
          <b>Account emptied on {fmtDate(st.emptied_on)}.</b> The account's value reached zero, so every position was closed and nothing was traded after that day.
          The loss stops at −100%{e.group ? ": each position is sized on the whole capital, so a group can hold more than the account has." : "."}
          {st.shown_ret != null && <> This run was saved showing {pct(st.shown_ret)}, from before accounts stopped at zero; the figures here hold the account to what it had.</>}
        </Notice>
      )}
      {legacy ? <p className="k-note"><Link to={`/n/${nb.id}`} className="link">Back to the notebook</Link> to run it again.</p> : <>
      {(st.skipped_size ?? 0) > 0 && (
        <Notice tone="warn">
          {st.skipped_size} entry signal{st.skipped_size === 1 ? " was" : "s were"} skipped because one {e.instrument.market === "MCX" || e.instrument.market === "CDS" || e.instrument.fno ? "lot" : "unit"} cost more than the capital allowed for a trade
          {(e.instrument.market === "MCX" || e.instrument.market === "CDS") && e.instrument.lot_units ? ` (a ${e.instrument.symbol} lot is ${e.instrument.lot_units} × the price)` : ""}.
          Raise the capital{e.instrument.market === "MCX" ? ", use leverage (futures margin) or pick a mini contract" : e.instrument.market === "CDS" ? " or use leverage (futures margin)" : ""} under Size in the rules.
        </Notice>
      )}

      <section className="k-verdict-hero" aria-label="The verdict">
        <div className="k-stack">
          <div className="k-card-titlerow"><h2 className={`verdict-head ${v.verdict}`}>{head.main}</h2><Info label="About the verdict: how it is decided">{HELP.verdict}</Info></div>
          {head.checks && <p className="k-small k-muted" data-testid="verdict-checks">{head.checks}</p>}
          <div className="k-stack k-tight" data-testid="verdict-summary">
            {/* the comparison with buy and hold is the headline and its two figures are in The numbers: not said a third time (VR1-062) */}
            {heroSummary(v.summary, head.swapped ? head.main : head.checks).map((line) => <p key={line} className="k-lede">{readablePoints(line)}</p>)}
          </div>
          {open > 0 && (
            <p className="k-note" data-testid="open-trade-note">
              {open === 1 ? "1 trade is still open: it is valued at the last close in the return." : `${open} trades are still open: they are valued at the last close in the return.`}{" "}
              Average trade, win rate and profit factor count closed trades only.
            </p>
          )}
        </div>
        <Card label="Strength of evidence">
          <CardHead level={3} title="Strength of evidence" info={HELP.strength} infoLabel="About the strength of evidence" />
          <div className="dots" role="img" aria-label={checksLine(v.passed, v.total)}>
            {Array.from({ length: CHECKS }, (_, k) => <span key={k} className={k < v.passed ? "on" : k >= v.total ? "skip" : ""} />)}
          </div>
          <span className="k-small">{checksLine(v.passed, v.total)}</span>
        </Card>
      </section>

      <NextSteps nb={nb} e={e} onDelete={() => setRemoving(true)} />

      <RulesTested nb={nb} e={e} />

      {/* two columns of their own, not rows of two: the unseen-data card is short and the nearby-settings map tall, so in rows the short one stood
          over an empty block (UI-FIX-1, R1). On a phone the columns dissolve and `order` puts the four back in their own order. */}
      <section className="k-checks" aria-label="The four checks">
        {[0, 1].map((col) => (
          <div key={col} className="k-checks-col">
            {v.checks.map((c, i) => i % 2 === col ? <div key={c.id} className="k-checks-slot" data-i={i}><CheckCard c={c} cur={cur} capital={cap} account={c.id === "unseen" ? unseenAccount(e) : null} /></div> : null)}
          </div>
        ))}
      </section>

      {/* the chart across the page, and under it the numbers beside what you'd keep: the chart beside the short costs card left 125px empty under it (VR1-060) */}
      <ChartFrame title="Where the money came from, and went" info={HELP.equity} label="Account value" actions={<span className="k-note">{money(cap, cur)} start</span>}>
        <XYChart ariaLabel="Account value over the test, with the unseen part shaded" times={e.series.t} tz={tz} height={260} compare
          format={(x) => money(x, cur)} axisFormat={(x) => moneyCompact(x, cur ?? "INR")} refs={[{ v: cap }]} split={e.series.split}
          splitNotes={unseen ? [`built part: ${pct(unseen.built_ret)}`, `unseen part: ${pct(unseen.unseen_ret)} of the start`] : undefined}
          series={[
            { id: "strategy", label: "Strategy", values: e.series.equity, color: "var(--ink)", width: 2 },
            { id: "hold", label: "Buy and hold", values: e.series.buy_hold, color: "var(--muted)", width: 1.5, dash: "5 4" },
            ...(e.series.buy_hold_matched ? [{ id: "hold-matched", label: "Buy and hold, same capital in use", values: e.series.buy_hold_matched, color: "var(--series-3, var(--muted))", width: 1.5, dash: "2 3" }] : []),
          ]} />
      </ChartFrame>

      <section className="k-money k-money-even">
      <Card label="The numbers" className="k-numbers">
        <CardHead title="The numbers" />
        <StatRow label="Experiment results">
          {stats.map(([k, val, sign, help, note]) => (
            <Stat key={k} item label={<>{k}<Info label={`What is ${k}?`}>{help}</Info></>} value={val} note={note} tone={sign == null || sign === 0 ? undefined : sign > 0 ? "up" : "down"} />
          ))}
        </StatRow>
        {/* R11C-017: said where the number is, not only behind the info button */}
        <p className="k-note" data-testid="buy-hold-note">{st.dividends === "added"
          ? <>Buy and hold includes the cash dividends stored for this company ({pct(st.dividends_pct ?? 0)} of the starting price, not reinvested); the price alone returned {pct(st.buy_hold_price_ret ?? st.buy_hold_ret)}.</>
          : st.dividends === "none_in_window" ? "Buy and hold is worked out from prices and the dividends stored for this company: none fell in this period."
          : st.dividends === "not_stored" ? "Buy and hold is worked out from prices alone: no dividends are stored for this instrument (an index, a group or a company not read yet), so none are added."
          : <>Buy and hold is worked out from prices alone: dividends are not added{e.instrument.market === "US" ? ", so a US stock's dividends are left out" : ""}.</>}</p>
      </Card>

        <Card label="What you'd keep">
          <CardHead title="What you'd keep" info={HELP.keep} infoLabel="About costs" actions={<span className="k-note">{e.instrument.market === "IN" ? "India costs" : "Costs"}</span>} />
          {/* TABLE-SWEEP (owner, 29 Oct: "wherever you can, just make a table"): what the profit was before costs, each cost and what is
              left, as rows of one table, not label-and-figure pairs in two columns */}
          <FactTable label="Profit and costs" itemHead="Item" figureHead="Amount" numeric rows={[
            { id: "gross", k: "Profit before costs", v: money(e.costs.gross_pnl, cur) },
            // the flat brokerage the rules assume is said beside its total, so a person can see what it rests on (LIVE1A-010)
            ...e.costs.items.map((i) => ({ id: i.label, k: i.label === "Brokerage" && e.strategy.risk.brokerage > 0 ? `Brokerage (${money(e.strategy.risk.brokerage, cur)} an order, from the rules)` : i.label, v: charge(i.amount, cur) })),
            ...(e.costs.tax.amount != null ? [{ id: "tax", k: "Tax estimate", v: charge(e.costs.tax.amount, cur) }] : []),
            { id: "kept", k: <b>{e.costs.tax.amount != null ? "In your pocket" : "After costs"}</b>, v: <b className={upDown(e.costs.kept)}>{money(e.costs.kept, cur)}</b> },
          ]} />
          <p className="k-note">{e.costs.tax.note}</p>
          {/* bt114 (025): the estimate's working, a financial year at a time, in plain words */}
          {/* a few lines stand open; a long working (a losing group test gave over 30, nearly all "still carried forward") is folded (trader 21) */}
          {!!e.costs.tax.steps?.length && (() => {
            const list = <ScrollList label="How the tax estimate was worked out"><ul className="k-list k-small" data-testid="tax-steps">{e.costs.tax.steps!.map((s, i) => <li key={i}>{s}</li>)}</ul></ScrollList>;
            return e.costs.tax.steps.length > 6 ? <Disclosure testId="tax-fold" summary={`How the tax estimate was worked out, a year at a time (${e.costs.tax.steps.length} lines)`}>{list}</Disclosure> : list;
          })()}
        </Card>
      </section>

      {e.group && <GroupMembers e={e} cur={cur} />}
      {!e.group && (
        <Card label="Price and trades">
          <CardHead title="Price and trades" info={HELP.priceChart} actions={<span className="k-note">▲ buy &nbsp; ▼ sell</span>} />
          <TradesChart e={e} cur={cur} />
          <UnadjustedNote e={e} />
        </Card>
      )}

      <Card label="Every trade">
        <CardHead title="Every trade" info={HELP.trades} infoLabel="About the trades"
          actions={<><span className="k-note" data-testid="trades-caption">{list.caption} · P&L and Return after costs</span>
            {allTrades.length > 0 && <button type="button" className="btn quiet sm" onClick={downloadTrades}><Download size={16} />Download as CSV{canExport ? "" : " (Pro)"}</button>}</>} />
        {phone && allTrades.length > 1 && (
          <Seg label="Trade cards" options={[{ value: "short", label: "Short cards" }, { value: "full", label: "Every detail" }]} value={tradeCards} onChange={(x) => setTradeCards(x as "short" | "full")} />
        )}
        <DataTable stack label="Every trade" columns={shownCols} rows={allTrades} rowKey={(t) => `${t.symbol ?? ""}${t.entry_t}${t.exit_t ?? ""}${t.qty}`} empty="No trades in this period."
          foot={list.hidden ? { [shownCols[0].key]: `${list.hidden.toLocaleString("en-IN")} earlier closed trade${list.hidden === 1 ? "" : "s"}, not listed`, pnl: <span className={upDown(list.hiddenPnl)}>{money(list.hiddenPnl, cur)}</span> } : undefined} />
        {allTrades.some((t) => t.spans_split || t.part === "unseen") && (
          <p className="k-note" data-testid="unseen-legend">
            <span className="unseen-mark" aria-hidden="true" /> Opened in the unseen part of the period.
            {allTrades.some((t) => t.spans_split) && <> <span className="unseen-mark split" aria-hidden="true" /> Closed in the unseen period: counts as built.</>}
          </p>
        )}
        {list.hidden > 0 && <p className="k-note" data-testid="trades-reconcile">Only the newest {closed.toLocaleString("en-IN")} closed trades are kept as rows{e.trades_trimmed ? " (an older experiment keeps fewer, to save space)" : ""}. The rows and the line for the {list.hidden.toLocaleString("en-IN")} not listed add up to the total P&L, {money(list.total, cur)}.</p>}
        {/* a few shares and a flat charge per order: the return can go the other way from the price (R50-015: 2 ITC shares
            up 4.5% shown at −4.97%) */}
        {allTrades.some((t) => Math.abs(t.qty) <= 5) && <p className="k-note" data-testid="trades-small-qty">On a trade of a few shares, the charges per order can be larger than the price move, so its return after costs can go the other way from the price.</p>}
        {/* Instinct (2 Nov): how this test filled, with its own slippage; an intraday time is the candle the order filled in, a
            rule's at its start (the open), not at its close as this note said */}
        {allTrades.length > 0 && <p className="k-note" data-testid="trades-fills">{testFills(e.strategy.risk.slippage, intraday)}{intraday ? " Each time is the candle the order filled in: a rule's order at its start, a stop or a target inside it." : ""}</p>}
      </Card>

      <WalkForwardCheck key={`wf${e.v}`} nb={nb} e={e} />

      <BasketCheck key={e.v} nb={nb} e={e} />

      </>}
      <p className="k-note">Paper trading and research only. Past results don't predict future returns, and nothing here is investment advice.</p>
      {removing && (
        <ConfirmDialog title={`Delete experiment v${e.v}?`} confirmLabel="Delete experiment" onConfirm={remove} onClose={() => setRemoving(false)}>
          "{e.label}" is removed. The notebook and its other experiments stay. This can't be undone.
        </ConfirmDialog>
      )}
    </div>
  );
}

export function ExperimentPage() {
  const { id, v } = useParams();
  const { nb, problem, reload } = useNotebook(id, `Run v${v}`);
  if (!nb && problem) return <NotebookProblem problem={problem} retry={reload} />;
  if (!nb) return <div className="k-page"><PageHeader eyebrow="Trade · Strategies" title="Experiment" /><Card><Skeleton label="Opening experiment" /></Card></div>;
  const e = nb.experiments.find((x) => String(x.v) === v);
  if (!e) return <div className="k-page"><PageHeader eyebrow="Trade · Strategies" title="Experiment" /><EmptyState title="That experiment wasn't found." action={{ label: "Back to the notebook", to: `/n/${nb.id}` }} /></div>;
  return <ExperimentView key={e.v} nb={{ ...nb, name: runName(nb, e) }} e={e} />;
}


/** A verdict's public link: whether it is on, making it (after saying what becomes public), copying it and turning it off.
 *  Shared by the Share menu and the page's own line about it, so the page says the verdict is public for as long as it
 *  is (DA-033: the link was only in a toast for two seconds, and nothing on the page said the verdict was public). */
function usePublicLink(nb: Notebook, e: Experiment) {
  const { notify, fail } = useApp();
  const [token, setToken] = useState<string | null>(e.public ?? null);
  const link = token ? `${siteUrl()}/v/${token}` : null;
  const [ask, setAsk] = useState<"make" | "off" | null>(null);
  const linking = useRef(false);
  const make = async () => {
    setAsk(null);
    if (linking.current) return;
    linking.current = true;
    try {
      const blob = await renderCard(cardFromExperiment(nb, e), "light");
      const b64 = await dataUrl(blob);
      const out = await api<{ token: string }>(`/notebooks/${nb.id}/experiments/${e.v}/share`, { method: "POST", body: { image: b64 } });
      setToken(out.token);
      track("card shared", { kind: "verdict", channel: "link" });
      const url = `${siteUrl()}/v/${out.token}`;
      // the link itself stays on the page (the line under the title); the toast only says it was copied
      try { await navigator.clipboard.writeText(url); notify("Public link made and copied."); } catch { notify("Public link made."); }
    } catch (x) { fail(x); } finally { linking.current = false; }
  };
  // auto105: the link people pass on carries ?from=share (visits from it are counted); the share sheet adds WhatsApp and X
  const [sheet, setSheet] = useState(false);
  const copy = async () => { if (!link) return; try { await navigator.clipboard.writeText(withShareFrom(link)); notify("Link copied."); } catch { notify(link); } };
  const off = async () => {
    setAsk(null);
    try { await api(`/notebooks/${nb.id}/experiments/${e.v}/share`, { method: "DELETE" }); setToken(null); notify("Public link turned off."); } catch (x) { fail(x); }
  };
  const where = e.group ? e.group.name : e.instrument.symbol;
  const dialogs = (
    <>
      {ask === "make" && (
        <ConfirmDialog title="Make a public link?" confirmLabel="Make the link" danger={false} onConfirm={make} onClose={() => setAsk(null)}>
          Anyone with the link can open this verdict without an account: the notebook's name "{nb.name}", {where}, the dates and candle size, the
          headline and the four checks, the return beside buy and hold, the worst fall, the number of trades, and the chart of the return (from
          100, no amounts). Your rules, capital, trades and notes stay private. You can turn it off at any time.
        </ConfirmDialog>
      )}
      {ask === "off" && <ConfirmDialog title="Turn off the public link?" confirmLabel="Turn it off" onConfirm={off} onClose={() => setAsk(null)}>Anyone who has it will see that it's gone.</ConfirmDialog>}
      {sheet && link && <ShareSheet url={withShareFrom(link)} text={`${e.verdict.headline} ${nb.name} on ${where}, after costs: a backtest on StratLab.`} kind="verdict" onClose={() => setSheet(false)} />}
    </>
  );
  return { token, link, copy, askMake: () => setAsk("make"), askOff: () => setAsk("off"), openSheet: () => setSheet(true), dialogs };
}
type PublicLink = ReturnType<typeof usePublicLink>;

/** The page's own line while the verdict is public: the link in full, with Copy and Turn off beside it (DA-033). */
function PublicLinkNote({ pub }: { pub: PublicLink }) {
  if (!pub.link) return null;
  return (
    <Notice label="Public link" actions={<>
      <button type="button" className="btn sm" onClick={pub.copy}>Copy link</button>
      <button type="button" className="btn outline sm" onClick={pub.openSheet} data-testid="public-link-share">WhatsApp or X</button>
      <button type="button" className="btn quiet sm danger" onClick={pub.askOff}>Turn off</button>
    </>}>
      <span data-testid="public-link-note"><b>This verdict is public.</b> Anyone with this link can open it: <a className="link k-any" href={pub.link} target="_blank" rel="noopener noreferrer">{pub.link}</a></span>
    </Notice>
  );
}

/** Share a verdict: an image for chats and posts, or a public link that previews as the same card. */
function ShareMenu({ nb, e, pub }: { nb: Notebook; e: Experiment; pub: PublicLink }) {
  const { notify, fail, theme } = useApp();
  const dark = theme === "dark" || (theme === "system" && matchMedia("(prefers-color-scheme: dark)").matches);
  const link = pub.link;
  const [ask, setAsk] = useState<"library" | null>(null);
  const image = async () => {
    try {
      const r = await shareVerdict(nb, e, dark ? "dark" : "light", link);
      if (r !== "cancelled") track("card shared", { kind: "verdict", channel: r });
      if (r === "saved") notify("Share card saved (and copied, where your browser allows). Post it anywhere.");
    } catch (x) { fail(x); }
  };
  const nav = useNavigate();
  const [lib, setLib] = useState<string | null>(e.library ?? null);
  const [publishing, setPublishing] = useState(false);
  const [posting, setPosting] = useState(false);
  const [desc, setDesc] = useState("");
  const [author, setAuthor] = useState(() => { try { return localStorage.getItem("stratlab.libAuthor") ?? ""; } catch { return ""; } });
  const upload = e.instrument?.market === "CSV";
  const openPublish = async () => {
    if (lib) {          // an update starts from what the entry says now, so saving it unchanged keeps its description
      try {
        const d = libraryDraft(await api<{ description?: string; author?: string }>(`/library/${lib}`), author);
        setDesc(d.desc); setAuthor(d.author);
      } catch { /* the form opens empty */ }
    }
    setPublishing(true);
  };
  const publish = async () => {
    if (posting) return;
    setPosting(true);
    try {
      try { localStorage.setItem("stratlab.libAuthor", author.trim()); } catch { /* private mode */ }
      const out = await api<{ id: string }>(`/notebooks/${nb.id}/experiments/${e.v}/library`, { method: "POST", body: { description: desc, author } });
      setLib(out.id); setPublishing(false);
      notify(lib ? "Updated in the library." : "Published to the strategy library.", { label: "View the library", run: () => nav("/library") });
    } catch (x) { fail(x); } finally { setPosting(false); }
  };
  const unpublish = async () => {
    setAsk(null);
    if (!lib) return;
    try { await api(`/library/${lib}`, { method: "DELETE" }); setLib(null); notify("Taken out of the library."); } catch (x) { fail(x); }
  };
  return (
    <>
      <MoreMenu label="Share verdict" icon={<Share size={17} />} buttonClass="btn outline" align="right" items={[
        { label: "Share the card as an image", icon: <Share size={16} />, run: image },
        ...(pub.token ? [
          { label: "Copy the public link", run: pub.copy },
          { label: "Share the link on WhatsApp or X", run: pub.openSheet },
          { label: "Turn off the public link", run: pub.askOff, danger: true },
        ] : [{ label: "Make a public link", run: pub.askMake }]),
        ...(upload ? [] : lib ? [
          { label: "Update it in the strategy library", run: openPublish },
          { label: "Take it out of the library", run: () => setAsk("library"), danger: true },
        ] : [{ label: "Publish to the strategy library", run: openPublish }]),
      ]} />
      {publishing && (
        <Modal title={lib ? "Update in the strategy library" : "Publish to the strategy library"} onClose={() => setPublishing(false)}>
          <div className="k-stack">
            <p className="k-small k-muted">Other traders will see these rules, this verdict ({e.verdict.headline.replace(/\.$/, "")}) and its numbers, and can copy the rules to test themselves. Your email and notes are never shown.</p>
            <FormGrid label="Publish">
              <Field label="What's the idea?" optional wide>{(id) => (
                <textarea id={id} className="k-textarea" rows={3} maxLength={600} value={desc} onChange={(x) => setDesc(x.target.value)} placeholder="A few words on why it might work, or what you learned." />
              )}</Field>
              <Field label="Show it as by" optional wide maxLength={40} value={author} onChange={(x) => setAuthor(x.target.value)} placeholder="A StratLab user" />
              <FormActions>
                <button type="button" className="btn" disabled={posting} onClick={publish}>{lib ? "Update" : "Publish"}</button>
                <button type="button" className="btn quiet" onClick={() => setPublishing(false)}>Cancel</button>
              </FormActions>
            </FormGrid>
          </div>
        </Modal>
      )}
      {pub.dialogs}
      {ask === "library" && <ConfirmDialog title="Take this strategy out of the library?" confirmLabel="Take it out" onConfirm={unpublish} onClose={() => setAsk(null)}>Copies people already made stay theirs.</ConfirmDialog>}
    </>
  );
}

/** The Enough-trades check's sentence for a count, in the library's words (LIVE10B-031). */
export function sampleWords(n: number): string {
  return n < 15 ? `${n} trades, too few to tell skill from luck.` : n < 30 ? `${n} trades, a small sample: a few lucky trades could decide the result.` : `${n} trades, enough to judge.`;
}
