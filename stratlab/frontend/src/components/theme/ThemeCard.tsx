import { useMemo } from "react";
import { Link } from "react-router-dom";
import { fmtDate, pct, signCls } from "../../lib/format";
import type { Region } from "../../lib/research";
import type { Dive, Prices } from "../../lib/theme";
import { COLOURS, dots, ends, heldPeriods, isReturn, members, middle, partShares, PERIOD_NAME, PLACES, placeOf, SIZES, type Place } from "../../lib/themeCard";
import { amount, filerName } from "../../lib/themeFormat";
import { useViewState } from "../../lib/viewState";
import { moveScale, shortCo } from "../../lib/viz";
import { Working } from "../kit";
import { Box, EmptyBox, FigureTiles, Tag, type FigureTile } from "../kit/blocks";
import { Key, Pick, ReturnsBeside, Swarm, swarmHint, ViewControls } from "../viz";
import { CAP, num, SAY, TICK } from "./says";
import "./theme.css";

const VIEW = { place: "1Y", size: "cap", colour: "place", part: "all" };
const INDEX: Record<string, string> = { SPY: "S&P 500 (SPY)" };
export const indexName = (p: Prices | null) => INDEX[p?.benchmark ?? ""] ?? p?.benchmark ?? "index";
/** Few companies say nothing together: a theme of fewer than three with figures has no picture, and says so. */
const FEW = 3;

/** A theme's first card (the owner's pick, 30 Dec 2026: "card H on top"): how its middle company did against the index, who did best and worst, and every company as a circle.
 * The reader chooses what places, sizes and colours the circles and which part they are of; a press on a period places them by it. The choice is kept. */
export function ThemeCard({ dive, prices, busy, region }: { dive: Dive | null; prices: Prices | null; busy: boolean; region: Region }) {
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
  if (!dive || !dive.sections?.size || all.length < FEW) return dive ? <NoPicture n={all.length} /> : null;
  const index = indexName(prices), yr = prices?.median["1Y"] ? "1Y" as const : prices?.median["3M"] ? "3M" as const : "1M" as const;
  const main = prices?.median[yr] ?? null, bench = prices?.returns?.[yr]?.bench ?? null;
  const had = all.map((c) => px.get(c.symbol)?.ret[yr]).filter((v): v is number => v != null), beat = bench == null ? null : had.filter((v) => v > bench).length;
  // a middle company of 3 in 23 speaks for nobody: no headline until half the companies' prices are in (the live US Gold miners, 27 Dec: −3.8% on 3, −31.5% on 13)
  const priced = all.filter((c) => px.has(c.symbol)).length, early = !!prices && prices.pending > 0 && priced * 2 < all.length;
  const place = PLACES.find((p) => p.value === by)!, far = early && isReturn(by) ? null : ends(got.items), to = (id: string) => `/research/${region}/${encodeURIComponent(id)}`;
  const against = isReturn(by) ? `Against the ${index}` : "Against the middle one", colours = COLOURS.map((c) => (c.value === "place" ? { ...c, label: against } : c));
  const two = view.colour === "above200" ? ["Above its 200-day average", "Below it"] : view.colour === "growth" ? ["Revenue grew", "Revenue fell"] : view.colour === "profit" ? ["A profit", "A loss"] : isReturn(by) ? [`Beat the ${index}`, "Trailed it"] : ["Above the middle company", "At it or below"];
  const key = view.colour === "part" ? partShares(dive).filter((p) => got.items.some((d) => d.part === p.id)).map((p) => ({ tint: p.tint, text: p.name }))
    : (["up", "down", "flat"] as const).map((tone, i) => ({ tone, text: [...two, "No figure"][i] })).filter((k) => got.items.some((d) => d.tone === k.tone));
  return (
    <div className={!prices && busy ? "theme-card wait" : "theme-card"} data-testid="theme-card">
      <Box label="How the theme did, and every company in it">
        {!prices && busy ? <Working label="Reading the companies' prices" /> : (
          <div className="viz-hero-top">
            <div className="viz-hero-side">
              <div>
                <span className="k-stat-k">The middle company, {PERIOD_NAME[yr]}</span>
                <p className={`viz-big ${early ? "" : signCls(main?.median)}`} data-testid="theme-middle">{main && !early ? pct(main.median) : "–"}</p>
                {early ? <p className="k-small" data-testid="theme-reading">Reading share prices: <b>{priced} of {all.length}</b> companies so far</p>
                  : beat != null && had.length > 0 && <p className="k-small" data-testid="theme-beat"><Tag tint={beat * 2 >= had.length ? "green" : "red"}>{beat} of {had.length} beat the {index}</Tag>
                    {had.length < all.length && <span className="theme-far">{had.length} of the theme's {all.length} companies have a price that far back</span>}</p>}
              </div>
              {far && <ul className="theme-ends" aria-label={`The two ends, by ${place.label}`} data-testid="theme-ends">{far.map((d, i) => (
                <li key={d.id}><span>{(isReturn(by) ? ["Best", "Weakest"] : by === "high" ? ["Nearest it", "Furthest"] : ["Highest", "Lowest"])[i]}</span><Link to={to(d.id)}>{shortCo(filerName(d.name))}</Link><b className={isReturn(by) || by === "growth" ? signCls(d.value) : undefined}>{SAY[by](d.value)}</b></li>))}</ul>}
              <ReturnsBeside label={`The theme's middle company against the ${index}`} a="Theme" b={index} at={by} onPick={(p) => set({ place: p })}
                rows={heldPeriods(prices).map((k) => ({ id: k, label: PERIOD_NAME[k], a: early ? null : prices?.median[k]?.median ?? null, b: prices?.returns?.[k]?.bench ?? null }))} />
            </div>
            <div className="viz-hero-main">
              <div className="viz-headline">
                <h2>{isReturn(by) ? `Every company, by its past ${by === "1Y" ? "year" : PERIOD_NAME[by]}` : `Every company, by ${/^[A-Z]{2}|^P\//.test(place.label) ? place.label : place.label.toLowerCase()}`}</h2>
                <ViewControls>
                  <Pick label="Place by" value={by} options={PLACES} fallback={VIEW.place} onChange={(place) => set({ place })} />
                  <Pick label="Size by" value={view.size} options={SIZES} fallback={VIEW.size} onChange={(size) => set({ size })} />
                  <Pick label="Colour by" value={view.colour} options={colours} fallback={VIEW.colour} onChange={(colour) => set({ colour })} />
                  <Pick label="Part" value={view.part} options={[{ value: "all", label: "All" }, ...names.map((n) => ({ value: n, label: n }))]} fallback="all" onChange={(part) => set({ part })} />
                  {changed > 0 && <button type="button" className="viz-reset" onClick={reset}>Reset</button>}
                </ViewControls>
              </div>
              <Swarm items={got.items.map((d) => ({ ...d, name: filerName(d.name), href: to(d.id) }))} label={place.label} scale={scale} say={SAY[by]} tick={TICK[by]}
                mark={line == null ? null : { name: isReturn(by) ? index : "Middle", value: line }}
                worth={(b) => { const c = cap.get(b.id); return [c?.cap ? amount(c.cap, region) : null, c?.part].filter(Boolean).join(", "); }} />
              <div className="theme-key"><Key items={key} />
                <p className="k-note" data-testid="theme-dots">
                  {view.size === "same" ? "" : view.size === "revenue" ? "A bigger circle sells more. " : "A bigger circle is worth more. "}{swarmHint()}
                  {got.missing > 0 && ` ${got.missing} of ${got.of} ${got.missing === 1 ? "isn't" : "aren't"} drawn: no ${isReturn(by) ? "price that far back" : "figure"} or market value.`}
                </p></div>
            </div>
          </div>)}
      </Box>
    </div>
  );
}

const NoPicture = ({ n }: { n: number }) => (
  <EmptyBox icon="layers" name={n ? `${n === 1 ? "One company" : `${n} companies`} with figures in this theme` : "No company in this theme has stored figures yet"}>
    {n ? "Too few to draw against each other: what is known of them is below." : "None is in an official industry of the theme, and none the map named has a description that shows it does the work. Try a more specific theme."}
  </EmptyBox>);

/** The theme in six figures: the first six it has, in this order. */
export function ThemeFigures({ dive, prices, region }: { dive: Dive; prices: Prices | null; region: Region }) {
  const all = members(dive), s = dive.sections;
  if (!s?.size || all.length < FEW) return null;
  const g = s.growth.aggregate.revenue_1y, g3 = s.growth.aggregate.revenue_3y, rev = all.reduce((a, c) => a + (c.revenue ?? 0), 0);
  const tiles: FigureTile[] = [
    s.size.total_cap ? { label: "Market value", value: amount(s.size.total_cap, region), note: s.size.top3_share ? `Top 3 hold ${Math.round(s.size.top3_share)}%` : undefined } : null,
    rev > 0 ? { label: "Revenue", value: amount(rev, region), note: g ? `${pct(g.value)} in a year` : undefined } : null,
    s.medians.ebitda ? { label: "EBITDA margin", value: `${num(s.medians.ebitda.median, dive.ebitda_whole ? 0 : 1)}%`, note: "Middle company" } : s.medians.net ? { label: "Net margin", value: `${num(s.medians.net.median)}%`, note: "Middle company" } : null,
    s.valuation.pe ? { label: "P/E", value: `${num(s.valuation.pe.median)}x`, note: s.valuation.market_pe ? `All listed: ${num(s.valuation.market_pe.median)}x` : "Middle company" } : s.valuation.pb ? { label: "Price to book", value: `${num(s.valuation.pb.median)}x`, note: "Middle company" } : null,
    g3 ? { label: "Growth, 3 years", value: pct(g3.value), note: "A year, added up", tone: g3.value > 0 ? "up" as const : g3.value < 0 ? "down" as const : undefined } : null,
    prices?.above200.n ? { label: "Above 200-day average", value: `${prices.above200.count} of ${prices.above200.n}`, note: "Share price" } : null,
    s.balance.debt_equity ? { label: "Debt to equity", value: `${num(s.balance.debt_equity.median, 2)}x`, note: "Middle company" } : null,
  ].filter((f): f is NonNullable<typeof f> => !!f).slice(0, 6);
  return <FigureTiles tiles={tiles} cols={6} label="The theme's main figures" testId="theme-figures" />;
}

/** The line under the theme's name: how many companies, in how many parts, and the day of its prices. */
export function themeLine(dive: Dive | null, prices: Prices | null): string | undefined {
  if (!dive) return undefined;
  const n = members(dive).length, parts = dive.layers.filter((l) => l.companies.length > 0).length, day = prices?.as_of ?? dive.as_of;
  return n ? `${n.toLocaleString("en-IN")} listed ${n === 1 ? "company" : "companies"}${parts > 1 ? ` in ${parts} parts` : ""}${day ? `, prices of ${fmtDate(day)}` : ""}` : undefined;
}

/** The theme's buttons row link to its map. */
export function HeatmapLink({ q, region }: { q: string; region: Region }) {
  return <span data-testid="theme-heatmap"><Link className="btn quiet sm" aria-label="Heatmap of this theme" to={`/invest/heatmap?theme=${encodeURIComponent(q)}&region=${region}`}>Heatmap</Link></span>;
}
