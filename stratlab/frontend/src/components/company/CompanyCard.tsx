import { useEffect, useMemo, useState, type ReactNode } from "react";
import { companyLoader } from "../../charts/price/lazy";
import { api } from "../../lib/api";
import { dayIn, fmtDate, marketTz, pct, price, qtyShort } from "../../lib/format";
import { useViewState } from "../../lib/viewState";
import { plausibleRange, type Company, type Region } from "../../lib/research";
import { withMeanings } from "../../content/words";
import { cardFigures, heldToYear, PERIOD_WORDS, periodPoints, PERIODS, rangeLine, returnRows, yearFacts, type Period, type Point, type ReturnBases, type ReturnRow } from "../../lib/viz";
import { Skeleton } from "../kit";
import { Box, FigureLine, FigureTiles, GainBars, RangeBar } from "../kit/blocks";
import { Change } from "../Research";
import { Pick, ViewControls, YearLine } from "../viz";
import "./card.css";

type Range = "1y" | "5y";
/** Daily prices, the same reads as the chart below makes (charts/price/lazy keeps them), the last day at the page's own price: the past year with the page, five years when a longer period is
 * first asked for. */
function useDays(region: Region, symbol: string, range: Range, px: number | null | undefined, at: string | null | undefined, on = true) {
  const [got, setGot] = useState<{ key: string; points: Point[] | null; failed: boolean }>({ key: "", points: null, failed: false });
  const key = `${region}:${symbol}:${range}`;
  useEffect(() => {
    if (!on) return;
    let live = true;
    companyLoader(region, symbol, { price: px, asOf: at, tz: marketTz(region) })("1d", { range })
      .then((r) => { if (live) setGot({ key, points: r.candles.filter((c) => c.c > 0).map((c) => ({ t: c.t, o: c.o, c: c.c, h: c.h, l: c.l })), failed: false }); })
      .catch(() => { if (live) setGot((g) => (g.key === key && g.points ? g : { key, points: null, failed: true })); });
    return () => { live = false; };
  }, [key, region, symbol, range, px, at, on]);
  return got.key === key ? got : { key, points: null, failed: false };
}

/** The closes its returns are counted from, read once a company. */
function useReturnBases(region: Region, symbol: string) {
  const [got, setGot] = useState<{ key: string; bases: ReturnBases | null; done: boolean }>({ key: "", bases: null, done: false });
  const key = `${region}:${symbol}`;
  useEffect(() => {
    let live = true;
    api<ReturnBases>(`/research/returns/${region}/${encodeURIComponent(symbol)}`)
      .then((bases) => live && setGot({ key, bases, done: true })).catch(() => live && setGot({ key, bases: null, done: true }));
    return () => { live = false; };
  }, [key, region, symbol]);
  return got.key === key ? got : { key, bases: null, done: false };
}

/** Its return over each period, a bar each on one scale. Pressing one draws that period beside it. */
function ReturnPicks({ rows, waiting, from, at, onPick }: { rows: ReturnRow[]; waiting: boolean; from?: string | null; at: Period; onPick: (p: Period) => void }) {
  return (
    <div className="co-returns" data-testid="returns" aria-busy={waiting || undefined}>
      <GainBars label="Share price returns" rows={rows.map((r) => ({ id: r.period, value: r.value, text: r.value == null ? "" : pct(r.value),
        name: <button type="button" aria-pressed={r.period === at} title={r.since ? `From the close of ${fmtDate(r.since)}` : undefined} onClick={() => onPick(r.period)}>{r.label}</button>,
        why: waiting ? <span className="viz-dash" aria-hidden="true" /> : <span title={from ? `Its prices start on ${fmtDate(from)}` : undefined}>Not listed yet</span> }))} />
    </div>);
}

const over = (p: Period) => (p === "1Y" ? "the past year" : p === "1M" ? "the past month" : `the past ${PERIOD_WORDS[p]}`);
const DRAWN = [{ value: "line", label: "Line" }, { value: "candles", label: "Candles" }];

/** A company's price: the figure and its returns at the side, the period picked beside them, the day and the year on a strip, and six figures. `c` null: the page is still being read, and the
 * card holds its shape. The year's high and low are one pair for the whole page (`range52`): the picture, the strip and every period that holds the year say those (heldToYear). `notes`: anything
 * the figures need said; `files`: its next results and its downloads; `onFull`: opens the full chart. */
export function CompanyCard({ c, region, symbol, notes, files, foot, onRetry, onFull }: { c: Company | null; region: Region; symbol: string; notes?: ReactNode; files?: ReactNode; /** on a phone, the page's buttons: under the price and its picture */ foot?: ReactNode; onRetry?: () => void; onFull?: () => void }) {
  const q = c?.quote ?? null, px = q?.price ?? null, { view, set } = useViewState("company-price", { draw: "line", over: "1Y" }, { draw: DRAWN.map((d) => d.value), over: PERIODS }, ["over"]);      // how you read a price stays yours, on every company; the period is this address's (31 Dec 2026: a shared link lost both)
  const period = view.over as Period, setPeriod = (over: Period) => set({ over }), drawn = view.draw, setDrawn = (draw: string) => set({ draw });
  const long = period === "3Y" || period === "5Y", past = useDays(region, symbol, "1y", px, c?.as_of), five = useDays(region, symbol, "5y", px, c?.as_of, long);
  const days = long ? five : past, year = past.points;
  const { bases, done } = useReturnBases(region, symbol);
  const avg = useMemo(() => (year ? yearFacts(year)?.avg200 ?? null : null), [year]);
  const rows = useMemo(() => returnRows(bases, px), [bases, px]);
  const figures = useMemo(() => (c ? cardFigures(c) : []), [c]);
  const ccy = c?.currency || (region === "IN" ? "INR" : "USD");
  const r52 = c?.range52, ok = !!r52 && px != null && r52.low != null && r52.high != null && plausibleRange(px, r52.low, r52.high);
  const low = ok ? r52!.low : null, high = ok ? r52!.high : null, whole = period === "1Y", line = whole ? rangeLine(px, low, high) : null;
  const since = rows.find((r) => r.period === period)?.since;
  const points = useMemo(() => (days.points ? whole ? days.points : periodPoints(heldToYear(days.points, low, high), period, since) : null), [days.points, whole, period, since, low, high]);
  const title = whole && r52?.since ? `Since it listed on ${fmtDate(r52.since)}` : whole && r52?.traded_from ? `Since its first price on record, ${fmtDate(r52.traded_from)}` : `T${over(period).slice(1)}`;
  const yearName = r52?.since ? "Since listing, low to high" : r52?.traded_from ? "On record, low to high" : "52 weeks, low to high";
  const span = (lo: number, hi: number, what: string) => ({ value: <span className="co-span">{price(lo, ccy)}<i> to </i>{price(hi, ccy)}</span>, note: <RangeBar low={lo} high={hi} min={lo} max={hi} value={px ?? lo} label={`${price(px, ccy)} between the ${what} low of ${price(lo, ccy)} and high of ${price(hi, ccy)}`} /> });
  const strip = q ? [
    q.low != null && q.high != null && q.high > q.low && { label: "Day's range", ...span(q.low, q.high, "day's") },
    low != null && high != null && { label: yearName, ...span(low, high, "year's") },
    q.open != null && { label: "Open", value: price(q.open, ccy) },
    q.change != null && c?.phase !== "pre_open" && { label: q.ref === "issue" ? "Issue price" : "Previous close", value: price((q.price ?? 0) - q.change, ccy) },
    !!q.volume && { label: "Shares traded", value: qtyShort(q.volume, region) },
    avg != null && { label: "200-day average", value: price(avg, ccy, 0) },
  ].filter(Boolean) as { label: string; value: ReactNode; note?: ReactNode }[] : [];
  return (
    <div className="co-card" data-testid="company-card">
      <Box label={`${c?.name ?? symbol}: price`}>
        <div className="viz-hero-top">
          <div className="viz-hero-side">
            {c ? <Change q={q} currency={ccy} closed={c.market_open === false} preOpen={c.phase === "pre_open"} settling={c.phase === "settling"}
              quoteDay={c.quote_day} today={dayIn(new Date(), marketTz(region)) ?? undefined} />
              : <div className="co-card-wait"><Skeleton label={`Pulling live data for ${symbol}`} lines={3} onRetry={onRetry} page /></div>}
            {/* prices that couldn't be read leave the rows out, rather than six lines of nothing */}
            {(!done || bases) && <ReturnPicks rows={rows} waiting={!done} from={bases?.from} at={period} onPick={setPeriod} />}
          </div>
          <div className="viz-hero-main">
            <div className="viz-headline">
              <h2>{title}</h2>
              {line ? <span className="k-note" data-testid="range-line">{line}</span> : !c && <span className="k-note k-meta-wait" aria-hidden="true">10% under its high, 10% over its low</span>}
              <ViewControls label="What the picture shows">
                <Pick label="Draw as" value={drawn} fallback="line" onChange={setDrawn} options={DRAWN} />
                <Pick label="Period" value={period} fallback="1Y" onChange={(v) => setPeriod(v as Period)} options={PERIODS.map((p) => ({ value: p, label: PERIOD_WORDS[p] }))} />
                {onFull ? <button type="button" className="viz-pick" onClick={onFull}>Full chart</button> : !c && <span className="viz-pick k-meta-wait" aria-hidden="true">Full chart</span>}
              </ViewControls>
            </div>
            <YearLine points={points} failed={days.failed} name={c?.name ?? symbol} currency={ccy} low={whole ? low : null} high={whole ? high : null} tone={q?.change_pct ? (q.change_pct > 0 ? "up" : "down") : undefined}
              candles={drawn === "candles"} over={over(period)} />
          </div>
        </div>
      </Box>
      {foot}
      <div className="co-day" data-testid="day-facts" data-r={strip.filter((f) => f.note).length}>{c && <FigureLine label="Today and the year" figures={withMeanings(strip)} />}</div>
      {c ? <FigureTiles tiles={withMeanings(figures)} cols={6} label={`${c.name}: main figures`} testId="company-figures" /> : <div className="co-figures-wait" aria-hidden="true" />}
      {notes}
      {files}
    </div>
  );
}
