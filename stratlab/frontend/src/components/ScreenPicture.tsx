import { useMemo } from "react";
import { bigMoney, fall, pct, ratio } from "../lib/format";
import { screenCap, screenNum, type Region } from "../lib/research";
import type { Bound, RangeId, ScreenMeta, ScreenResult } from "../lib/screens";
import type { Spread } from "../lib/scatter";
import { Pick, Scatter, SpreadSlider, ViewControls, type Dot } from "./viz";
import { Info } from "./ui";
import "./screenpic.css";

export const PIC_DEFAULT = { x: "market_cap", y: "chg_1y", size: "same", colour: "one" };
export type PicView = typeof PIC_DEFAULT;

const SIGNED = new Set<string>(["chg_1m", "chg_3m", "chg_1y", "from_high", "sales_cagr_3y", "sales_cagr_5y", "profit_cagr_3y", "profit_cagr_5y"]);
const LOG = new Set<string>(["market_cap", "vol_x", "pe"]);

/** A measure's figure in the words of its own unit. */
export function measureText(id: string, v: number | null | undefined, region: Region): string {
  if (v == null) return "–";
  if (id === "market_cap") return screenCap(v, region);
  if (id === "from_high") return v < 0 ? fall(v) : pct(v);
  if (SIGNED.has(id)) return pct(v);
  if (id === "debt_equity" || id === "vol_x") return `${ratio(v)}×`;
  if (id === "pe") return `${screenNum(v, 1)}×`;
  return screenNum(v, id === "div_yield" ? 2 : 1, "%");
}
/** The same, as short as a scale's mark or a filter's own line needs. */
const short = (id: string, v: number, region: Region) => id === "market_cap" ? bigMoney(v * (region === "IN" ? 1e7 : 1e6), region === "IN" ? "INR" : "USD").replace(/\.0+(?= )/, "")
  : LOG.has(id) || id === "debt_equity" ? `${Number(v.toPrecision(3))}×` : SIGNED.has(id) ? pct(v, Math.abs(v) < 10 && v % 1 ? 1 : 0) : `${Number(v.toFixed(1))}%`.replace("-", "−");

const LABEL: Partial<Record<string, string>> = { market_cap: "Market value", chg_1m: "1-month change", chg_3m: "3-month change", chg_1y: "1-year change", vol_x: "Volume against average", from_high: "From 52-week high",
  sales_cagr_3y: "Revenue growth, 3y", sales_cagr_5y: "Revenue growth, 5y", profit_cagr_3y: "Profit growth, 3y", profit_cagr_5y: "Profit growth, 5y", roe: "ROE", roce: "ROCE", pe: "P/E", opm: "EBITDA margin",
  net_margin: "Net margin", debt_equity: "Debt to equity", div_yield: "Dividend yield", promoters: "Promoter holding" };
const COLOURS = [{ value: "one", label: "One colour" }, { value: "chg_1m", label: "1-month move" }, { value: "chg_3m", label: "3-month move" }, { value: "chg_1y", label: "1-year move" }, { value: "stage", label: "Stage" }, { value: "red_flags", label: "Red-flag filings" }];
const SIZES = [{ value: "same", label: "All alike" }, { value: "market_cap", label: "Market value" }, { value: "vol_x", label: "Volume against average" }];

export const picColumns = (v: PicView): string[] => [...new Set([v.x, v.y, ...(v.size === "same" ? [] : [v.size]), ...(v.colour === "one" ? [] : [v.colour])])];

/** Every company that matches as a circle, placed by any two of the Screener's figures (Release 241). */
export function ScreenPicture({ meta, out, region, view, set }: { meta: ScreenMeta; out: ScreenResult | null; region: Region; view: PicView; set: (p: Partial<PicView>) => void }) {
  const measures = meta.ranges.map((r) => ({ value: r.id as string, label: LABEL[r.id] ?? r.label }));
  const stages = new Map(meta.stages.map((s) => [s.id, s.label.replace(/^Stage \d+ \((.*)\)$/, "$1")]));
  const name = (id: string) => measures.find((m) => m.value === id)?.label ?? id;
  const p = out?.points;
  const { dots, blank } = useMemo(() => {
    if (!p) return { dots: [] as Dot[], blank: 0 };
    const at = (id: string) => p.columns.indexOf(id) + 4, ix = at(view.x), iy = at(view.y), is = view.size === "same" ? -1 : at(view.size), ic = view.colour === "one" ? -1 : at(view.colour);
    // the answer is for the choices it was asked with; while a new one is on its way the old circles stay
    if (ix < 4 || iy < 4) return { dots: [], blank: 0 };
    const all: Dot[] = [];
    let none = 0;
    for (const r of p.rows) {
      const x = r[ix] as number | null, y = r[iy] as number | null, c = ic < 4 ? null : (r[ic] as number | null);
      if (x == null || y == null || (LOG.has(view.x) && x <= 0) || (LOG.has(view.y) && y <= 0)) { none++; continue; }
      const tone = ic < 4 ? "s1" : c == null ? "flat" : view.colour === "stage" ? `s${c}` : view.colour === "red_flags" ? (c > 0 ? "down" : "s1") : c > 0 ? "up" : c < 0 ? "down" : "flat";
      all.push({ id: r[0], name: r[1], x, y, size: is < 4 ? undefined : (r[is] as number | null) ?? 0, tone, href: `/research/${region}/${encodeURIComponent(r[0])}`,
        facts: [...(r[2] ? [{ k: "", v: r[2] }] : []), ...(view.x === "market_cap" || view.y === "market_cap" ? [] : [{ k: "Market value", v: measureText("market_cap", r[3], region) }]),
          ...[...new Set([view.x, view.y, ...(view.size === "same" ? [] : [view.size])])].map((id) => ({ k: name(id), v: measureText(id, r[at(id)] as number | null, region) })),
          ...(ic < 4 || [view.x, view.y].includes(view.colour) ? [] : [{ k: view.colour === "stage" ? "Stage" : view.colour === "red_flags" ? "Red-flag filings, 3 months" : name(view.colour), v: c == null ? "–" : view.colour === "stage" ? `${c} (${stages.get(c) ?? ""})` : view.colour === "red_flags" ? String(c) : measureText(view.colour, c, region) }])] });
    }
    return { dots: all, blank: none };
  }, [p, view.x, view.y, view.size, view.colour, region]); // eslint-disable-line react-hooks/exhaustive-deps
  const xAxis = useMemo(() => ({ label: name(view.x), log: LOG.has(view.x), fmt: (v: number) => short(view.x, v, region) }), [view.x, region]); // eslint-disable-line react-hooks/exhaustive-deps
  const yAxis = useMemo(() => ({ label: name(view.y), log: LOG.has(view.y), fmt: (v: number) => short(view.y, v, region) }), [view.y, region]); // eslint-disable-line react-hooks/exhaustive-deps
  const drawn = p ? p.rows.length : 0;
  const notes = [p && p.of > drawn ? `The ${drawn.toLocaleString("en-IN")} largest of ${p.of.toLocaleString("en-IN")} matches are drawn.` : "", blank ? `${blank.toLocaleString("en-IN")} without one of the two figures ${blank === 1 ? "isn't" : "aren't"} drawn.` : ""].filter(Boolean).join(" ");
  const key = view.colour === "stage" ? meta.stages.map((s) => ({ c: `s${s.id}`, t: s.label })) : view.colour === "red_flags" ? [{ c: "down", t: "At least one red-flag filing in 3 months" }, { c: "s1", t: "None" }]
    : view.colour === "one" ? [] : [{ c: "up", t: "Up" }, { c: "down", t: "Down" }];
  return (
    <div className="scr-pic">
      <div className="viz-headline">
        <h3>{name(view.x)} across, {name(view.y).replace(/^([A-Z])(?=[a-z])/, (c) => c.toLowerCase())} up</h3>
        <ViewControls>
          <Pick label="Across" value={view.x} options={measures} onChange={(x) => set({ x })} fallback={PIC_DEFAULT.x} />
          <Pick label="Up" value={view.y} options={measures} onChange={(y) => set({ y })} fallback={PIC_DEFAULT.y} />
          <Pick label="Size by" value={view.size} options={SIZES} onChange={(size) => set({ size })} fallback={PIC_DEFAULT.size} />
          <Pick label="Colour by" value={view.colour} options={COLOURS} onChange={(colour) => set({ colour })} fallback={PIC_DEFAULT.colour} />
        </ViewControls>
      </div>
      {out && dots.length === 0 ? <div className="viz-scatter scr-none"><p className="k-note">{out.total === 0 ? "Nothing to draw." : "None of these companies has both figures."}</p></div>
        : <Scatter dots={dots} x={xAxis} y={yAxis} label="Companies that match" testId="screen-picture" />}
      <div className="scr-pic-foot">
        {key.length > 0 && <ul className="viz-key">{key.map((k) => <li key={k.t}><i className={k.c} />{k.t}</li>)}</ul>}
        <p className="k-note" data-testid="screen-picture-note">Each circle is a match; press one for its figures.{notes ? ` ${notes}` : ""}</p>
      </div>
    </div>
  );
}

const GROUPS: [string, RangeId[]][] = [
  ["Size and price", ["market_cap", "chg_1y", "chg_3m", "chg_1m", "from_high", "vol_x"]],
  ["Growth", ["sales_cagr_3y", "sales_cagr_5y", "profit_cagr_3y", "profit_cagr_5y"]],
  ["Margins and returns", ["net_margin", "opm", "roe", "roce"]],
  ["Valuation, dividends, debt and holding", ["pe", "div_yield", "debt_equity", "promoters"]],
];
export type Draft = Partial<Record<RangeId, { min: string; max: string }>>;

/** Every number filter as a picture of where the companies sit, with its two handles and its two boxes (Release 241). */
export function RangeFilters({ meta, spreads, draft, bounds, bad, region, onSet }: { meta: ScreenMeta; spreads: Partial<Record<RangeId, Spread>> | null; draft: Draft; bounds: Partial<Record<RangeId, Bound>>; bad: Set<string>; region: Region;
  onSet: (k: RangeId, side: "min" | "max", v: string) => void }) {
  const known = new Set(GROUPS.flatMap(([, ids]) => ids)), rest = meta.ranges.filter((r) => !known.has(r.id)).map((r) => r.id);
  const said = (id: RangeId) => {
    const b = bounds[id], t = (v: number) => short(id, v, region);
    return !b ? "Any" : b.min != null && b.max != null ? `${t(b.min)} to ${t(b.max)}` : b.min != null ? `${t(b.min)} or more` : `Up to ${t(b.max!)}`;
  };
  return (
    <div className="screens-ranges" role="group" aria-label="Filters on figures: at least and at most">
      {[...GROUPS, ...(rest.length ? [["More", rest] as [string, RangeId[]]] : [])].map(([title, ids]) => {
        const rows = ids.map((id) => meta.ranges.find((r) => r.id === id)).filter((r) => r !== undefined);
        return rows.length > 0 && (
          <section key={title} aria-label={title}>
            <h3>{title}</h3>
            {rows.map((r) => {
              const s = spreads?.[r.id], b = bounds[r.id], unit = r.unit === "%" ? "%" : r.unit === "x" ? "×" : region === "IN" ? "₹ cr" : "$ m";
              return (
                <div key={r.id} className="scr-range" data-range={r.id} data-on={b ? "" : undefined}>
                  <div className="scr-range-head"><span className="screens-fname"><span>{r.label}</span><Info label={`What is ${r.label}?`}>{r.help}</Info></span><span className="scr-range-said">{said(r.id)}</span></div>
                  {s ? <SpreadSlider label={r.label} spread={s} min={b?.min ?? null} max={b?.max ?? null} fmt={(v) => measureText(r.id, v, region)} onChange={(side, v) => onSet(r.id, side, v == null ? "" : String(v))} />
                    : !spreads && <div className="viz-spread" aria-hidden="true" />}
                  <div className="scr-range-boxes">
                    {(["min", "max"] as const).map((side) => (
                      <span key={side} className="k-input-unit">
                        <input className="k-input" inputMode="decimal" value={draft[r.id]?.[side] ?? ""} placeholder={side === "min" ? "At least" : "At most"} aria-label={`${r.label}: ${side === "min" ? "at least" : "at most"}`}
                          aria-invalid={bad.has(`${r.id}.${side}`) || undefined} onChange={(e) => onSet(r.id, side, e.target.value)} />
                        <span className="u" aria-hidden="true">{unit}</span>
                      </span>))}
                  </div>
                  {(bad.has(`${r.id}.min`) || bad.has(`${r.id}.max`)) && <span className="k-note k-down">Enter a plain number, like 15 or -10.</span>}
                  {bad.has(`${r.id}.order`) && <span className="k-note k-down" role="alert">"At least" is above "at most": no company can meet this.</span>}
                </div>);
            })}
          </section>);
      })}
    </div>
  );
}
