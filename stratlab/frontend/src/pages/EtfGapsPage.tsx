import { noteParts } from "../lib/noteParts";
import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { asOf, dayIn, fmtDate, pct, price, dateOnceIn } from "../lib/format";
import { useApp } from "../lib/app";
import { eyebrowOf } from "../lib/eyebrow";
import { useMarketRefresh } from "../lib/marketLive";
import { dayCount, etfGapApi, FUND_NAME, gapAtLastTrade, gapRange, gapShort, loadEtfGaps, type EtfGap, type EtfGaps, type GapSummary } from "../lib/etfGaps";
import { DAYS, daysOf, ETF_FILTERS, ETF_VIEW, etfHeadline, filterEtfs, gapBy, gapEnds, gapMarks, GAPS, KINDS, orderEtfs, PRICES, SORTS, stretch, TRADES, WHICH, type Sort } from "../lib/etfView";
import { TYPED, useViewState } from "../lib/viewState";
import { AlertButton } from "../components/AlertForm";
import { EtfGapDetailView } from "../components/EtfGap";
import { Behind, BehindPart, CalmHead, ColumnPick, filterChips, FilterBar, FindBox, holdsOf, HowMade, Key, Pick, PictureWait, shownColumns, Spread, ViewControls, type SpreadItem } from "../components/viz";
import { Card, DataTable, EmptyState, ErrorState, usePhone, type Column } from "../components/kit";
import { Figures } from "../components/invest/Figures";
import { GapCards } from "../components/invest/GapCards";

/* Indian ETFs' price against their NAV (the picture leads since Release 241): every ETF on the exchange's list as a dot by how far its close stands from what one
 * unit holds, a lane a kind, the furthest named under it, and the whole list with each one's range closed below. Picking one opens its own view (the gap now and
 * each day's close against that day's NAV). Facts only. */

/** Columns the table can add. */
const EXTRA = ["kind", "follows", "avg", "low", "high"];

/** The last trade's own day as a date (2026-10-26), when it is known. */
function tradeDayOf(r: EtfGap): string | null {
  if (!r.price_at) return null;
  return r.price_day === undefined ? dayIn(r.price_at) ?? null : r.price_day;
}

/** The last trade's own day ("23 Oct"), or that it's older than the days kept. */
function lastTradeDay(r: EtfGap): string {
  if (!r.price_at) return "";
  if (r.price_day === undefined) return fmtDate(dayIn(r.price_at) ?? r.price_at, { year: false });
  return r.price_day ? fmtDate(r.price_day, { year: false }) : "an earlier day";
}

export function EtfGapsPage() {
  const { me } = useApp();
  const [params, setParams] = useSearchParams(), phone = usePhone();
  const { view: f, set, reset } = useViewState("etf", ETF_VIEW, { kind: ["", ...KINDS.map((k) => k.id)], gap: [...GAPS.map((o) => o.value), TYPED], trade: TRADES.map((o) => o.value), px: [...PRICES.map((o) => o.value), TYPED],
    by: WHICH.map((o) => o.value), days: [...DAYS.map((o) => o.value), TYPED], sort: SORTS.map((o) => o.value) }, ["etf", "q"]);
  const pick = f.etf.toUpperCase();
  const [got, setData] = useState<EtfGaps | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tries, setTries] = useState(0);
  const [ranges, setRanges] = useState<{ n: number; by: Map<string, GapSummary | null>; why: string | null } | null>(null);

  useEffect(() => {
    let live = true;
    setError(null);
    loadEtfGaps(true).then((x) => { if (!live) return; if (x) setData(x); else setError("The ETF list couldn't be opened just now. Try again in a few minutes."); });
    return () => { live = false; };
  }, [tries]);

  // the prices, gaps and their times again each minute while India trades, in place; the list keeps what it has when a read fails (LIVE-1)
  useMarketRefresh(["IN"], () => { void loadEtfGaps(true).then((x) => { if (x) setData(x); }); }, !!got);

  // the list's ranges are over 30 trading days; over any other number they are asked for on their own
  const held = got?.days_held ?? 30, want = daysOf(f.days), other = want !== 30 && !!got;
  useEffect(() => {
    if (!other) return;
    let live = true;
    etfGapApi.over(want).then((x) => live && setRanges({ n: want, by: new Map(x.rows.map((r) => [r.symbol, r.days ?? null])), why: null }))
      .catch((e) => live && setRanges({ n: want, by: new Map(), why: (e as Error).message || "The gaps over those days couldn't be read just now." }));
    return () => { live = false; };
  }, [want, other]);
  const mine = other && ranges?.n === want ? ranges : null, why = mine?.why ?? null, span = mine && !why ? want : 30;
  const data = useMemo(() => (got && mine && !mine.why ? { ...got, rows: got.rows.map((r) => ({ ...r, days: mine.by.get(r.symbol) ?? null })) } : got), [got, mine]);

  const latest = useMemo(() => (data?.rows ?? []).reduce<string | null>((a, r) => (r.price_day && (!a || r.price_day > a) ? r.price_day : a), null), [data]);
  const rows = useMemo(() => orderEtfs(filterEtfs(data?.rows ?? [], f, latest), f.by, f.sort as Sort), [data, f, latest]);
  const counts = useMemo(() => { const c: Record<string, number> = {}; for (const r of data?.rows ?? []) c[r.fund] = (c[r.fund] ?? 0) + 1; return c; }, [data]);
  // an indicative NAV shows only when the list has one: the exchange's list gives the last published NAV
  const hasInav = useMemo(() => (data?.rows ?? []).some((r) => r.inav != null), [data]);
  const open = (sym: string) => { setParams((was) => { const p = new URLSearchParams(was); p.set("etf", sym); return p; }, { replace: false }); window.scrollTo({ top: 0 }); };

  const all: Column<EtfGap>[] = [
    { key: "etf", header: "ETF", rowHeader: true, wrap: true, cell: (r) => (
      <><Link className="link" to={`/invest/etf-gaps?etf=${encodeURIComponent(r.symbol)}`} onClick={(e) => { e.preventDefault(); open(r.symbol); }}><b>{r.symbol}</b></Link>
        <span className="k-sub-line">{FUND_NAME[r.fund]}, {r.name}</span></>) },
    // the price with its day, so it is never read against the close the gap uses (R6O-018)
    // the last trade, which can differ from the exchange's official close the gap uses (R57-005: 317.46 against a 316.61 close)
    // its own day: an ETF with no units traded on the day read last traded earlier (DF-005: GSEC10ABSL's 19 Oct trade read "23 Oct")
    // a trade of a later day than the close the gap uses also says what that price is against, so the live row is not read as the gap (RC2B-029)
    { key: "px", header: "Last trade", numeric: true, cell: (r) => {
      const live = gapAtLastTrade(r, tradeDayOf(r));
      return <>{price(r.price, "INR")}{r.price_at && <span className="k-sub-line">{lastTradeDay(r)}</span>}
        {live != null && r.nav_date && <span className="k-sub-line">{gapShort(live)} the {fmtDate(r.nav_date, { year: false })} NAV</span>}</>;
    } },
    ...(hasInav ? [
      { key: "inav", header: "iNAV", numeric: true, cell: (r: EtfGap) => (r.inav == null ? "–" : price(r.inav, "INR")) },
      { key: "ig", header: "Gap to iNAV", numeric: true, csvHeader: "Gap to iNAV (%)", csv: (r: EtfGap) => r.inav_gap, cell: (r: EtfGap) => gapShort(r.inav_gap) }] : []),
    { key: "nav", header: "Value of what it holds", numeric: true, cell: (r) => <>{r.nav == null ? "–" : price(r.nav, "INR")}{r.nav_date && <span className="k-sub-line">{asOf(r.nav_date)}</span>}
      {/* a NAV dated a day with no trading has no close to set against it (DF-006); an overseas fund's NAV is of later prices (DF-008) */}
      {r.nav_closed_day ? <span className="k-sub-line">a day with no trading</span> : r.fund === "intl" && r.nav != null ? <span className="k-sub-line">from overseas closes</span> : null}</> },
    // one day's close against that day's NAV: never today's price against yesterday's NAV (the day's market move)
    { key: "ng", header: "Gap at the close", numeric: true, csvHeader: "Gap at the close (%)", csv: (r) => r.nav_gap, cell: (r) => (r.nav_gap != null
      // the close the gap is worked out from, with its day: its direction agrees with the close and NAV it names (R6O-018)
      ? <><b className={Math.abs(r.nav_gap) > 1 ? "kb-down" : undefined}>{gapShort(r.nav_gap)}</b>{r.nav_price_day && <span className="k-sub-line">{r.nav_price != null ? `${price(r.nav_price, "INR")}, ` : ""}{fmtDate(r.nav_price_day, { year: false })} close</span>}
        {/* never dropped for being wide: said so, with what it usually means (DF-001) */}
        {r.nav_wide && <span className="k-sub-line">beyond 50%: usually a fund not making new units</span>}</>
      : r.nav_doubtful ? <>–<span className="k-sub-line">left out: the close and the latest price disagree</span></>
      : r.nav_mismatch ? <>–<span className="k-sub-line">left out: the price is 3 or more times the NAV, a NAV of another unit</span></>
      : r.nav_waiting && r.nav_date ? <>–<span className="k-sub-line">no close of {fmtDate(r.nav_date, { year: false })}</span></> : "–") },
    // the days really used, never a promised 30 (DF-003: the most kept was 14)
    { key: "d30", header: "Up to 30 trading days", ...(span !== 30 ? { header: `Up to ${span} trading days` } : {}), numeric: true, wrap: true, cell: (r) => (r.days
      ? <>{gapRange(r.days.low, r.days.high)}<span className="k-sub-line">avg {gapShort(r.days.avg)} · {dayCount(r.days).replace(" ", "\u00a0")}</span></> : "–") },
    { key: "kind", header: "Kind", cell: (r) => FUND_NAME[r.fund] },
    { key: "follows", header: "Follows", wrap: true, cell: (r) => r.underlying ?? "–" },
    ...(["avg", "low", "high"] as const).map((k): Column<EtfGap> => ({ key: k, header: { avg: "Average gap", low: "Lowest gap", high: "Highest gap" }[k], numeric: true, cell: (r) => (r.days ? gapShort(r.days[k]) : "–"), sortValue: (r) => r.days?.[k] ?? null,
      csv: (r) => r.days?.[k] ?? null, csvHeader: `${{ avg: "Average gap", low: "Lowest gap", high: "Highest gap" }[k]}, up to ${span} days (%)` })),
  ];


  const over = f.by === "last" ? "at the last close" : `${f.by === "avg" ? "on average" : "at its widest"} over up to ${span} trading days`;
  const gaps = rows.map((r) => gapBy(r, f.by)).filter((g): g is number => g != null), ends = gapEnds(gaps), far = gaps.filter((g) => Math.abs(g) > 10).length, near = gaps.filter((g) => Math.abs(g) <= 1).length;
  const first = rows.find((r) => gapBy(r, f.by) != null), firstGap = first && gapBy(first, f.by);
  const widest = gaps.length ? rows.map((r) => ({ r, g: gapBy(r, f.by) })).filter((x): x is { r: EtfGap; g: number } => x.g != null).reduce((a, x) => (Math.abs(x.g) > Math.abs(a.g) ? x : a)) : null!;
  // the kinds the far ones are of, in words: "all international"
  const farKinds = [...new Set(rows.filter((r) => Math.abs(gapBy(r, f.by) ?? 0) > 10).map((r) => FUND_NAME[r.fund].toLowerCase()))], farOf = !far ? "none this far" : farKinds.length === 1 ? `${far > 1 ? "all " : ""}${farKinds[0]}` : farKinds.join(", ");
  const here = params.toString();
  const items = useMemo((): SpreadItem[] => rows.flatMap((r) => {
    const g = gapBy(r, f.by), to = new URLSearchParams(here);
    if (g == null) return [];
    to.set("etf", r.symbol);
    return [{ id: r.symbol, at: stretch(g), size: Math.abs(g) > 10 ? 3 : 1, name: `${r.symbol}, ${r.name}`, tone: Math.abs(g) > 10 ? "down" as const : KINDS.find((k) => k.id === r.fund)!.tone, row: r.fund, href: `/invest/etf-gaps?${to}`, ...(r === first && Math.abs(g) > 10 ? { call: `${r.symbol} ${pct(g, 0)}` } : {}),
      facts: [`${gapShort(g)} its NAV${f.by === "last" ? "" : `, ${over}`}`, ...(r.nav_price != null && r.nav != null ? [`${price(r.nav_price, "INR")} for ${price(r.nav, "INR")}, ${fmtDate(r.nav_price_day!, { year: false })}`] : []),
        ...(r.days ? [`${gapRange(r.days.low, r.days.high)} over ${dayCount(r.days)}`] : []), ...(r.underlying ? [`Follows ${r.underlying}`] : [])] }];
  }), [rows, f.by, here, span]); // eslint-disable-line react-hooks/exhaustive-deps
  const lanes = KINDS.filter((k) => items.some((x) => x.row === k.id)).map((k) => { const n = items.filter((x) => x.row === k.id).length; return { id: k.id, name: k.name, note: `${n} fund${n === 1 ? "" : "s"}`, height: n > 120 ? (phone ? 190 : 124) : n > 30 ? 80 : 54 }; });
  const kinds = [{ value: "", label: phone ? "All" : `All ${data?.rows.length ?? ""}`.trim() }, ...KINDS.filter((k) => counts[k.id]).map((k) => ({ value: k.id as string, label: `${k.name} ${counts[k.id]}` }))];
  const off = (k: (typeof ETF_FILTERS)[number]) => () => set({ [k]: "" }), clear = () => reset([...ETF_FILTERS]);
  const chips = filterChips([{ label: "Its own view", value: pick, onRemove: off("etf") }, { label: "Find", value: f.q, onRemove: off("q") }, { label: "Kind", value: f.kind, options: KINDS.map((k) => ({ value: k.id, label: k.name })), onRemove: off("kind") }, { label: "Gap", value: f.gap, options: GAPS, unit: "%", onRemove: off("gap") },
    { label: "Last trade", value: f.trade, options: TRADES, onRemove: off("trade") }, { label: "Unit price", value: f.px, options: PRICES, unit: "₹", onRemove: off("px") }]);
  const holds = { gap: holdsOf((data?.rows ?? []).map((r) => gapBy(r, f.by))), px: holdsOf((data?.rows ?? []).map((r) => r.price)) };
  const steps = DAYS.filter((d) => Number(d.value) <= held || d.value === "30");

  return (
    <div className="k-page etf-gaps">
      <CalmHead eyebrow={eyebrowOf("/invest/etf-gaps")} title={data ? etfHeadline(gaps) : "ETF price against NAV"} label="ETF price against NAV" asOf={dateOnceIn(data ?? error, data?.as_of)} asOfLabel="Prices as of"
        info={<>How far each ETF's close is from what one unit holds: that day's published NAV, as a percent above or below. Through the day the gap is the last close's, as the new NAV comes out each evening. Each row shows two prices: the last trade, and the official close the gap uses, which the exchange works out from the session's final trades.{!hasInav && data ? " An indicative NAV (the fund house's estimate through the day) isn't shown: the exchange's list doesn't carry one." : ""}{data?.nav_as_of ? ` NAVs of ${asOf(data.nav_as_of)}.` : ""}</>} infoLabel="What the numbers are">
        {(!data ? !error : data.rows.length > 0) && ((data ? data.alerts : me?.plan_info?.features?.etf_gaps !== false) ? <AlertButton region="IN" choices={rows.map((r) => ({ region: "IN" as const, symbol: r.symbol }))} label="Alert me" condition="etfgap_either" /> : <Link className="btn quiet sm" to="/plans">Alerts: Basic plan</Link>)}
      </CalmHead>

      <FilterBar onReset={clear} chips={chips} moreSet={[f.trade, f.px].filter(Boolean).length} more={[
        { name: "Its price", children: <><Pick label="Unit price" value={f.px} fallback="" onChange={(x) => set({ px: x })} options={PRICES} custom={{ kind: "range", unit: "₹", ...holds.px }} /><Pick label="Last trade" value={f.trade} fallback="" onChange={(x) => set({ trade: x })} options={TRADES} /></> }]}>
        <FindBox label="Find an ETF" value={f.q} onChange={(q) => set({ q })} />
        <Pick label="Kind" value={f.kind} fallback="" onChange={(x) => set({ kind: x })} options={kinds} />
        <Pick label="Gap" value={f.gap} fallback="" onChange={(x) => set({ gap: x })} options={GAPS} custom={{ kind: "range", unit: "%", ...holds.gap }} />
        <Pick label="Which gap" value={f.by} fallback="last" onChange={(x) => set({ by: x })} options={WHICH} />
        <Pick label="Range over" value={f.days} fallback="30" onChange={(x) => set({ days: x })} options={steps} custom={{ kind: "days", unit: "days", min: 1, max: held }} />
      </FilterBar>
      {/* under the row whose chip names it and closes it */}
      {pick && <EtfGapDetailView key={pick} symbol={pick} />}
      {why && <p className="k-note" role="status">{why}</p>}

      {!data && !error ? <Card className="viz-card"><div className="viz-part"><PictureWait high={phone ? 560 : 520} label="Reading the ETF list" /></div></Card>
        : !data ? <ErrorState title="The ETF list couldn't be opened" action={{ label: "Try again", onClick: () => setTries((n) => n + 1) }}>{error}</ErrorState>
        : !rows.length ? <Card><EmptyState title="No ETF matches these filters" action={chips.length ? { label: "Clear filters", onClick: clear } : undefined}>Try a wider gap, or another word.</EmptyState></Card>
        : (
          <Card className="viz-card inv-board" label="Every ETF by its gap to NAV" testId="etf-picture">
            <div className="viz-part">
              <header className="viz-headline"><h2>Every ETF, by its price against what it holds</h2><span className="k-note">{over}; the scale stretches near the middle</span></header>
              {items.length > 0 && <Spread items={items} rows={lanes} min={stretch(ends.min)} max={stretch(ends.max)} ticks={gapMarks(ends, phone)} mark={{ at: 0 }} band={{ from: stretch(-1), to: stretch(1) }} big={phone ? 3.6 : 4.6} small={2.4} label={`${items.length} ETFs by gap to NAV, a lane for each kind. The list below has every one.`} />}
              <Key items={[{ tone: "down", text: "More than 10% away" }]}>The shaded middle is within 1%, where most stand</Key>
            </div>
            {gaps.length > 0 && <Figures label="The gaps in short" cols={4} figures={[
              { label: "ETFs with a gap", value: gaps.length.toLocaleString("en-IN"), note: gaps.length < rows.length ? `${rows.length - gaps.length} more ${rows.length - gaps.length === 1 ? "has" : "have"} none yet` : "every one here", icon: "list", tint: "blue" },
              { label: "Within 1%", value: near.toLocaleString("en-IN"), note: `of ${gaps.length}`, icon: "check", tint: "green", tone: near ? "up" : undefined },
              { label: "More than 10% away", value: far.toLocaleString("en-IN"), note: farOf, icon: "warn", tint: far ? "red" : "grey", tone: far ? "down" : undefined },
              { label: "Widest gap", value: pct(widest.g, 1), note: widest.r.symbol, icon: "pulse", tint: "orange" }]} />}
            {firstGap != null && (
              <div className="viz-part">
                <div className="viz-headline"><h2>{f.sort === "wide" ? "Widest gaps" : f.sort === "above" ? "Furthest above" : "Furthest below"}</h2>
                  <span className="k-note">{rows.some((r) => r.nav_wide) ? "a very wide one is usually a fund not making new units" : over}</span>
                  <ViewControls label="Which are named, and the list's order"><Pick label="Order" value={f.sort} fallback="wide" onChange={(x) => set({ sort: x })} options={SORTS} /></ViewControls></div>
                <GapCards testId="etf-far" onOpen={open} cards={rows.filter((r) => gapBy(r, f.by) != null).slice(0, 4).map((r) => ({ id: r.symbol, name: r.name, gap: gapBy(r, f.by)!, pay: f.by === "last" ? r.nav_price ?? null : null, holds: f.by === "last" ? r.nav : null,
                  range: r.days ? `${gapRange(r.days.low, r.days.high)} over ${dayCount(r.days)}` : null }))} />
              </div>)}
          </Card>)}

      {data && <Behind page="etf" rows={[
        rows.length > 0 && { id: "etfs", testId: "behind-etfs", name: chips.length > (pick ? 1 : 0) ? "The ETFs these filters leave" : "Every ETF, by gap to its NAV", count: rows.length, what: `last trade, last NAV, close against NAV, the range over up to ${span} days`,
          csv: { name: "ETF gaps to NAV", label: "ETFs by gap to NAV", columns: all, rows }, body: () => (
            <BehindPart label="Every ETF, by gap to its NAV" tools={<ColumnPick all={all} value={f.cols} extra={EXTRA} onChange={(x) => set({ cols: x })} />}>
              {/* stack: on a phone each ETF is a card with every figure labelled, instead of columns cut off at the edge */}
              <DataTable label="ETFs by gap to NAV" rows={rows} rowKey={(r) => r.symbol} stack empty="No ETF matches that."
                rowAttrs={(r) => ({ "data-etf": r.symbol, className: pick === r.symbol ? "on" : "" })} columns={shownColumns(all, f.cols, EXTRA)} />
            </BehindPart>) },
        { id: "made", name: "How these figures are made", what: "which price, which NAV, and when a gap is left out", body: () => (
          <HowMade>{noteParts(data.note).map((t) => <p key={t} className="k-note">{t}</p>)}<p className="k-note">Closes and NAVs of the whole list are held for {held} trading days, so a range can be over any number up to that; an ETF's own view goes back years. Facts with their dates, not a view on any fund.</p>
            <p className="k-note">{data.alerts ? <>Set an alert on a gap with Alert me, from an ETF's view, or on the <Link className="link" to="/alerts">Alerts page</Link>.</>
              : <>Alerts when a gap passes a level you set are on the <Link className="link" to="/plans">Basic plan</Link>.</>}</p></HowMade>) }]} />}
    </div>
  );
}
