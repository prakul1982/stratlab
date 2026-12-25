import { useMemo, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { pct, signCls } from "../../lib/format";
import type { Region } from "../../lib/research";
import type { Dive, Prices } from "../../lib/theme";
import { COLOURS, dots, isReturn, middle, members, parts, PLACES, placeOf, SIZES, type Place } from "../../lib/themeCard";
import { amount, filerName } from "../../lib/themeFormat";
import { useViewState } from "../../lib/viewState";
import { moveScale, shortCo, type Figure } from "../../lib/viz";
import { Card } from "../kit";
import { FigureStrip, MadeOf, Pick, ReturnsBeside, Swarm, ViewControls } from "../viz";

const PERIOD = { "1M": "1 month", "3M": "3 months", "1Y": "1 year", "3Y": "3 years" } as const;
const VIEW = { place: "1Y", size: "cap", colour: "place", part: "all" };
const INDEX: Record<string, string> = { SPY: "S&P 500 (SPY)" };
const num = (v: number, d = 1) => v.toLocaleString("en-IN", { maximumFractionDigits: d }).replace("-", "−");
const SAY: Record<Place, (v: number) => string> = {
  "1M": (v) => pct(v), "3M": (v) => pct(v), "1Y": (v) => pct(v), "3Y": (v) => pct(v), growth: (v) => pct(v),
  margin: (v) => `${num(v)}%`, roce: (v) => `${num(v)}%`, high: (v) => (v >= -0.05 ? "at its high" : `${num(-v)}% under`), pe: (v) => `${num(v)}x`, debt: (v) => `${num(v, 2)}x`,
};
const TICK: Record<Place, (v: number) => string> = {
  ...SAY, "1M": (v) => pct(v, 0), "3M": (v) => pct(v, 0), "1Y": (v) => pct(v, 0), "3Y": (v) => pct(v, 0), growth: (v) => pct(v, 0), margin: (v) => `${num(v, 0)}%`, roce: (v) => `${num(v, 0)}%`,
  high: (v) => (v === 0 ? "High" : `${num(v, 0)}%`), pe: (v) => `${num(v, 0)}x`, debt: (v) => `${num(v)}x`,
};
const CAP: Partial<Record<Place, number>> = { "3Y": 600, pe: 200, debt: 5, margin: 100, roce: 100 };

/** A theme's first card (Release 241, the owner's pick): how its middle company did against the index, every company as a circle, what the theme is made of, six
 * figures, its files. The reader chooses what places, sizes and colours the circles and which part they are of; the choice is kept. */
export function ThemeCard({ dive, prices, busy, region, files, more }: { dive: Dive | null; prices: Prices | null; busy: boolean; region: Region; files: ReactNode; more?: ReactNode }) {
  const names = dive?.layers.map((l) => l.layer) ?? [];
  const { view, set, reset, changed } = useViewState("theme-card", VIEW, { place: PLACES.map((p) => p.value), size: SIZES.map((s) => s.value), colour: COLOURS.map((c) => c.value), part: ["all", ...names] });
  const by = view.place as Place;
  const all = useMemo(() => (dive ? members(dive) : []), [dive]);
  const px = useMemo(() => new Map((prices?.companies ?? []).map((r) => [r.symbol, r])), [prices]);
  // the line down the picture: the index for a return, the theme's own middle company for anything else
  const line = isReturn(by) ? prices?.returns?.[by]?.bench ?? null : middle(all.map((c) => placeOf(c, px.get(c.symbol), by)));
  const got = useMemo(() => (dive ? dots(dive, prices, { by, size: view.size, colour: view.colour, part: view.part }, line) : { items: [], missing: 0, of: 0 }), [dive, prices, by, view.size, view.colour, view.part, line]);
  const cap = useMemo(() => new Map(all.map((c) => [c.symbol, c])), [all]);
  const scale = useMemo(() => moveScale([...got.items.map((d) => d.value), ...(line != null ? [line] : [])], { cap: CAP[by] ?? 150 }), [got, line, by]);
  if (!dive || !dive.sections?.size || all.length < 3) return <Card className="viz-hero">{files}{more}</Card>;
  const s = dive.sections, index = INDEX[prices?.benchmark ?? ""] ?? prices?.benchmark ?? "index";
  const yr = prices?.median["1Y"] ? "1Y" as const : prices?.median["3M"] ? "3M" as const : "1M" as const;
  const main = prices?.median[yr] ?? null, bench = prices?.returns?.[yr]?.bench ?? null;
  const had = all.map((c) => px.get(c.symbol)?.ret[yr]).filter((v): v is number => v != null), beat = bench == null ? null : had.filter((v) => v > bench).length;
  const made = parts(dive, (c) => shortCo(filerName(c.name))), g = s.growth.aggregate.revenue_1y, rev = all.reduce((a, c) => a + (c.revenue ?? 0), 0);
  const figures: Figure[] = [
    s.size.total_cap ? { label: "Market value", value: amount(s.size.total_cap, region), note: s.size.top3_share ? `Top 3 hold ${Math.round(s.size.top3_share)}%` : undefined } : null,
    rev > 0 ? { label: "Revenue", value: amount(rev, region), note: g ? `${pct(g.value)} in a year` : undefined } : null,
    s.medians.ebitda ? { label: "EBITDA margin", value: `${num(s.medians.ebitda.median, dive.ebitda_whole ? 0 : 1)}%`, note: "The middle company" } : s.medians.net ? { label: "Net margin", value: `${num(s.medians.net.median)}%`, note: "The middle company" } : null,
    s.valuation.pe ? { label: "P/E", value: `${num(s.valuation.pe.median)}x`, note: s.valuation.market_pe ? `All listed: ${num(s.valuation.market_pe.median)}x` : "The middle company" } : s.valuation.pb ? { label: "Price to book", value: `${num(s.valuation.pb.median)}x`, note: "The middle company" } : null,
    s.balance.debt_equity ? { label: "Debt to equity", value: `${num(s.balance.debt_equity.median, 2)}x`, note: "The middle company" } : null,
    prices?.above200.n ? { label: "Above 200-day average", value: `${prices.above200.count} of ${prices.above200.n}`, note: "Share price" } : null,
  ].filter((f): f is NonNullable<typeof f> => !!f);
  const place = PLACES.find((p) => p.value === by)!;
  return (
    <Card className="viz-hero" testId="theme-card">
      {(prices || busy) && (
        <div className="viz-hero-top">
          <div className="viz-hero-side">
            <div>
              <span className="k-stat-k">The middle company, {PERIOD[yr]}</span>
              <p className={`viz-big ${signCls(main?.median)}`} data-testid="theme-middle">{main ? pct(main.median) : "–"}</p>
              {beat != null && had.length > 0 && <p className="k-small"><b>{beat} of {had.length}</b> beat the {index}</p>}
            </div>
            <ReturnsBeside label={`The theme's middle company against the ${index}`} a="Theme" b={index}
              rows={(["1M", "3M", "1Y", "3Y"] as const).map((k) => ({ label: PERIOD[k], a: prices?.median[k]?.median ?? null, b: prices?.returns?.[k]?.bench ?? null }))} />
          </div>
          <div className="viz-hero-main">
            <div className="viz-headline">
              <h3>{isReturn(by) ? `Every company, by its past ${by === "1Y" ? "year" : PERIOD[by]}` : `Every company, by ${by === "pe" || by === "roce" || by === "margin" ? place.label : place.label.toLowerCase()}`}</h3>
              <ViewControls>
                <Pick label="Place by" value={by} options={PLACES} fallback={VIEW.place} onChange={(place) => set({ place })} />
                <Pick label="Size by" value={view.size} options={SIZES} fallback={VIEW.size} onChange={(size) => set({ size })} />
                <Pick label="Colour by" value={view.colour} options={COLOURS} fallback={VIEW.colour} onChange={(colour) => set({ colour })} />
                <Pick label="Part" value={view.part} options={[{ value: "all", label: "All" }, ...names.map((n) => ({ value: n, label: n }))]} fallback="all" onChange={(part) => set({ part })} />
                {changed > 0 && <button type="button" className="viz-reset" onClick={reset}>Reset</button>}
              </ViewControls>
            </div>
            <Swarm items={got.items.map((d) => ({ ...d, name: filerName(d.name), href: `/research/${region}/${encodeURIComponent(d.id)}` }))} label={place.label} scale={scale} say={SAY[by]} tick={TICK[by]}
              mark={line == null ? null : { name: isReturn(by) ? index : "Middle", value: line }}
              worth={(b) => { const c = cap.get(b.id); return [c?.cap ? amount(c.cap, region) : null, c?.part].filter(Boolean).join(", "); }} />
            <p className="k-note" data-testid="theme-dots">
              {view.size === "same" ? "" : view.size === "revenue" ? "A bigger circle sells more. " : "A bigger circle is worth more. "}Press one for its figures, again to open it.
              {got.missing > 0 && ` ${got.missing} of ${got.of} ${got.missing === 1 ? "isn't" : "aren't"} drawn: no ${isReturn(by) ? "price that far back" : "figure"} or market value.`}
            </p>
          </div>
        </div>
      )}
      <MadeOf title="What it's made of" parts={made} note={`Share of its ${amount(s.size.total_cap, region)} market value, by each part's companies`} />
      <FigureStrip figures={figures} label="The theme's main figures" />
      {files}
      {more}
    </Card>
  );
}

/** The theme's buttons row link to its map. */
export function HeatmapLink({ q, region }: { q: string; region: Region }) {
  return <span data-testid="theme-heatmap"><Link className="btn quiet sm" aria-label="Heatmap of this theme" to={`/invest/heatmap?theme=${encodeURIComponent(q)}&region=${region}`}>Heatmap</Link></span>;
}
