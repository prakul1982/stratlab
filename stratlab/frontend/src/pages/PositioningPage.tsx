import { useEffect, useMemo, useState, type ReactNode } from "react";
import { useMarketRefresh } from "../lib/marketLive";
import { Link } from "react-router-dom";
import { api, ApiError } from "../lib/api";
import {
  atmIvLabel, chainUnit, chainWithTime, contracts, contractsShort, crore, dayName, historyBasis, istTime, ivWait, NEAR_STRIKES, oiBasis, PARTICIPANTS, pct, ratio, shortDay, sides, signed, spanLine, statusLine, strike, strikesRead, unitLine,
  chainCounts, pcrNote, pcrStrikes, type CashPoint, type ChainFacts, type ChainPoint, type Coverage, type PartPoint, type PcrRow, type PRow, type Span, type Summary,
} from "../lib/positioning";
import { cutPoints } from "../lib/range";
import { istToday, signTone } from "../lib/format";
import { Legend, LineChart } from "../components/Charts";
import { StrikeChart } from "../components/StrikeChart";
import { useMoreColumns } from "../components/MoreColumns";
import { VixPanel } from "../components/VixPanel";
import { POS_ALLOWED, POS_DEFAULT, PositionPicture, type PosView } from "../components/PositionPicture";
import { FilterBar, Pick } from "../components/viz";
import { useViewState } from "../lib/viewState";
import type { Vix } from "../lib/vix";
import { Card, CardHead, ChipBar, DataTable, EmptyState, ErrorState, FactTable, Field, FieldGroup, PageHeader, RangeChips, Seg, Select, Signed, Skeleton, useRange, type Column, type Fact } from "../components/kit";
import { PosTabs } from "./trade/StockFuturesPage";
import "./trade/trade.css";
import "./trade/positioning.css";

/* /trade/positioning: who holds index futures and options (the exchange's participant-wise files), FII and DII cash
 * flows, each index's put-call ratio, and one index's option chain as facts: open interest and its change by strike,
 * max pain, the strikes with the most open interest and the at-the-money IV. Today's numbers on every plan; the
 * history and the IV percentile and rank on Basic. Nothing here reads the numbers as a signal. Built from the kit. */

/** A thin bar with the first share filled, as a picture (no inline width). */
export function PosBar({ long }: { long: number }) {
  return (
    <svg className="pos-bar" viewBox="0 0 100 8" preserveAspectRatio="none" aria-hidden="true">
      <rect className="bg" width="100" height="8" rx="4" /><rect className="fg" width={Math.max(0, Math.min(100, long))} height="8" rx="4" />
    </svg>
  );
}

const n = (r: PRow, k: string) => (r[k] as number | null | undefined) ?? null;

/** A signed contracts figure: green when positive, red when negative, the sign printed either way. A raw count of
 * contracts has a direction (net long or short, more or fewer than the day before), and that direction is the fact. */
const Sgn = ({ v }: { v: number | null }) => <Signed value={v} fmt={signed} />;

/** A change under a number, in the text's own colour with its sign: green for "more shorts" read as good news (DC-005:
 * "Futures short +2,921" green, "Futures long −56" red). A change in a long or a short count has no good or bad side. */
function Chg({ v }: { v: number | null }) {
  return v == null ? null : <span className="k-sub-line k-muted num" data-testid="pos-chg">{signed(v)}</span>;
}

type Segment = "idx" | "stk";
const SEG_WORD: Record<Segment, string> = { idx: "index", stk: "stock" };

/** One source line under a section's title: where the numbers come from, and how much is stored. */
function Source({ children, testId }: { children: ReactNode; testId?: string }) {
  return <p className="k-note pos-source" data-testid={testId}>{children}</p>;
}

/** Long against short as a thin bar (the long side dark), with the two shares written out beside it. */
function Split({ long, short, words }: { long: number | null; short: number | null; words: [string, string] }) {
  if (long == null || short == null) return <>–</>;
  return (
    <span className="pos-split" title={sides(long, short, words)}>
      <PosBar long={long} />
      <span>{pct(long)} / {pct(short)}</span>
    </span>
  );
}

/** The participants' futures and options (index or stock): long, short and net, each with its change from the day
 * before. Each side's share of the futures (worked out from long and short) is the extra column, so the table fits a
 * laptop; the FII figures above show it for FIIs either way. */
function ParticipantTable({ rows, kind, seg, split }: { rows: PRow[]; kind: "oi" | "vol"; seg: Segment; split: boolean }) {
  const [lo, sh]: [string, string] = kind === "oi" ? ["long", "short"] : ["bought", "sold"];
  const cols: [string, string][] = [
    [`fut_${seg}_long`, `Futures ${lo}`], [`fut_${seg}_short`, `Futures ${sh}`], [`fut_${seg}_net`, "Futures net"],
    [`opt_${seg}_call_long`, `Calls ${lo}`], [`opt_${seg}_call_short`, `Calls ${sh}`], [`opt_${seg}_put_long`, `Puts ${lo}`], [`opt_${seg}_put_short`, `Puts ${sh}`]];
  const what = `${SEG_WORD[seg]} futures and options ${kind === "oi" ? "open interest" : "traded"}`;
  const cell = ([k, l]: [string, string]): Column<PRow> => ({
    key: k, header: l, numeric: true,
    // the total row's net is always nil (every contract has a buyer and a seller): left blank, not "0" (LIVE8B-021)
    cell: (r) => (r.id === "total" && k.endsWith("_net") ? null : <>{k.endsWith("_net") ? <Sgn v={n(r, k)} /> : contracts(n(r, k))}<Chg v={n(r, `${k}_chg`)} /></>),
  });
  const columns: Column<PRow>[] = [
    { key: "who", header: `${seg === "idx" ? "Index" : "Stock"} F&O`, rowHeader: true, cell: (r) => <b>{r.label}</b> },
    ...cols.slice(0, 3).map(cell),
    ...(split ? [{ key: "split", header: `Futures ${lo} / ${sh}`, numeric: true, cell: (r: PRow) => (r.id === "total" ? null : <span data-testid={`split-${r.id}`}><Split long={n(r, `fut_${seg}_long_pct`)} short={n(r, `fut_${seg}_short_pct`)} words={[lo, sh]} /></span>) }] : []),
    ...cols.slice(3).map(cell),
  ];
  return (
    <div data-testid="part-table" data-segment={seg}>
      <DataTable csv={`positioning ${what}`} label={`${what[0].toUpperCase()}${what.slice(1)} by participant, in contracts`} columns={columns} rows={rows} rowKey={(r) => r.id} stack
        rowAttrs={(r) => ({ "data-participant": r.id })} />
    </div>
  );
}

/** "+1.2 pts from the previous trading day" (the day before is a holiday after one, R79-003) for a change in a share. */
const pts = (v: number) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(1)} pts`;

/** A figure with both sides written out, one to a line ("19.3% long", "80.7% short"), the bar under them. */
/** A figure whose sign colours it: green above zero, red below (the same classes the tiles used). */
const tv = (text: ReactNode, tone?: "up" | "down") => <span className={tone ? `k-${tone}` : undefined}>{text}</span>;

/** The long share as a row of the FII table: the long share as its figure, the short side and the bar in its note (VR1-070). */
function sidesFact(label: string, long: number | null, short: number | null, words: [string, string], chg: number | null): Fact {
  return { id: label, k: label, v: <span data-testid="sides-fig">{long == null || short == null ? "–" : pct(long)}</span>,
    n: long != null && short != null ? <span className="pos-sides"><PosBar long={long} /><span>{pct(short)} {words[1]}{chg != null && <> · <Signed value={chg}>{pts(chg)}</Signed> from the previous trading day</>}</span></span> : undefined };
}

function Participants({ s, seg, kind, onSeg, onKind }: { s: Summary; seg: Segment; kind: "oi" | "vol"; onSeg: (v: Segment) => void; onKind: (v: "oi" | "vol") => void }) {
  const p = s.participants;
  const rows = kind === "oi" ? p.oi : p.vol ?? [];
  const fii = rows.find((r) => r.id === "fii");
  const cov = s.coverage?.participants;
  const words: [string, string] = kind === "oi" ? ["long", "short"] : ["bought", "sold"];
  const segWord = SEG_WORD[seg];
  const more = useMoreColumns("pos-part", 1);
  return (
    <Card id="pos-part" label="Participant-wise open interest">
      <CardHead title="Participant-wise open interest" infoLabel="About participant-wise open interest"
        info="The exchange's daily count of futures and options contracts each kind of participant held open (or traded that day), long and short, for index and for stock contracts. Clients are individuals and firms trading for themselves; DIIs are domestic institutions (mutual funds, insurers, banks); FIIs are foreign portfolio investors; prop desks (the exchange's “Pro”) are brokers trading their own money. Long / short is each side's share of the futures held. The small line under each number is the change from the trading day before."
        actions={<>
          <Seg label="Index or stock contracts" value={seg} onChange={(v) => onSeg(v as Segment)} options={[{ value: "idx", label: "Index F&O" }, { value: "stk", label: "Stock F&O" }]} />
          <Seg label="Open interest or volume" value={kind} onChange={(v) => onKind(v as "oi" | "vol")} options={[{ value: "oi", label: "Open interest" }, { value: "vol", label: "Volume" }]} />
          {rows.length > 0 && more.toggle}
        </>} />
      {/* the source and the "as of" line as one paragraph, not two (VR1-073) */}
      <p className="k-note pos-source">
        <span data-testid="part-source">From the exchange's end-of-day participant-wise file.{" "}
          {cov ? <>Covers {spanLine(cov)}{cov.backfill_done ? "." : `, still filling in the past ${Math.round(cov.backfill_target / 30.4)} months.`}</> : null}
          {s.full && cov && cov.days > 1 ? <> <a className="link" href="#pos-history">See the history</a>.</> : null}</span>{" "}
        <span data-testid="part-status">{statusLine(p, "participant files")}{p.prev ? ` Changes are from ${dayName(p.prev)}.` : ""}</span>
      </p>
      {fii && (
        <div data-testid="part-figs">
          <FactTable label="FII figures" itemHead="FII" figureHead="Now" noteHead="Against the day before" rows={[
            { id: "fut", k: `FII ${segWord} futures, net`, v: tv(signed(n(fii, `fut_${seg}_net`)), signTone(n(fii, `fut_${seg}_net`))),
              n: <><Sgn v={n(fii, `fut_${seg}_net_chg`)} /> from the previous trading day</> },
            sidesFact(`FII ${segWord} futures, ${words[0]} share`, n(fii, `fut_${seg}_long_pct`), n(fii, `fut_${seg}_short_pct`), words, kind === "oi" ? n(fii, `fut_${seg}_long_pct_chg`) : null),
            { id: "call", k: `FII ${segWord} calls, net`, v: tv(signed(n(fii, `opt_${seg}_call_net`)), signTone(n(fii, `opt_${seg}_call_net`))),
              n: sides(n(fii, `opt_${seg}_call_long_pct`), n(fii, `opt_${seg}_call_short_pct`), words) },
            { id: "put", k: `FII ${segWord} puts, net`, v: tv(signed(n(fii, `opt_${seg}_put_net`)), signTone(n(fii, `opt_${seg}_put_net`))),
              n: sides(n(fii, `opt_${seg}_put_long_pct`), n(fii, `opt_${seg}_put_short_pct`), words) },
          ]} />
        </div>
      )}
      {rows.length ? <ParticipantTable rows={rows} kind={kind} seg={seg} split={more.on} /> : <EmptyState title={`No ${kind === "oi" ? "open interest" : "volume"} file stored yet`}>It appears here once the exchange's file for a trading day is read.</EmptyState>}
      <p className="k-note">Contracts, as the exchange counts them. {kind === "vol" ? "Volume is what each participant bought and sold that day; open interest is what they held at the close." : "Open interest is what each participant held at the close; Volume shows what they bought and sold that day."}</p>
    </Card>
  );
}

/* DC-007: the FIIs' long share over three months was drawn here and again under History (the same line twice on a
 * 5,000 px page); History draws it for every participant and range, so it is drawn there only. */

function Cash({ s }: { s: Summary }) {
  const c = s.cash;
  const cov = s.coverage?.cash;
  return (
    <Card id="pos-cash" label="FII and DII cash market">
      <CardHead title="FII and DII cash market" infoLabel="About the cash market figures"
        info="The exchange's provisional numbers for the day: what foreign portfolio investors (FII/FPI) and domestic institutions (DII) bought and sold in the cash market, in ₹ crore. Final numbers can differ a little." />
      {c.fii && c.dii ? (
        // full width now (MO-4b), so the bought and sold figures sit in the row beside each net, not in a note under it:
        // two figures in the left third of a wide card was the gap the owner asked to remove
        <DataTable label="Cash market" rows={[{ id: "fii", k: "FII/FPI", n: c.fii }, { id: "dii", k: "DII", n: c.dii }]} rowKey={(r) => r.id} columns={[
          { key: "k", header: "Who", rowHeader: true, cell: (r) => r.k },
          { key: "net", header: "Net", numeric: true, cell: (r) => tv(crore(r.n.net, true), signTone(r.n.net)) },
          { key: "buy", header: "Bought", numeric: true, cell: (r) => crore(r.n.buy) },
          { key: "sell", header: "Sold", numeric: true, cell: (r) => crore(r.n.sell) },
        ]} />
      ) : null}
      {/* the figures first, where they come from after them (LIVE1A-024) */}
      <Source testId="cash-source">
        The exchange's provisional FII/DII figures, published each trading evening. The exchange shows only its latest day, so the history starts when StratLab began reading them{cov ? `: ${spanLine(cov)}` : ""}.
      </Source>
      <p className="k-small k-muted" data-testid="cash-status">{statusLine(c, "cash numbers")}</p>
    </Card>
  );
}

/** "Recorded since 6 Oct 2026 (12 days)" or "not recorded yet" for an index's own chain recordings. */
function recordedLine(name: string, r: Span | undefined): string {
  if (!r || !r.days) return `StratLab hasn't recorded a full day of ${name}'s chain yet; recordings are taken during market hours.`;
  return `StratLab has recorded ${name}'s chain since ${dayName(r.first)} (${r.days} trading day${r.days === 1 ? "" : "s"}).`;
}

const REREAD = 4;

function PcrTable({ coverage }: { coverage?: Coverage }) {
  const [rows, setRows] = useState<PcrRow[] | null | "error">(null);
  const [again, setAgain] = useState(0);
  useEffect(() => { setRows(null); api<{ pcr: PcrRow[] }>("/trade/positioning/pcr").then((d) => setRows(d.pcr)).catch(() => setRows("error")); }, [again]);
  // rows standing in for a live chain being read are asked for again, quietly, until the live ones arrive (at most
  // REREAD times): the table kept a recording beside the chain panel's live PCR (R83-001)
  const [tries, setTries] = useState(0);
  const waiting = Array.isArray(rows) && rows.some((r) => r.reading);
  useEffect(() => {
    if (!waiting || tries >= REREAD) return;
    const t = window.setTimeout(() => {
      api<{ pcr: PcrRow[] }>("/trade/positioning/pcr").then((d) => { setRows(d.pcr); setTries((n) => n + 1); }).catch(() => setTries((n) => n + 1));
    }, 15000);
    return () => window.clearTimeout(t);
  }, [waiting, tries]);
  // the put-call ratios again each minute while India trades, in place; a read that fails keeps the table shown (LIVE-1)
  useMarketRefresh(["IN"], () => { api<{ pcr: PcrRow[] }>("/trade/positioning/pcr").then((d) => setRows(d.pcr)).catch(() => undefined); }, Array.isArray(rows));
  const cols: Column<PcrRow>[] = [
    { key: "name", header: <>Index <span className="k-note">· expiry</span></>, rowHeader: true, cell: (r) => <>{r.name}{r.source && <span className="k-sub-line" data-testid="pcr-expiry">{r.expiry ? `${shortDay(r.expiry)}${r.cycle ? ` · ${r.cycle}` : ""}` : "–"}</span>}</> },
    { key: "oi", header: "PCR (OI)", numeric: true, cell: (r) => ratio(r.pcr_oi) },
    { key: "vol", header: "PCR (volume)", numeric: true, cell: (r) => ratio(r.pcr_vol) },
    { key: "read", header: "Strikes in the PCR", numeric: true, cell: (r) => pcrStrikes(r) },
  ];
  return (
    <Card id="pos-pcr" label="Put-call ratio by index">
      <CardHead title="Put-call ratio by index" infoLabel="About the put-call ratio"
        info={`Total open interest in the nearest expiry's puts divided by its calls' (and the same for the day's volume), over the ${NEAR_STRIKES} strikes either side of the money that StratLab's recordings keep: the same PCR as the chain panel and the history, on every row. 'Strikes in the PCR' is how many of those ${2 * NEAR_STRIKES + 1} strikes had open interest read; 'partial' means some had none, so that row's PCR counts fewer strikes.`} />
      <Source testId="pcr-source">From each index's live option chain, or StratLab's newest recording of it when the live chain is offline.</Source>
      {rows === null ? <Skeleton label="Reading each index's chain" />
        : rows === "error" ? <ErrorState title="The chains couldn't be read just now" action={{ label: "Try again", onClick: () => setAgain((x) => x + 1) }}>Try again in a minute.</ErrorState>
        : (
      <>
      {/* a card per index on a phone: the fourth column sat past the right edge under the fade (R79-007) */}
      <div data-testid="pcr-table">
        <DataTable csv="put-call ratio" label="Put-call ratio for each index's nearest expiry" columns={cols} rows={rows} rowKey={(r) => r.name} stack rowAttrs={(r) => ({ "data-pcr": r.name })}
          rowNote={(r) => (r.source ? undefined : coverage?.chains[r.name]?.days ? `No live chain now; recorded since ${dayName(coverage.chains[r.name].first)}` : "No live chain now, and not recorded yet")} />
      </div>
      <p className="k-note" data-testid="pcr-note">{pcrNote(rows)}</p>
      </>
        )}
    </Card>
  );
}

/** One index's chain for one expiry, read once for the page: the picture and the card below draw the same read. `null` name: nothing is read yet. */
function useChain(name: string | null, expiry: string) {
  const [c, setC] = useState<ChainFacts | null | "error">(null);
  const [again, setAgain] = useState(0);
  useEffect(() => {
    if (!name) return;
    let live = true;
    setC(null);
    setTries(0);
    api<ChainFacts>(`/trade/positioning/chain?name=${name}&expiry=${expiry}`).then((d) => live && setC(d)).catch(() => live && setC("error"));
    return () => { live = false; };
  }, [name, expiry, again]);
  // a recording standing in while the live chain is read is asked for again, quietly, as the PCR table is (R83-002)
  const [tries, setTries] = useState(0);
  const waiting = !!name && !!c && c !== "error" && !!c.reading;
  useEffect(() => {
    if (!waiting || tries >= REREAD) return;
    let live = true;
    const t = window.setTimeout(() => {
      api<ChainFacts>(`/trade/positioning/chain?name=${name}&expiry=${expiry}`).then((d) => { if (live) { setC(d); setTries((n) => n + 1); } })
        .catch(() => live && setTries((n) => n + 1));
    }, 15000);
    return () => { live = false; window.clearTimeout(t); };
  }, [waiting, tries, name, expiry]);
  // the open chain again each minute while India trades, in place, for the index and expiry shown (LIVE-1)
  useMarketRefresh(["IN"], () => {
    api<ChainFacts>(`/trade/positioning/chain?name=${name}&expiry=${expiry}`).then((d) => setC((cur) => (cur && cur !== "error" && cur.name === d.name ? d : cur))).catch(() => undefined);
  }, !!c && c !== "error" && !c.reading);
  return { c, retry: () => setAgain((x) => x + 1) };
}

function Chain({ c, retry, names, name, expiry, mode, set, full, plan }: { c: ChainFacts | null | "error"; retry: () => void; names: string[]; name: string; expiry: string; mode: "oi" | "chg" | "vol";
  set: (p: Partial<PosView>) => void; full: boolean; plan: string }) {
  const hasChg = c && c !== "error" && c.rows.some((r) => r.call_chg != null || r.put_chg != null);
  type CR = ChainFacts["rows"][number];
  // contracts (lots), as the exchange's chain and the participant table count them; shares only when the lot isn't known (R7T-002)
  const unit = c && c !== "error" ? chainUnit(c) : "contracts";
  const rowCols: Column<CR>[] = c && c !== "error" ? [
    { key: "k", header: "Strike", rowHeader: true, cell: (r) => strike(r.strike) },
    { key: "co", header: "Call OI (contracts)", numeric: true, cell: (r) => contracts(r.call_oi) }, { key: "cc", header: "Change", numeric: true, cell: (r) => <Sgn v={r.call_chg} /> },
    { key: "cv", header: "Call volume", numeric: true, cell: (r) => contracts(r.call_vol) },
    { key: "po", header: "Put OI (contracts)", numeric: true, cell: (r) => contracts(r.put_oi) }, { key: "pc", header: "Change", numeric: true, cell: (r) => <Sgn v={r.put_chg} /> },
    { key: "pv", header: "Put volume", numeric: true, cell: (r) => contracts(r.put_vol) },
  ] : [];
  return (
    <Card id="pos-chain" label="Option chain facts">
      <CardHead title="Option chain facts" infoLabel="About the option chain facts"
        info="From the index's option chain: open interest by strike and its change since the last recording of the trading day before; the max-pain strike (where the open options would be worth the least in total at expiry); the strikes with the most call and put open interest; and the at-the-money implied volatility, worked out from the at-the-money call and put with Black's formula, the forward from put-call parity and no interest rate."
        actions={<>
          <ChipBar label="Index" value={name} onChange={(v) => set({ index: v })} options={names.map((x) => ({ value: x, label: x }))} />
          <Seg label="Expiry" value={expiry} onChange={(v) => set({ expiry: v })} options={[{ value: "current", label: "Nearest expiry" }, { value: "next", label: "Next" }]} />
        </>} />
      {c === null ? <Skeleton label={`Reading ${name}'s chain`} />
        : c === "error" ? <ErrorState title="The chain couldn't be read just now" action={{ label: "Try again", onClick: retry }}>Try again in a minute.</ErrorState>
        : !c.source ? (
          <div className="k-stack k-tight" data-testid="chain-empty">
            <p className="k-small k-muted">No live chain for {name} right now{c.recorded?.days ? ", and no recording from the last week." : ", and none recorded yet."}</p>
            <Source testId="chain-recorded">{recordedLine(name, c.recorded)}</Source>
          </div>
        )
        : (
          <div className="k-stack" data-testid="chain-facts">
            <div className="k-stack k-tight">
              <p className="k-small k-muted">
                Expiry {dayName(c.expiry)} · spot {strike(c.spot)} · {chainWithTime(c, istTime(c.as_of))}
              </p>
              <Source testId="chain-recorded">{recordedLine(name, c.recorded)}</Source>
            </div>
            <FactTable label="Option chain figures" itemHead="Figure" figureHead="Level" noteHead="What it is" rows={[
              { id: "pcr", k: "PCR (open interest)", v: ratio(c.pcr?.oi), n: [`${c.near_strikes ?? NEAR_STRIKES} strikes either side of the money`, `volume ${ratio(c.pcr?.vol)}`,
                strikesRead(c.strikes_counted, c.near_strikes, c.pcr_all, ratio)].filter(Boolean).join(" · ") },
              { id: "pain", k: "Max pain, near the money", v: strike(c.max_pain), n: chainCounts(c).maxPain },
              { id: "call", k: "Most call open interest", v: strike(c.top?.call?.strike), n: c.top?.call ? `${contracts(c.top.call.oi)} ${unit}` : undefined },
              { id: "put", k: "Most put open interest", v: strike(c.top?.put?.strike), n: c.top?.put ? `${contracts(c.top.put.oi)} ${unit}` : undefined },
              { id: "iv", k: atmIvLabel(c.atm, strike), v: c.atm_iv == null ? "–" : `${c.atm_iv.toFixed(2)}%`,
                n: `StratLab's model, from this chain's prices, ${istTime(c.as_of)}${!expiringToday(c) ? "" : c.atm_iv == null ? EXPIRED_IV : EXPIRING_IV}` },
              ivFact(c, full, plan),
            ]} />
            <div className="k-spread">
              <Seg label="Open interest or its change" value={mode} onChange={(v) => set({ at: v })} options={[{ value: "oi", label: "Open interest" }, { value: "chg", label: "Change" }, { value: "vol", label: "Volume" }]} />
              <Legend items={[{ label: "Calls", color: "var(--pos-call)" }, { label: "Puts", color: "var(--pos-put)" }]} />
            </div>
            {mode === "chg" && !hasChg ? (
              <p className="k-small k-muted">No recording of this expiry from the trading day before, so there's no change to show yet.</p>
            ) : (
              <StrikeChart rows={c.rows} mode={mode} spot={c.spot} unit={unit} label={`${name} ${mode === "oi" ? "open interest" : mode === "chg" ? "change in open interest" : "volume"} by strike, calls and puts, in ${unit}`} />
            )}
            <p className="k-note" data-testid="chain-unit">{unitLine(c)}</p>
            {oiBasis(c) && <p className="k-note" data-testid="chain-basis">{oiBasis(c)}</p>}
            {c.change_from && <p className="k-note">Change since the recording of {istTime(c.change_from)}.</p>}
            {/* every strike's figures on show under the chart (Release 241, owner: "every contract number and every filter below"); they were folded */}
            <DataTable csv={`option chain ${name}`} grid label={`${name} open interest, change and volume by strike, in ${unit}`} columns={rowCols} rows={[...c.rows].reverse()} rowKey={(r) => String(r.strike)}
              rowAttrs={(r): Record<string, string> => (r.strike === c.atm ? { "data-atm": "1" } : {})} />
            {/* the page's own note says the rest, once, at its foot (R66-006: the same sentence twice in a row) */}
            <p className="k-note">{chainCounts(c).note}</p>
          </div>
        )}
    </Card>
  );
}

/** A chain whose options expire today: its model IV runs away in their last hours (R64-002: 29.5% here beside 12.9% on the
 * India VIX card, which reads the next expiry that day). */
const expiringToday = (c: Pick<ChainFacts, "expiry">) => !!c.expiry && c.expiry.slice(0, 10) === istToday();
const EXPIRING_IV = ". These options expire today, so their IV runs high in their last hours; the India VIX card reads the next expiry's";
// after the close they have no time left, so no IV at all (R66-007: "–" under the live hours' reason at 15:35 IST)
const EXPIRED_IV = ". These options expired at today's close, so there is no time left to work out an IV from; pick the next expiry for one";

function ivFact(c: ChainFacts, full: boolean, plan: string): Fact {
  if (!full) return { id: "ivp", k: "IV percentile and rank", v: <Link to="/plans" className="link k-small">{plan} plan</Link>, n: "Over StratLab's recorded days" };
  const s = c.iv;
  // why there's none, in a whole sentence (R64-002: "Given for the nearest expiry only: the recorded days are its" with the
  // nearest expiry picked)
  const why = expiringToday(c) ? "Not given on the day these options expire: their last hours aren't comparable with the recorded days. Pick the next expiry for it."
    : "Given for the nearest expiry only, as the recorded days are that expiry's.";
  if (!s || s.percentile == null)
    return { id: "ivp", k: "IV percentile and rank", v: "–", n: s ? `${ivWait(s.days, s.need)} (${s.days} of ${s.need} so far; today is the day compared with them, so it isn't counted)` : why };
  return { id: "ivp", k: "IV percentile · rank", v: `${s.percentile.toFixed(0)} · ${s.rank == null ? "–" : s.rank.toFixed(0)}`,
    n: `Over ${s.days} recorded days (${s.low?.toFixed(1)}%–${s.high?.toFixed(1)}%)` };
}

/* ---------- history (Basic) ---------- */
const MEASURES: [string, string][] = [["fut_idx_net", "Index futures, net"], ["opt_idx_call_net", "Index calls, net"], ["opt_idx_put_net", "Index puts, net"],
  ["fut_stk_net", "Stock futures, net"], ["opt_stk_call_net", "Stock calls, net"], ["opt_stk_put_net", "Stock puts, net"]];
const SHARES: [string, string][] = [["fut_idx_long_pct", "Index futures"], ["fut_stk_long_pct", "Stock futures"]];
/** The stored history, all of it (the exchange's participant files go back years): the range is cut here, by the app's one range
 * control, so a choice answers at once and every chart in the card follows it. */
function useHistory<T extends { day: string }>(kind: string, name = "NIFTY", on = true) {
  const [d, setD] = useState<{ points: T[]; recorded?: Span } | null | "error">(null);
  useEffect(() => {
    if (!on) return;
    let live = true;
    api<{ points: T[]; recorded?: Span }>(`/trade/positioning/history?kind=${kind}&range=all&name=${name}`)
      .then((r) => { if (live) setD(r); }).catch(() => live && setD("error"));
    return () => { live = false; };
  }, [kind, name, on]);
  return d;
}

/** A chart with its title; with too few days to draw it is the title and one line saying why, not an empty box. */
function ChartBox({ title, children, empty, emptyText }: { title: string; children: ReactNode; empty: boolean; emptyText?: string }) {
  return (
    <div className="k-stack pos-chart">
      <h3 className="k-sub">{title}</h3>
      {empty ? <p className="k-note" data-testid="chart-empty">{emptyText ?? "Not enough days yet to draw."}</p> : children}
    </div>
  );
}

function History({ names, coverage, partsH, index }: { names: string[]; coverage?: Coverage; /** the participants' stored days, read once for the page */ partsH: { points: PartPoint[] } | null | "error"; /** the index the page is on */ index: string }) {
  const [who, setWho] = useState<PRow["id"]>("fii");
  const [measure, setMeasure] = useState("fut_idx_net");
  const [share, setShare] = useState("fut_idx_long_pct");
  const [name, setName] = useState(index);
  useEffect(() => setName(index), [index]);           // the page's index filter moves this chart too; its own chips then pick another
  const cashH = useHistory<CashPoint>("cash");
  const chainH = useHistory<ChainPoint>("chain", name);
  const partsAll = partsH && partsH !== "error" ? partsH.points : null;
  const times = useMemo(() => (partsAll ?? []).map((p) => p.day.slice(0, 10)), [partsAll]);
  const rng = useRange("positioning", times, "6m");           // the app's one range control; the six months it always opened on, when nothing else is remembered
  const parts = partsH && partsH !== "error" ? cutPoints(partsH.points, rng.value) : partsH;
  const cash = cashH && cashH !== "error" ? cutPoints(cashH.points, rng.value) : cashH;
  const chain = chainH && chainH !== "error" ? cutPoints(chainH.points, rng.value) : chainH;
  const label = (p: { day: string }[]) => p.map((x) => dayName(x.day));
  const days = (p: { day: string }[]) => p.map((x) => x.day.slice(0, 10));
  const mlabel = MEASURES.find(([k]) => k === measure)?.[1] ?? "";
  const slabel = SHARES.find(([k]) => k === share)?.[1] ?? "";
  const whoName = PARTICIPANTS.find(([k]) => k === who)?.[1] ?? "";
  return (
    <Card id="pos-history" label="History">
      <CardHead title="History" infoLabel="About the history"
        info="The days covered: the exchange's participant files from its archives and each evening since, the cash numbers from the day StratLab started reading them, and the option-chain facts from StratLab's own recordings (the nearest expiry with at least a day to go, over the 15 strikes either side of the money). A custom range can be any whole number of days, weeks, months or years up to the days stored."
        actions={<RangeChips chart="positioning" times={times} options={rng.options} value={rng.value} onChange={rng.pick} label="Time range" />} />
      {coverage && (
        <Source testId="history-source">
          Participant files: {spanLine(coverage.participants)}. Cash numbers: {spanLine(coverage.cash)}. Option chains: StratLab's own recordings, one summary a day.
        </Source>
      )}
      <ChipBar label="Participant" value={who} onChange={(v) => setWho(v as PRow["id"])} options={PARTICIPANTS.map(([value, label]) => ({ value, label }))} />
      {parts === null || cash === null ? <Skeleton label="Reading the history" />
        : parts === "error" || cash === "error" ? <ErrorState title="The history couldn't be read just now">Try again in a minute.</ErrorState>
        : (
          <div className="k-stack">
            <div className="k-two">
              <div className="k-stack">
                <Field label="Measure">{(id) => <Select id={id} value={measure} onChange={setMeasure} options={MEASURES.map(([value, label]) => ({ value, label }))} />}</Field>
                <ChartBox title={`${whoName}: ${mlabel.toLowerCase()} (contracts)`} empty={parts.length < 2}>
                  <LineChart lines={[{ values: parts.map((p) => p[who as "fii"]?.[measure] ?? null), color: "var(--pos-call)", width: 2, label: mlabel }]}
                    labels={label(parts)} times={days(parts)} sync="pos-history" ranges={false} format={signed} signedTip axisFormat={contractsShort} baseline={0} height={220}
                    ariaLabel={`${whoName} ${mlabel} by day`} />
                </ChartBox>
              </div>
              <div className="k-stack">
                <FieldGroup label="Long share of"><Seg label="Long share of" value={share} onChange={setShare} options={SHARES.map(([value, label]) => ({ value, label }))} /></FieldGroup>
                <ChartBox title={`${whoName}: ${slabel.toLowerCase()}, long share (% of long + short)`} empty={parts.length < 2}>
                  <LineChart lines={[{ values: parts.map((p) => p[who as "fii"]?.[share] ?? null), color: "var(--pos-call)", width: 2, label: "Long share" }]}
                    labels={label(parts)} times={days(parts)} sync="pos-history" ranges={false} format={(v) => `${v.toFixed(1)}% long · ${(100 - v).toFixed(1)}% short`}
                    axisFormat={(v) => `${v.toFixed(0)}%`} height={220} ariaLabel={`${whoName} ${slabel} long share by day`} />
                </ChartBox>
              </div>
            </div>
            <ChartBox title="Cash market, net (₹ cr)" empty={cash.length < 2}
              emptyText={`${cash.length ? "One day" : "No days"} so far: the exchange shows only its latest day, so this chart grows a day at a time from when StratLab started reading the numbers.`}>
              <LineChart lines={[{ values: cash.map((p) => p.fii), color: "var(--pos-call)", width: 2, label: "FII/FPI" },
                { values: cash.map((p) => p.dii), color: "var(--pos-put)", width: 2, label: "DII" }]}
                labels={label(cash)} times={days(cash)} sync="pos-history" ranges={false} legend format={(v) => crore(v, true)} signedTip axisFormat={(v) => crore(v)} baseline={0} height={200}
                ariaLabel="FII and DII net cash market flows by day" />
            </ChartBox>
            <div className="k-stack">
              <ChipBar label="Index for the chain history" value={name} onChange={setName} options={names.map((x) => ({ value: x, label: x }))} />
              {chain === null || chainH === null ? <Skeleton label={`Reading ${name}'s recorded days`} />
                : chain === "error" || chainH === "error" ? <p className="k-small k-muted">The recorded days couldn't be read.</p>
                : (
                  <>
                    <Source testId="chain-history-source">{recordedLine(name, chainH.recorded)} {historyBasis(chain)}</Source>
                    <div className="k-two">
                      <ChartBox title={`${name} PCR, near the money`} empty={chain.length < 2} emptyText={`Not enough recorded days of ${name} to draw yet.`}>
                        <LineChart lines={[{ values: chain.map((p) => p.pcr_oi), color: "var(--pos-call)", width: 2, label: "Open interest" },
                          { values: chain.map((p) => p.pcr_vol), color: "var(--pos-put)", width: 2, label: "Volume" }]}
                          labels={label(chain)} times={days(chain)} sync="pos-history" ranges={false} legend format={ratio} height={200} ariaLabel={`${name} put-call ratio by day`} />
                      </ChartBox>
                      <ChartBox title={`${name} ATM implied volatility (%)`} empty={chain.length < 2} emptyText={`Not enough recorded days of ${name} to draw yet.`}>
                        <LineChart lines={[{ values: chain.map((p) => p.atm_iv), color: "var(--pos-call)", width: 2, label: "ATM IV" }]}
                          labels={label(chain)} times={days(chain)} sync="pos-history" ranges={false} format={(v) => `${v.toFixed(1)}%`} height={200} ariaLabel={`${name} at-the-money IV by day`} />
                      </ChartBox>
                    </div>
                  </>
                )}
            </div>
          </div>
        )}
    </Card>
  );
}

function Locked({ plan, coverage }: { plan: string; coverage?: Coverage }) {
  return (
    <Card id="pos-history" testId="pos-locked" label="History">
      <CardHead title="History" />
      <p className="k-small k-muted">
        Charts of each participant's positions and long / short shares by day, the FII and DII cash flows, each index's PCR and ATM IV by day, and where today's IV sits among the recorded days, are on the {plan} plan.
        {coverage?.participants.days ? ` The participant history covers ${spanLine(coverage.participants)}.` : ""} Today's numbers above are on every plan.
      </p>
      <Link to="/plans" className="btn sm k-btn-end">See the {plan} plan</Link>
    </Card>
  );
}

export function PositioningPage() {
  const [s, setS] = useState<Summary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [again, setAgain] = useState(0);
  const [vix, setVix] = useState<Vix | null>(null);           // the India VIX card's own read, for the picture's figure
  const { view, set, reset, changed } = useViewState("positioning", POS_DEFAULT, POS_ALLOWED);
  useEffect(() => {
    setError(null);
    api<Summary>("/trade/positioning?pcr=false").then(setS).catch((e) => setError(e instanceof ApiError ? e.message : "The positioning numbers couldn't be read."));
  }, [again]);
  const index = s ? (s.names.includes(view.index) ? view.index : s.names[0] ?? "NIFTY") : null;
  const { c, retry } = useChain(index, view.expiry);
  const partsH = useHistory<PartPoint>("participants", undefined, !!s?.full);
  const seg = view.seg as Segment, kind = view.kind as "oi" | "vol", at = view.at as "oi" | "chg" | "vol";
  return (
    <div className="k-page">
      <PageHeader eyebrow="Trade · F&O desk" title="Positioning"
        lede="Who holds index and stock futures and options, FII and DII cash flows, India VIX, and what the index option chains show. The exchange's numbers as published: facts, not advice."
        actions={<PosTabs />} />
      {error ? <ErrorState title="The positioning numbers couldn't be read" action={{ label: "Try again", onClick: () => setAgain((x) => x + 1) }}>{error}</ErrorState>
        : !s ? <Card><Skeleton label="Reading the newest numbers" /></Card>
        : (
          <>
            <FilterBar label="What the page shows" changed={changed} onReset={reset}>
              <Pick label="Contracts on" value={seg} fallback="idx" onChange={(v) => set({ seg: v })} options={[{ value: "idx", label: "Indices" }, { value: "stk", label: "Stocks" }]} />
              <Pick label="Count" value={kind} fallback="oi" onChange={(v) => set({ kind: v })} options={[{ value: "oi", label: "Open at the close" }, { value: "vol", label: "Traded that day" }]} />
              <Pick label="Option chain" value={index!} fallback={s.names[0]} onChange={(v) => set({ index: v })} options={s.names.map((x) => ({ value: x, label: x }))} />
              <Pick label="Expiry of the chain" value={view.expiry} fallback="current" onChange={(v) => set({ expiry: v })} options={[{ value: "current", label: "Nearest" }, { value: "next", label: "Next" }]} />
              <Pick label="At each strike" value={at} fallback="oi" onChange={(v) => set({ at: v })} options={[{ value: "oi", label: "Open interest" }, { value: "chg", label: "Change in a day" }, { value: "vol", label: "Volume" }]} />
            </FilterBar>
            <PositionPicture s={s} history={!s.full ? "none" : partsH === null || partsH === "error" ? partsH : partsH.points} chain={c} vix={vix} view={{ ...view, index: index! }} set={set} />
            <Participants s={s} seg={seg} kind={kind} onSeg={(v) => set({ seg: v })} onKind={(v) => set({ kind: v })} />
            <VixPanel onRead={setVix} />
            {/* one under the other, not side by side: the cash card is short and the PCR table about twice as tall, which left
                half the row empty (MO-4b) */}
            <Cash s={s} />
            <PcrTable coverage={s.coverage} />
            {s.full ? <History names={s.names} coverage={s.coverage} partsH={partsH} index={index!} /> : <Locked plan={s.plan_needed} coverage={s.coverage} />}
            <Chain c={c} retry={retry} names={s.names} name={index!} expiry={view.expiry} mode={at} set={set} full={s.full} plan={s.plan_needed} />
            <p className="k-note">{s.note}</p>
          </>
        )}
    </div>
  );
}

export default PositioningPage;
