import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ApiError } from "../lib/api";
import { eyebrowOf } from "../lib/eyebrow";
import { inr, inrCompact, dateOnceIn } from "../lib/format";
import { dayText, desksApi, plainPct, sharesShort, statusText, type DeskStatus, type LendMarketRow, type LendRow, type LendTable } from "../lib/stockDesks";
import { COSTLY, feeAt, feeEnd, FEES, feeTicks, filterLent, lendDays, LEND_FILTERS, lendHeadline, LEND_PERIODS, lendPeriods, LEND_SORTS, LEND_VIEW, mineOf, orderLent, PAID, SHARES, TRADES, VALUES, WHOSE, worthOf } from "../lib/lendView";
import { periodCustom } from "../lib/periods";
import { TYPED, useViewState } from "../lib/viewState";
import { Earlier } from "../components/Earlier";
import { LineChart } from "../components/Charts";
import { Behind, BehindPart, CalmHead, ColumnPick, customLabel, filterChips, FilterBar, holdsOf, HowMade, Key, Pick, PictureWait, shownColumns, Spread, ViewControls, type SpreadItem } from "../components/viz";
import { Card, CardHead, ChartFrame, DataTable, EmptyState, ErrorState, FactTable, Field, Skeleton, StockPicker, usePhone, useRange, type Column } from "../components/kit";
import { BoxRow } from "../components/kit/blocks";
import { BarCell } from "../components/invest/BarCell";
import { EvenGrid } from "../components/invest/EvenGrid";
import { Figures } from "../components/invest/Figures";

/* /invest/stock-lending: what lending fees traded on the exchange's SLB segment (the picture leads since Release 241): every share lent as a circle by its fee a
 * year, over the newest day or any days kept; the reader's own holdings and watchlist marked in it, named under it and listed whole; and any stock looked up
 * day by day. Past traded fees with dates, never "you can earn"; StratLab doesn't arrange lending. */

type Trade = NonNullable<LendRow["trades"]>[number];
const range = (lo: number | null, hi: number | null) => (lo == null ? "–" : lo === hi ? plainPct(lo, 2) : `${plainPct(lo, 2)} to ${plainPct(hi, 2)}`);

function eligibleText(r: LendRow) {
  return r.eligible == null ? "Not known yet" : r.eligible ? "Eligible" : "Not on the lending list";
}

const tradeColumns: Column<Trade>[] = [
  { key: "day", header: "Day", rowHeader: true, cell: (t) => dayText(t.day) },
  { key: "end", header: "Series ends", cell: (t) => dayText(t.expiry) },
  { key: "fee", header: "Fee a share", numeric: true, cell: (t) => inr(t.fee, 2) },
  { key: "ann", header: "A year, of the price", numeric: true,
    info: "The day's average fee per share as a percent of that day's closing price, over the calendar days the series had left, scaled to a year.", cell: (t) => plainPct(t.ann, 2) },
  { key: "sh", header: "Shares lent", numeric: true, cell: (t) => sharesShort(t.shares) },
  { key: "n", header: "Trades", numeric: true, cell: (t) => t.trades },
];

/** One share's own view: the fees of the last 30 and 90 days and of the days the page is over, each day drawn, each trade listed. */
function OneStock({ symbol, days, name }: { symbol: string; days: { from: string; to: string } | null; /** the period in words, when its own line is wanted */ name: string }) {
  const [d, setD] = useState<(LendRow & { status: DeskStatus; note: string }) | null>(null);
  const [error, setError] = useState<string | null>(null), [tries, setTries] = useState(0);
  useEffect(() => {
    let live = true;
    desksApi.lend(symbol, days).then((x) => { if (live) { setD(x); setError(null); } }).catch((e) => live && setError(e instanceof ApiError ? e.message : "That stock couldn't be read."));
    return () => { live = false; };
  }, [symbol, days?.from, days?.to, tries]); // eslint-disable-line react-hooks/exhaustive-deps
  const hist = useMemo(() => (d?.history ?? []).filter((h) => h.ann != null), [d]);
  const times = useMemo(() => hist.map((h) => h.day), [hist]);
  const rng = useRange("slb-fee", times);
  const shown = hist.slice(rng.from);
  const cut = d?.as_of ? new Date(new Date(d.as_of).getTime() - 30 * 864e5).toISOString().slice(0, 10) : "";
  const recent = (d?.trades ?? []).filter((t) => t.day > cut), older = (d?.trades ?? []).filter((t) => t.day <= cut);
  const far = !!d?.as_of && older.some((t) => t.day <= new Date(new Date(d.as_of!).getTime() - 90 * 864e5).toISOString().slice(0, 10));
  const table = (rows: Trade[], label: string) => <DataTable label={label} rows={rows} rowKey={(t) => `${t.day}-${t.series}-${t.expiry}-${t.fee}`} columns={tradeColumns} />;
  return (
    <Card id="slb-one">
      <CardHead title={`${symbol}: lending fees that traded`} />
      {error ? <ErrorState title="That stock couldn't be read" action={{ label: "Try again", onClick: () => { setError(null); setTries((n) => n + 1); } }}>{error}</ErrorState> : !d ? <Skeleton label={`Reading ${symbol}`} lines={3} /> : (
        <>
          <p className="k-small">{eligibleText(d)}{d.eligible_as_of ? ` (the exchange's list of ${dayText(d.eligible_as_of)})` : ""}.
            {" "}{d.summaries.map((s) => `${s.traded_days} of the last ${s.days} days had trades`).join("; ")}.</p>
          <FactTable label={`${symbol}'s lending fee over the last days`} itemHead="Period" figureHead="Fee a year, of the price" noteHead="Lent"
            rows={[...(d.own && name ? [{ id: "own", k: name, v: range(d.own.ann_low, d.own.ann_high), n: `${sharesShort(d.own.shares)} shares lent on ${d.own.traded_days} day${d.own.traded_days === 1 ? "" : "s"}` }] : []), ...d.summaries.map((s) => ({ id: String(s.days), k: `Last ${s.days} days`, v: s.ann_avg == null ? range(s.ann_low, s.ann_high) : <>{range(s.ann_low, s.ann_high)}<span className="k-sub-line">{plainPct(s.ann_avg, 2)} on average, by the shares lent</span></>, n: `${sharesShort(s.shares)} shares lent${s.fee_paid ? `, ${inr(s.fee_paid)} paid` : ""}` }))]} />
          {hist.length >= 3 && (
            <ChartFrame title="The fee a year, by day" info="Each day with lending trades: the fee per share the day's trades paid, as a percent of that day's closing price, scaled to a year. Days with no trades are not drawn."
              ranges={rng.options} range={rng.value} onRange={rng.pick} rangeFor={{ chart: "slb-fee", times }}
              table={{ label: `${symbol}'s lending fee by day`, rows: [...shown].reverse(), rowKey: (h) => h.day,
                columns: [{ key: "d", header: "Day", rowHeader: true, cell: (h) => dayText(h.day) }, { key: "a", header: "A year, of the price", numeric: true, cell: (h) => plainPct(h.ann, 2) },
                  { key: "s", header: "Shares lent", numeric: true, cell: (h) => sharesShort(h.shares) }, { key: "f", header: "Fee paid", numeric: true, cell: (h) => inr(h.fee_paid, 2) }] }}>
              <LineChart lines={[{ values: shown.map((h) => h.ann), color: "var(--pos-call)", width: 2, label: "Fee a year" }]} labels={shown.map((h) => dayText(h.day))} times={shown.map((h) => h.day)}
                ranges={false} table={false} format={(v) => plainPct(v, 2)} axisFormat={(v) => `${v.toFixed(1)}%`} height={180} ariaLabel={`${symbol}'s lending fee a year, by day`} />
            </ChartFrame>
          )}
          {!d.trades?.length ? <EmptyState title={`No lending traded in ${symbol} in the last 90 days.`}>Nothing to list for this stock yet.</EmptyState> : (
            <>
              {recent.length ? table(recent, `${symbol} lending in the last 30 days`) : <p className="k-small k-muted">No lending in the last 30 days.</p>}
              <Earlier label={far ? "31 days ago and before" : "31 to 90 days ago"} count={older.length}>{table(older, far ? `${symbol} lending 31 days ago and before` : `${symbol} lending 31 to 90 days ago`)}</Earlier>
            </>
          )}
        </>
      )}
    </Card>
  );
}

/** The reader's newest fee over the days shown, or over the last 90. */
const newest = (r: LendRow) => r.own?.last ?? r.summaries[1]?.last ?? null;
const hold = (r: LendRow) => (r.held ? (r.qty ? `You hold ${r.qty.toLocaleString("en-IN")}` : "You hold it") : "Watchlist");
const MARKET_EXTRA = ["days", "lo", "hi", "price", "series", "whose"], MINE_EXTRA = ["qty", "fee", "onmine", "paid", "avg"];

export function StockLendingPage() {
  const [params, setParams] = useSearchParams(), phone = usePhone();
  const { view: f, set, reset } = useViewState("slb", LEND_VIEW, { p: LEND_PERIODS, who: WHOSE.map((o) => o.value), fee: [...FEES.map((o) => o.value), TYPED], value: [...VALUES.map((o) => o.value), TYPED], shares: [...SHARES.map((o) => o.value), TYPED],
    paid: [...PAID.map((o) => o.value), TYPED], trades: [...TRADES.map((o) => o.value), TYPED], sort: LEND_SORTS.map((o) => o.value) }, ["s"]);
  const pick = f.s.toUpperCase();
  const [t, setT] = useState<LendTable | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tries, setTries] = useState(0);
  const [over, setOver] = useState<{ key: string; t: LendTable | null; why: string | null } | null>(null);
  useEffect(() => {
    setError(null);
    desksApi.lending().then(setT).catch((e) => setError(e instanceof ApiError ? e.message : "The lending fees couldn't be read."));
  }, [tries]);
  // the newest day comes with the page; any other days are asked for on their own
  const held = { first: t?.status.first ?? null, last: t?.status.as_of ?? null }, days = lendDays(f.p, held), key = t && days ? `${days.from}:${days.to}` : "";
  useEffect(() => {
    if (!key) return;
    let live = true;
    const [from, to] = key.split(":");
    desksApi.lending({ from, to }).then((x) => live && setOver({ key, t: x, why: null })).catch((e) => live && setOver({ key, t: null, why: e instanceof ApiError ? e.message : "Those days couldn't be read just now." }));
    return () => { live = false; };
  }, [key]);
  const own = key && over?.key === key ? over : null, wait = !!key && !own, v = own?.t ?? t, m = v?.market ?? null, many = !!own?.t;
  const periods = lendPeriods(held), name = many ? periods.find((o) => o.value === f.p)?.label ?? customLabel(f.p) : m ? dayText(m.day) : "";
  const during = !many ? `on ${name}` : f.p === "all" ? `from ${dayText(m?.from)} to ${dayText(m?.day)}` : /^\d+$/.test(f.p) ? `in the last ${f.p} days` : `from ${name}`;

  // the 30 and 90 days have their own columns and lines already
  const told = f.p === "30" || f.p === "90";

  const mine = useMemo(() => mineOf(v?.rows ?? []), [v]);
  const rows = useMemo(() => orderLent(filterLent(m?.rows ?? [], f, mine), f.sort), [m, f, mine]);
  const yours = useMemo(() => (v?.rows ?? []).filter((r) => !f.who || f.who === "mine" || (f.who === "held" ? r.held : r.watched)), [v, f.who]);
  const lent = yours.filter((r) => newest(r)), here = params.toString();
  const open = (s: string) => { setParams((was) => { const p = new URLSearchParams(was); p.set("s", s); return p; }); window.scrollTo({ top: 0 }); };
  const link = (s: string) => <a className="link" href={`?s=${s}`} onClick={(e) => { e.preventDefault(); open(s); }}><b>{s}</b></a>;

  const items = useMemo((): SpreadItem[] => rows.flatMap((r) => {
    const to = new URLSearchParams(here), me = mine.get(r.symbol);
    if (r.ann == null) return [];
    to.set("s", r.symbol);
    return [{ id: r.symbol, at: feeAt(r.ann), size: worthOf(r) ?? 0.01, name: r.symbol, short: r.symbol, tone: me ? "gold" as const : r.ann >= COSTLY ? "orange" as const : "blue" as const, href: `/invest/stock-lending?${to}`,
      facts: [`${plainPct(r.ann, 2)} a year, of the price`, ...(r.days && r.days > 1 && r.ann_low != null ? [`${range(r.ann_low, r.ann_high ?? null)} over ${r.days} days with trades`] : []), `${sharesShort(r.shares)} shares lent${worthOf(r) ? `, worth ${inrCompact(worthOf(r))}` : ""}`, `Fee paid ${inr(r.fee_paid, 2)} in ${r.trades.toLocaleString("en-IN")} trade${r.trades === 1 ? "" : "s"}`, ...(me ? [hold(me)] : [])] }];
  }), [rows, mine, here]);
  const end = feeEnd(items.map((x) => Math.pow(10, x.at) - 1)), unpriced = rows.length - items.length, worth = rows.reduce((n, r) => n + (worthOf(r) ?? 0), 0), top = orderLent(rows.filter((r) => r.ann != null), "fee").slice(0, 3);

  const dearest = Math.max(1, ...rows.map((r) => r.ann ?? 0));
  const cols: Column<LendMarketRow>[] = [
    { key: "s", header: "Stock", rowHeader: true, sortValue: (r) => r.symbol, csv: (r) => r.symbol, cell: (r) => link(r.symbol) },
    { key: "sh", header: "Shares lent", numeric: true, cell: (r) => sharesShort(r.shares), sortValue: (r) => r.shares, csv: (r) => r.shares },
    { key: "v", header: "Worth", numeric: true, info: "The shares lent times that day's closing price.", cell: (r) => (worthOf(r) == null ? "–" : inrCompact(worthOf(r))), sortValue: worthOf, csv: worthOf, csvHeader: "Worth at the close (₹)" },
    { key: "a", header: "A year, of the price", numeric: true, info: "The fee per share, weighted by the shares lent, as a percent of the closing price over the days the series had left, scaled to a year.", cell: (r) => <BarCell pct={r.ann == null ? null : r.ann / dearest * 100} tint={(r.ann ?? 0) >= COSTLY ? "orange" : "blue"}>{plainPct(r.ann, 2)}</BarCell>, sortValue: (r) => r.ann, csv: (r) => r.ann, csvHeader: "Fee a year (% of the price)" },
    { key: "f", header: "Fee paid", numeric: true, cell: (r) => inr(r.fee_paid, 2), sortValue: (r) => r.fee_paid, csv: (r) => r.fee_paid, csvHeader: "Fee paid (₹)" },
    { key: "t", header: "Trades", numeric: true, cell: (r) => r.trades },
    ...(many ? [{ key: "days", header: "Days with trades", numeric: true, cell: (r: LendMarketRow) => r.days ?? "–" }, { key: "lo", header: "Lowest fee", numeric: true, cell: (r: LendMarketRow) => plainPct(r.ann_low, 2), sortValue: (r: LendMarketRow) => r.ann_low ?? null, csv: (r: LendMarketRow) => r.ann_low ?? null, csvHeader: "Lowest fee a year (%)" },
      { key: "hi", header: "Highest fee", numeric: true, cell: (r: LendMarketRow) => plainPct(r.ann_high, 2), sortValue: (r: LendMarketRow) => r.ann_high ?? null, csv: (r: LendMarketRow) => r.ann_high ?? null, csvHeader: "Highest fee a year (%)" }] satisfies Column<LendMarketRow>[] : []),
    { key: "price", header: "Close", numeric: true, cell: (r) => (r.price == null ? "–" : inr(r.price, 2)), sortValue: (r) => r.price, csv: (r) => r.price, csvHeader: "Close (₹)" },
    { key: "series", header: "Series traded", numeric: true, info: "How many series, each named for the month it ends, had trades.", cell: (r) => r.series },
    { key: "whose", header: "Yours", cell: (r) => { const me = mine.get(r.symbol); return me ? hold(me) : "–"; } },
  ];
  const myCols: Column<LendRow>[] = [
    { key: "s", header: "Stock", rowHeader: true, sortValue: (r) => r.symbol, csv: (r) => r.symbol, cell: (r) => <>{link(r.symbol)}<span className="k-sub-line">{r.held ? "You hold it" : "Watchlist"}</span></> },
    { key: "whose", header: "Yours by", csvOnly: true, cell: (r) => (r.held ? "Holding" : "Watchlist"), csv: (r) => (r.held ? "Holding" : "Watchlist") },
    { key: "l", header: "Lending list", cell: (r) => eligibleText(r) },
    ...(many && !told ? [{ key: "own", header: name, numeric: true, info: "The lowest and the highest fee traded in the days the page is over, each as a percent of the price over a year.", sortValue: (r: LendRow) => r.own?.ann_high ?? null, csv: (r: LendRow) => r.own?.ann_avg ?? null, csvHeader: `Average fee a year, ${name} (%)`,
      cell: (r: LendRow) => (r.own?.ann_low != null ? <>{range(r.own.ann_low, r.own.ann_high)}<span className="k-sub-line">{sharesShort(r.own.shares)} lent on {r.own.traded_days} day{r.own.traded_days === 1 ? "" : "s"}</span></> : "–") }] satisfies Column<LendRow>[] : []),
    { key: "d", header: "Days with trades", numeric: true, info: "How many of the last 30 days, and of the last 90 days, had at least one lending trade in this stock.", sortValue: (r) => r.summaries[0]?.traded_days ?? null, csv: (r) => r.summaries[0]?.traded_days ?? null, csvHeader: "Days with trades in 30",
      cell: (r) => <>{r.summaries[0] ? `${r.summaries[0].traded_days} of 30 days` : "–"}<span className="k-sub-line">{r.summaries[1] ? `${r.summaries[1].traded_days} of 90 days` : ""}</span></> },
    { key: "a", header: "A year, last 30 days", numeric: true, info: "The lowest and the highest fee traded in the last 30 days, each as a percent of the price over a year.", sortValue: (r) => r.summaries[0]?.ann_high ?? null, csv: (r) => (r.summaries[0]?.ann_low != null ? range(r.summaries[0].ann_low, r.summaries[0].ann_high) : ""),
      cell: (r) => (r.summaries[0] && r.summaries[0].ann_low != null ? <>{range(r.summaries[0].ann_low, r.summaries[0].ann_high)}<span className="k-sub-line">lowest to highest, a year</span></> : "–") },   // no caption under a dash (VR1-115)
    { key: "n", header: "Newest trade", numeric: true, sortValue: (r) => r.summaries[1]?.last?.ann ?? null, csv: (r) => r.summaries[1]?.last?.ann ?? null, csvHeader: "Newest fee a year (%)",
      cell: (r) => { const l = r.summaries[1]?.last; return l ? <>{plainPct(l.ann, 2)}<span className="k-sub-line">{dayText(l.day)}</span></> : <span className="k-muted">None in 90 days</span>; } },
    { key: "sh", header: "Shares lent, 30 days", numeric: true, cell: (r) => (r.summaries[0] ? sharesShort(r.summaries[0].shares) : "–"), sortValue: (r) => r.summaries[0]?.shares ?? null, csv: (r) => r.summaries[0]?.shares ?? null },
    { key: "qty", header: "Shares you hold", numeric: true, cell: (r) => (r.qty ? r.qty.toLocaleString("en-IN") : "–"), sortValue: (r) => r.qty ?? null, csv: (r) => r.qty ?? null },
    { key: "fee", header: "Newest fee a share", numeric: true, cell: (r) => inr(newest(r)?.fee, 2), sortValue: (r) => newest(r)?.fee ?? null, csv: (r) => newest(r)?.fee ?? null, csvHeader: "Newest fee a share (₹)" },
    { key: "onmine", header: "That fee times your shares", numeric: true, info: "The newest traded fee a share times the shares in My Holdings: arithmetic on a past trade, not what lending them would fetch.", cell: (r) => { const l = newest(r); return l?.fee != null && r.qty ? inr(l.fee * r.qty, 2) : "–"; },
      sortValue: (r) => { const l = newest(r); return l?.fee != null && r.qty ? l.fee * r.qty : null; }, csv: (r) => { const l = newest(r); return l?.fee != null && r.qty ? Number((l.fee * r.qty).toFixed(2)) : null; }, csvHeader: "That fee times your shares (₹)" },
    { key: "paid", header: "Fee paid, 90 days", numeric: true, cell: (r) => (r.summaries[1]?.fee_paid ? inr(r.summaries[1].fee_paid, 2) : "–"), sortValue: (r) => r.summaries[1]?.fee_paid ?? null, csv: (r) => r.summaries[1]?.fee_paid ?? null, csvHeader: "Fee paid in 90 days (₹)" },
    { key: "avg", header: "Average a year, 90 days", numeric: true, cell: (r) => plainPct(r.summaries[1]?.ann_avg, 2), sortValue: (r) => r.summaries[1]?.ann_avg ?? null, csv: (r) => r.summaries[1]?.ann_avg ?? null, csvHeader: "Average fee a year, 90 days (%)" },
  ];

  const off = (k: (typeof LEND_FILTERS)[number]) => () => set({ [k]: LEND_VIEW[k] }), clear = () => reset([...LEND_FILTERS]);
  const chips = filterChips([{ label: "Its own view", value: pick, onRemove: off("s") }, { label: "Period", value: f.p, fallback: "day", options: periods, onRemove: off("p") }, { label: "Whose", value: f.who, options: WHOSE, onRemove: off("who") }, { label: "Fee", value: f.fee, options: FEES, unit: "% a year", onRemove: off("fee") },
    { label: "Money lent", value: f.value, options: VALUES, unit: "₹ cr", onRemove: off("value") }, { label: "Shares lent", value: f.shares, options: SHARES, onRemove: off("shares") }, { label: "Fee paid", value: f.paid, options: PAID, unit: "₹ lakh", onRemove: off("paid") }, { label: "Trades", value: f.trades, options: TRADES, onRemove: off("trades") }]);
  const all = m?.rows ?? [], ends = { fee: holdsOf(all.map((r) => r.ann)), value: holdsOf(all.map((r) => { const w = worthOf(r); return w == null ? null : w / 1e7; })), shares: holdsOf(all.map((r) => r.shares)), paid: holdsOf(all.map((r) => r.fee_paid / 1e5)), trades: holdsOf(all.map((r) => r.trades)) };
  const narrowed = rows.length < all.length;
  return (
    <div className="k-page slb-page">
      <CalmHead eyebrow={eyebrowOf("/invest/stock-lending")} title={rows.length ? lendHeadline(rows, during) : "Stock lending fees"} label="Stock lending fees" asOf={dateOnceIn(t ?? error, t?.status.as_of)}
        info={<>The fees that lending shares actually fetched on the exchange's SLB segment: past traded fees with their dates, and how often anything traded at all. People borrow a share to deliver one they don't own, so a high fee means many want to borrow it, or few lend it.{t ? ` ${t.note} Source: ${t.source}.` : ""}</>} infoLabel="Where the numbers come from" />
      <FilterBar onReset={clear} chips={chips} moreSet={[f.shares, f.paid, f.trades].filter(Boolean).length} more={[{ name: "What was lent", children: <>
        <Pick label="Shares lent" value={f.shares} fallback="" onChange={(x) => set({ shares: x })} options={SHARES} custom={{ kind: "range", step: 1, ...ends.shares }} />
        <Pick label="Fee paid" value={f.paid} fallback="" onChange={(x) => set({ paid: x })} options={PAID} custom={{ kind: "range", unit: "₹ lakh", ...ends.paid }} />
        <Pick label="Trades" value={f.trades} fallback="" onChange={(x) => set({ trades: x })} options={TRADES} custom={{ kind: "range", step: 1, ...ends.trades }} /></> }]}>
        <Field label="Look up a stock">{(id) => <StockPicker id={id} value={pick} placeholder="Any stock's fees" onPick={(s) => open(s)} />}</Field>
        <Pick label="Period" value={f.p} fallback="day" onChange={(x) => set({ p: x })} options={periods} custom={periodCustom(held.first && held.last ? [held.first, held.last] : null)} />
        <Pick label="Whose" value={f.who} fallback="" onChange={(x) => set({ who: x })} options={WHOSE} />
        <Pick label="Fee" value={f.fee} fallback="" onChange={(x) => set({ fee: x })} options={FEES} custom={{ kind: "range", unit: "% a year", ...ends.fee }} />
        <Pick label="Money lent" value={f.value} fallback="" onChange={(x) => set({ value: x })} options={VALUES} custom={{ kind: "range", unit: "₹ cr", ...ends.value }} />
      </FilterBar>
      {own?.why && <p className="k-note" role="status">{own.why}</p>}
      {pick && <OneStock key={pick} symbol={pick} days={days} name={told ? "" : periods.find((o) => o.value === f.p)?.label ?? customLabel(f.p)} />}
      {error ? <ErrorState title="The lending fees couldn't be read" action={{ label: "Try again", onClick: () => setTries((n) => n + 1) }}>{error}</ErrorState>
        : !t || wait ? <Card className="viz-card"><div className="viz-part"><PictureWait high={phone ? 460 : 420} label="Reading the lending fees" /></div></Card> : (
        <Card className="viz-card inv-board" label="Every share lent, by its fee a year" testId="slb-market">
          <div className="viz-part">
            {items.length > 0 ? (<>
              <header className="viz-headline"><h2>Every share lent {during}, by the fee a year</h2><span className="k-note">the scale stretches near zero</span></header>
              <Spread items={items} min={0} max={feeAt(end)} ticks={feeTicks(end)} height={phone ? 320 : 330} big={phone ? 38 : 60} small={phone ? 3.2 : 4.5} label={`${items.length} shares lent ${during}, by their fee a year. The list below has every one.`} />
              <Key items={[{ tone: "blue", text: `Under ${COSTLY}% a year` }, ...(items.some((x) => x.tone === "orange") ? [{ tone: "orange" as const, text: `${COSTLY}% or more` }] : []), ...(items.some((x) => x.tone === "gold") ? [{ tone: "gold" as const, text: "Yours" }] : [])]}>A bigger circle had more money lent</Key>
              {unpriced > 0 && <p className="k-note">{unpriced} more ha{unpriced === 1 ? "s" : "ve"} no yearly fee and {unpriced === 1 ? "is" : "are"} in the list only.</p>}
            </>) : <EmptyState title={all.length ? "No share lent matches these filters" : "No lending traded on those days"} action={chips.length ? { label: "Clear filters", onClick: clear } : undefined}>{all.length ? "Try a wider range, or every share." : "Try more days."}</EmptyState>}
          </div>
          {rows.length > 0 && <Figures label="The lending in figures" figures={[{ label: "Shares lent", icon: "bank" as const, tint: "blue" as const, value: rows.length.toLocaleString("en-IN"), note: rows.length === 1 ? "company" : "companies" }, { label: "Worth", value: worth ? inrCompact(worth) : "–", note: many ? "at each day's close" : "at the close" },
            { label: "Fees paid", value: inrCompact(rows.reduce((n, r) => n + r.fee_paid, 0)), note: `${rows.reduce((n, r) => n + r.trades, 0).toLocaleString("en-IN")} trades` },
            ...top.map((r) => ({ label: r.symbol, value: plainPct(r.ann), note: "a year, among the dearest", icon: "pulse" as const, tint: "orange" as const, tone: (r.ann ?? 0) >= COSTLY ? "due" as const : undefined }))]} />}
          <div className="viz-part" data-testid="slb-yours">
            <div className="viz-headline"><h2>Your shares</h2><span className="k-note">{lent.length > 0 ? `${lent.length} of ${yours.length} you hold or watch had lending trades in 90 days` : "what lending them fetched"}</span></div>
            {!v?.rows.length ? <p className="k-small">No Indian stocks to show yet. Add them to <Link className="link" to="/holdings">My Holdings</Link> or <Link className="link" to="/research/watchlist">your watchlist</Link>, or look one up above.</p>
              : !lent.length ? <p className="k-small">No lending traded in {yours.length ? "your" : "those"} stocks in the last 90 days. {yours.length > 0 && "The list below has each one."}</p>
              : <EvenGrid cols={3} label="Your shares that were lent">{[...lent.slice(0, 8).map((r) => { const l = newest(r)!; return <div className="gap-card" key={r.symbol} data-id={r.symbol}><BoxRow icon="bank" tint="blue" name={r.symbol} onOpen={() => open(r.symbol)} value={plainPct(l.ann, 2)} under="a year">{hold(r)}, {dayText(l.day)}, {inr(l.fee, 2)} a share</BoxRow></div>; }),
                <BoxRow key="add" icon="search" tint="grey" dashed name="Add a stock" to="/research/watchlist">to your watchlist, or look one up above</BoxRow>]}</EvenGrid>}
          </div>
        </Card>)}
      {t && !error && <Behind page="slb" rows={[
        yours.length > 0 && { id: "mine", icon: "people", tint: "blue", testId: "slb-mine", name: "Your holdings and watchlist", count: yours.length, what: "on the lending list or not, days with trades, the range of fees, the newest one",
          csv: { name: "lending fees for your stocks", label: "Lending fees for your stocks", columns: myCols, rows: yours }, body: () => (
            <BehindPart label="Your holdings and watchlist" tools={<ColumnPick all={myCols} value={f.mycols} extra={MINE_EXTRA} onChange={(x) => set({ mycols: x })} />}>
              <DataTable stack label="Lending fees for your stocks" rows={yours} rowKey={(r) => r.symbol} rowAttrs={(r) => ({ "data-stock": r.symbol })} columns={shownColumns(myCols, f.mycols, MINE_EXTRA)} />
            </BehindPart>) },
        rows.length > 0 && { id: "market", open: "wide", testId: "slb-list", name: narrowed ? "The shares these filters leave" : many ? `Every share lent, ${name}` : `Every share lent on ${name}`, count: rows.length, what: "shares lent and their worth, the fee a year, the fee paid, trades",
          csv: { name: `stock lending ${m!.from ? `${m!.from} to ` : ""}${m!.day}`, label: "Lending across the market", columns: cols, rows }, body: () => (
            <BehindPart label="Every share lent" tools={<ViewControls label="The list's order and columns"><Pick label="Order" value={f.sort} fallback="shares" onChange={(x) => set({ sort: x })} options={LEND_SORTS} /><ColumnPick all={cols} value={f.cols} extra={MARKET_EXTRA} onChange={(x) => set({ cols: x })} /></ViewControls>}>
              <DataTable stack label={many ? `Lending, ${name}` : `Lending on ${name}`} rows={rows} rowKey={(r) => r.symbol} rowAttrs={(r) => ({ "data-stock": r.symbol })} columns={shownColumns(cols, f.cols, MARKET_EXTRA)} />
              <p className="k-note">A fee from a few trades can be far from what lending fetches on other days.</p>
            </BehindPart>) },
        // a heading over plain prose for each point, not four columns of bold body text (DF-022)
        { id: "how", icon: "wallet", tint: "green", testId: "slb-how", name: "How lending works", what: "the series, dividends, recall, tax and the session", body: () => <FactTable label="How the lending fee works" itemHead="Point" figureHead="What it says" rows={t.facts.map((x) => ({ id: x.title, k: x.title, v: x.text }))} /> },
        { id: "made", name: "How these figures are made", what: "the file they come from and the days kept", body: () => (
          <HowMade><p className="k-note" data-testid="slb-status">{statusText(t.status, "the exchange's daily lending file")}</p><p className="k-note">{t.note} Source: {t.source}.</p>
            <p className="k-note">A fee a year is the average fee a share the trades paid, as a percent of that day's closing price, over the days the series had left, scaled to a year; several days or series are weighted by the shares lent.{held.first ? ` Every day since ${dayText(held.first)} is kept, so any two days from then on can be typed.` : ""}</p></HowMade>) }]} />}
      {t && t.status.status !== "ok" && t.status.reason && <p className="k-note" role="status">{t.status.reason}</p>}
      <p className="k-note">Past fees, not what lending would fetch now. Lending goes through an approved intermediary, usually your broker; StratLab doesn't arrange it.</p>
    </div>
  );
}

export default StockLendingPage;
