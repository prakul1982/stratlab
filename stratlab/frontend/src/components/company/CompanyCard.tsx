import { useEffect, useMemo, useState, type ReactNode } from "react";
import { companyLoader } from "../../charts/price/lazy";
import { api } from "../../lib/api";
import { dayIn, fmtDate, marketTz, price, qtyShort } from "../../lib/format";
import { plausibleRange, type Company, type Region } from "../../lib/research";
import { cardFigures, rangeLine, returnRows, yearFacts, type Point, type ReturnBases } from "../../lib/viz";
import { Card, Skeleton } from "../kit";
import { Change } from "../Research";
import { FigureStrip, Returns, YearLine } from "../viz";

/** The year's daily prices, the same read as the chart below it (charts/price/lazy keeps it), its last day at the page's own price. */
function useYear(region: Region, symbol: string, px: number | null | undefined, at: string | null | undefined) {
  const [got, setGot] = useState<{ key: string; points: Point[] | null; failed: boolean }>({ key: "", points: null, failed: false });
  const key = `${region}:${symbol}`;
  useEffect(() => {
    let live = true;
    companyLoader(region, symbol, { price: px, asOf: at, tz: marketTz(region) })("1d", { range: "1y" })
      .then((r) => { if (live) setGot({ key, points: r.candles.filter((c) => c.c > 0).map((c) => ({ t: c.t, c: c.c, h: c.h, l: c.l })), failed: false }); })
      .catch(() => { if (live) setGot((g) => (g.key === key && g.points ? g : { key, points: null, failed: true })); });
    return () => { live = false; };
  }, [key, region, symbol, px, at]);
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

/** A company's first card (Release 241, the owner's pick): the price and its returns at the side, its year in one line, six figures, and its files. `c` null: the page
 * is still being read, and the card holds its shape. `dates`: its results day; `notes`: anything the figures need said; `files`: its downloads. */
export function CompanyCard({ c, region, symbol, dates, notes, files, onRetry }: { c: Company | null; region: Region; symbol: string; dates?: ReactNode; notes?: ReactNode; files?: ReactNode; onRetry?: () => void }) {
  const q = c?.quote ?? null, px = q?.price ?? null;
  const year = useYear(region, symbol, px, c?.as_of);
  const { bases, done } = useReturnBases(region, symbol);
  const avg = useMemo(() => (year.points ? yearFacts(year.points)?.avg200 ?? null : null), [year.points]);
  const rows = useMemo(() => returnRows(bases, px), [bases, px]);
  const figures = useMemo(() => (c ? cardFigures(c) : []), [c]);
  const ccy = c?.currency || (region === "IN" ? "INR" : "USD");
  const r52 = c?.range52, ok = !!r52 && px != null && r52.low != null && r52.high != null && plausibleRange(px, r52.low, r52.high);
  const low = ok ? r52!.low : null, high = ok ? r52!.high : null, line = rangeLine(px, low, high);
  const facts = q ? [
    q.low != null && q.high != null && q.high > q.low ? ["Day's range", `${price(q.low, ccy)} to ${price(q.high, ccy)}`] : null,
    q.open != null ? ["Open", price(q.open, ccy)] : null,
    q.volume ? ["Volume", qtyShort(q.volume, region)] : null,
    // the range as figures too: the picture's two labels go with it when the year's prices can't be read
    low != null && high != null ? [r52?.since ? "Range since listing" : r52?.traded_from ? "Range on record" : "52-week range", `${price(low, ccy)} to ${price(high, ccy)}`] : null,
  ].filter((x): x is [string, string] => !!x) : [];
  return (
    <Card className="viz-hero">
      <div className="viz-hero-top co-card" data-testid="company-card">
        <div className="viz-hero-side">
          {c ? <Change q={q} currency={ccy} closed={c.market_open === false} preOpen={c.phase === "pre_open"} settling={c.phase === "settling"}
            quoteDay={c.quote_day} today={dayIn(new Date(), marketTz(region)) ?? undefined} />
            : <div className="co-card-wait"><Skeleton label={`Pulling live data for ${symbol}`} lines={3} onRetry={onRetry} page /></div>}
          {/* prices that couldn't be read leave the rows out, rather than six lines of nothing */}
          {(!done || bases) && <Returns rows={rows} waiting={!done} from={bases?.from} />}
        </div>
        <div className="viz-hero-main">
          <div className="viz-headline">
            <h2>{r52?.since ? `Since it listed on ${fmtDate(r52.since)}` : r52?.traded_from ? `Since its first price on record, ${fmtDate(r52.traded_from)}` : "The past year"}</h2>
            {line && <span className="k-note" data-testid="range-line">{line}</span>}
          </div>
          <YearLine points={year.points} failed={year.failed} name={c?.name ?? symbol} currency={ccy} low={low} high={high} tone={q?.change_pct ? (q.change_pct > 0 ? "up" : "down") : undefined} />
          <div className="viz-hero-foot k-note" data-testid="day-facts">
            {avg != null && <span><i className="viz-key-dash" aria-hidden="true" />200-day average <b>{price(avg, ccy, 0)}</b></span>}
            {facts.map(([k, v]) => <span key={k}>{k} <b>{v}</b></span>)}
            {dates}
          </div>
        </div>
      </div>
      {c ? <FigureStrip figures={figures} label={`${c.name}: main figures`} /> : <div className="viz-figures co-figures-wait" aria-hidden="true" />}
      {notes}
      {files}
    </Card>
  );
}
