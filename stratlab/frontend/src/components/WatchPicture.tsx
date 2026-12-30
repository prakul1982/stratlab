import { Card } from "./kit";
import { AxisBars, Pick, PictureWait, Scatter, ViewControls, type Dot } from "./viz";
import { usePhone } from "./kit";
import { fall, fmtDate, pct, price } from "../lib/format";
import { screenCap, type Region } from "../lib/research";
import { barsOf, crossTitle, moveName, moveOf, overAverage, priceOf, WATCH_AXES, WATCH_COLORS, WATCH_MOVES, WATCH_SIZES, WATCH_VIEW, WATCH_WAYS, watchCount, type WatchRow, type WatchView } from "../lib/watchPage";

const WAYS = [{ value: "two", label: "Circles" }, { value: "one", label: "Bars" }];
const said = (key: string, v: number) => (key === "high" ? (v < 0 ? fall(v) : pct(v, 1)) : pct(v, 1));
const stageTone = (s: number | null) => (s == null ? "flat" : `s${s}`);

/** Every company on the list in one picture (Release 246): placed by its change over two periods, or a bar each for one. A phone opens on the bars. */
export function WatchPicture({ rows, view: f, set, days, region, wait, failed }: { rows: WatchRow[]; view: WatchView; set: (p: Partial<WatchView>) => void; days: string[]; region: Region; wait: boolean; failed: boolean }) {
  const phone = usePhone(), usual = phone ? "one" : "two", pic = f.pic || usual, us = region === "US", cur = us ? "USD" : "INR";
  const custom = days.length > 1 ? { kind: "dates" as const, min: days[0], max: days[days.length - 1] } : undefined, colour = us && f.color === "red" ? WATCH_VIEW.color : f.color;
  const draw = <Pick label="Draw" value={pic} options={WAYS} fallback={usual} onChange={(v) => set({ pic: v === usual ? "" : v })} testId="watch-draw" />;
  const tone = (r: WatchRow) => { const o = overAverage(r); return colour === "stage" ? stageTone(r.stage) : colour === "red" ? (r.red == null ? "flat" : r.red > 0 ? "down" : "s1") : colour === "day" ? (r.day == null ? "flat" : r.day > 0 ? "up" : r.day < 0 ? "down" : "flat") : o == null ? "flat" : o ? "up" : "down"; };
  const facts = (r: WatchRow, more: string[]) => [...(priceOf(r) == null ? [] : [{ k: "Price", v: price(priceOf(r)!, cur) }]), ...(r.cap == null ? [] : [{ k: "Market value", v: screenCap(r.cap, region) }]),
    ...[...new Set([...more, "day", "m1", "m3", "y1"])].flatMap((k) => { const v = moveOf(r, k, days); return v == null ? [] : [{ k: moveName(k), v: said(k, v) }]; }), ...(r.ahead[0] ? [{ k: "Next", v: `${r.ahead[0].text}, ${fmtDate(r.ahead[0].date, { year: false })}` }] : [])];
  const dots: Dot[] = pic === "one" ? [] : rows.flatMap((r) => { const x = moveOf(r, f.x, days), y = moveOf(r, f.y, days); return x == null || y == null ? [] : [{ id: r.symbol, name: r.name ?? r.symbol, short: r.name ?? r.symbol, x, y, size: f.size === "same" ? undefined : r.cap ?? 0, tone: tone(r), href: `/research/${region}/${encodeURIComponent(r.symbol)}`, facts: facts(r, [f.x, f.y]) }]; });
  const bars = pic === "one" ? barsOf(rows, f.per, f.way, days) : [], drawn = pic === "one" ? bars.length : dots.length, none = rows.length - drawn;
  const key = colour === "stage" ? [["s1", "Stage 1, flat"], ["s2", "Stage 2, rising"], ["s3", "Stage 3, topping"], ["s4", "Stage 4, falling"]] : colour === "red" ? [["down", "A red-flag filing in 3 months"], ["s1", "None"]] : colour === "day" ? [["up", "Up in the last session"], ["down", "Down"]]
    : [["up", "Price above its 200-day average"], ["down", "Below it"]];
  const axis = (k: string) => ({ label: moveName(k), fmt: (v: number) => pct(v, Math.abs(v) < 10 && v % 1 ? 1 : 0) });
  const note = [`${watchCount(rows)}${none > 0 && drawn > 0 ? "." : ""}`, none > 0 && drawn > 0 ? `${none} without ${pic === "one" ? "that figure" : "both figures"} ${none === 1 ? "isn't" : "aren't"} drawn.` : ""].filter(Boolean).join(" ");
  return (
    <Card className="viz-card" label="Your list, drawn" testId="watch-picture">
      <div className="viz-part">
        <div className="viz-headline"><h2>{pic === "one" ? "How each one moved" : crossTitle(f.x, f.y)}</h2>
          <ViewControls>
            {pic === "one" ? <>
              <Pick label="Period" value={f.per} fallback="m1" options={WATCH_MOVES} custom={custom} onChange={(per) => set({ per })} />
              <Pick label="Sort" value={f.way} fallback="best" options={WATCH_WAYS} onChange={(way) => set({ way })} testId="watch-way" />
            </> : <>
              <Pick label="Across" value={f.x} fallback="m1" options={WATCH_AXES} custom={custom} onChange={(x) => set({ x })} />
              <Pick label="Up" value={f.y} fallback="y1" options={WATCH_AXES} custom={custom} onChange={(y) => set({ y })} />
              <Pick label="Size by" value={f.size} fallback="cap" options={WATCH_SIZES} onChange={(size) => set({ size })} />
              <Pick label="Colour by" value={colour} fallback="avg" options={us ? WATCH_COLORS.filter((o) => o.value !== "red") : WATCH_COLORS} onChange={(color) => set({ color })} />
            </>}
            {draw}
          </ViewControls></div>
        {wait ? <PictureWait high={phone ? Math.max(rows.length, 1) * 30 : 340} label="Reading what is stored about each company" />
          : drawn === 0 ? <div className="watch-none"><p className="k-note" data-testid="watch-undrawn">{failed ? "The stored figures couldn't be read just now. The list below has the prices." : `No ${pic === "one" ? "change over that period" : "changes over those two periods"} stored for ${rows.length === 1 ? "this company" : "these companies"} yet.`}</p></div>
          : pic === "one" ? <AxisBars label={`Each company's change, ${moveName(f.per)}`} rows={bars.map(({ r, v }) => ({ id: r.symbol, name: r.name ?? r.symbol, value: v, text: said(f.per, v) }))} testId="watch-bars"
              tip={(id) => { const r = rows.find((x) => x.symbol === id)!; return <><b>{r.name ?? id}</b>{facts(r, [f.per]).map((x) => <span key={x.k}>{x.k} <strong>{x.v}</strong></span>)}</>; }} />
          : <Scatter dots={dots} x={axis(f.x)} y={axis(f.y)} label="Companies you're watching" testId="watch-scatter" />}
        <div className="watch-foot">
          {pic === "two" && <ul className="viz-keys">{key.map(([c, t]) => <li key={t}><i className={c} />{t}</li>)}</ul>}
          <p className="k-note" data-testid="watch-note">{wait ? "\u00a0" : note}</p></div>
      </div>
    </Card>
  );
}
