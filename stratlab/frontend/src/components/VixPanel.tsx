import { useEffect, useMemo, useState, type ReactNode } from "react";
import { api, ApiError } from "../lib/api";
import { vixChange, vixFreshness, vixGap, vixNum, vixPercentileLine, type Vix } from "../lib/vix";
import { ChartEmpty, LineChart } from "./Charts";
import { Badge, Card, CardHead, ErrorState, Skeleton } from "./kit";
import { FigureTiles, RangeBar } from "./kit/blocks";
import "../pages/trade/trade.css";
import "../pages/trade/positioning.css";
import { asOf, fmtDate, IST } from "../lib/format";
import { chainWithTime, strike, VIX_IV_LABEL, vixIvLine } from "../lib/positioning";
import { useMarketRefresh } from "../lib/marketLive";
const upperFirst = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

/* India VIX on the Positioning page: the value now and its change, the day's range, where it sits among the past year's
 * closes, NIFTY's ATM IV beside it, the day's line and the year's closes with NIFTY ATM IV drawn on the same chart. A
 * published index: no reading of what a level means. Figures read on an earlier day say so, and are never titled
 * "today". */

/** "5 Oct, 12:04 IST" from an ISO time with an offset, in India time. */
const vixTime = (iso: string | null | undefined): string | null => asOf(iso, { tz: IST, year: false });
const short = (d: string) => fmtDate(d);

/** India VIX as the page reads it: once, for its picture's figure and for the panel in its part. */
export function useVix() {
  const [v, setV] = useState<Vix | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api<Vix>("/trade/vix").then(setV).catch((e) => setError(e instanceof ApiError ? e.message : "India VIX couldn't be read just now."));
  }, []);
  // the value, its day range, the percentile and NIFTY's ATM IV again each minute while India trades; a read that fails keeps the
  // figures shown (LIVE-1)
  useMarketRefresh(["IN"], () => { api<Vix>("/trade/vix").then(setV).catch(() => undefined); }, !!v);
  return { v, error };
}

export function VixPanel({ v, error }: ReturnType<typeof useVix>) {
  const year = useMemo(() => {
    if (!v) return null;
    const iv = new Map(v.nifty_iv.series.map((p) => [p.day, p.iv]));
    return { days: v.history.map((p) => p.day), vix: v.history.map((p) => p.close), iv: v.history.map((p) => iv.get(p.day) ?? null) };
  }, [v]);
  const q = v?.quote;
  const ivNow = v?.nifty_iv.today;
  const fresh = v ? vixFreshness(v) : null;
  const vixNow = v?.value ?? null;
  const range = (lo?: number | null, hi?: number | null) => (lo != null && hi != null ? `${vixNum(lo)} – ${vixNum(hi)}` : null);
  /** the value now as a dot on the span it moved in */
  const bar = (lo: number | null | undefined, hi: number | null | undefined, of: string) => (lo != null && hi != null && hi > lo && vixNow != null
    ? <RangeBar low={lo} high={hi} min={lo} max={hi} value={vixNow} label={`${vixNum(vixNow)} now, on ${of}'s range of ${vixNum(lo)} to ${vixNum(hi)}`} /> : undefined);
  const val = (x: ReactNode | null, missing: string) => (x == null || x === false ? <span className="k-small k-muted">{missing}</span> : x);
  return (
    <Card testId="vix-panel" label="India VIX">
      <CardHead title="India VIX" infoLabel="About India VIX"
        info="The exchange's volatility index, worked out from NIFTY option prices. NIFTY ATM IV is StratLab's own model estimate from the nearest expiry (the next one on an expiry day), so the two are close but not the same number. India VIX measures the next 30 days while the IV is of one expiry, so they differ, most of all near expiry."
        actions={fresh?.stamp ? <>
          {fresh.stale && <span data-testid="vix-stale"><Badge tone="warn">Not updated today</Badge></span>}
          {fresh.lastSession && <span data-testid="vix-last-session"><Badge>{fresh.lastSession}</Badge></span>}
          <span className="k-note" data-testid="vix-asof">{fresh.stamp}</span>
        </> : undefined} />
      {error ? <ErrorState title="India VIX couldn't be read">{error}</ErrorState>
        : !v ? <Skeleton label="Reading India VIX" />
        : (
          <>
            <div data-testid="vix-figs">
              {/* each figure in its own tile, the two ranges and the percentile drawn as bars (31 Dec: the day's open and the exchange's own year range were sent and never shown) */}
              <FigureTiles label="India VIX figures" cols={3} tiles={[
                { label: "India VIX", value: val(v.value != null ? vixNum(v.value) : null, "Not read yet"),
                  note: vixChange(q ?? null) ? <span data-testid="vix-change">{vixChange(q ?? null)} from {q?.prev_close != null ? vixNum(q.prev_close) : "the last close"}</span> : undefined },
                q?.open != null && { label: "Opened at", value: vixNum(q.open), testId: "vix-open", note: vixNow != null ? `${vixGap(vixNow, q.open)} since` : undefined },
                { label: fresh?.rangeLabel ?? "Today's range", testId: "vix-day-range", value: val(range(q?.low, q?.high), "Not available"), under: bar(q?.low, q?.high, "the day"),
                  // the exchange's day range can hold an opening tick the minute chart starts after (R79-002)
                  note: q?.range_off_line ? <span data-testid="vix-range-note">The exchange's range includes ticks the chart below doesn't draw</span> : range(q?.low, q?.high) ? "lowest and highest of the day" : undefined },
                q?.year_low != null && q.year_high != null && { label: "Past year's range", testId: "vix-year-range", value: range(q.year_low, q.year_high), under: bar(q.year_low, q.year_high, "the past year"),
                  note: "lowest and highest at any moment, from the exchange" },
                { label: "Percentile, past year", value: val(v.percentile.percentile != null ? String(Math.round(v.percentile.percentile)) : null, "Not enough days yet"),
                  under: v.percentile.percentile != null ? <RangeBar low={0} high={100} min={0} max={100} value={v.percentile.percentile} label={vixPercentileLine(v.percentile)} /> : undefined,
                  note: <span data-testid="vix-pct">{vixPercentileLine(v.percentile)}{v.percentile.low != null && v.percentile.high != null ? `; range ${range(v.percentile.low, v.percentile.high)}` : ""}</span> },
                { label: VIX_IV_LABEL, value: val(ivNow ? `${ivNow.iv.toFixed(2)}%` : null, "Not recorded yet"),
                  note: ivNow ? vixIvLine(ivNow.strike, upperFirst(chainWithTime(ivNow, vixTime(ivNow.as_of))), strike, !!ivNow.rolled) : undefined },
              ]} />
            </div>
            <div className="k-two">
              <div className="k-stack pos-chart">
                <h3 className="k-sub" data-testid="vix-line-title">{fresh?.lineTitle ?? "Today"}</h3>
                {v.intraday.length < 2 ? <ChartEmpty height={200}>Today's line starts when the market opens.</ChartEmpty> : (
                  <LineChart lines={[{ values: v.intraday.map((p) => p.v), color: "var(--series-1)", width: 2, label: "India VIX" }]}
                    labels={v.intraday.map((p) => vixTime(p.t) ?? p.t)} times={v.intraday.map((p) => p.t)} tz={IST} ranges={false}
                    format={vixNum} height={200} testId="vix-intraday" include={fresh && fresh.quoteDay === fresh.lineDay ? [q?.low, q?.high, q?.open] : undefined} ariaLabel={fresh?.lineStale ? `India VIX through ${fresh.lineTitle}, times in IST` : "India VIX through today, times in IST"}
                    refs={q?.prev_close != null ? [{ v: q.prev_close, label: "Previous close", dash: true }] : []} />
                )}
              </div>
              <div className="k-stack pos-chart">
                <h3 className="k-sub">India VIX and NIFTY ATM IV (%)</h3>
                {!year || year.days.length < 2 ? <ChartEmpty height={200}>The history is being read; it shows here once stored.</ChartEmpty> : (
                  <LineChart lines={[{ values: year.vix, color: "var(--series-1)", width: 2, label: "India VIX" },
                    ...(year.iv.some((x) => x != null) ? [{ values: year.iv, color: "var(--series-2)", width: 1.6, label: "NIFTY ATM IV" }] : [])]}
                    labels={year.days.map(short)} times={year.days} legend format={(x) => x.toFixed(2)} height={200}
                    rangeStart="1y" testId="vix-year" ariaLabel="India VIX's daily close and NIFTY's at-the-money IV by day" />
                )}
              </div>
            </div>
            <p className="k-note" data-testid="vix-source">
              {v.stored.days ? `${v.stored.days.toLocaleString("en-IN")} trading days of history, ${short(v.stored.first!)} to ${short(v.stored.last!)}. ` : ""}
              {v.note}
            </p>
          </>
        )}
    </Card>
  );
}
