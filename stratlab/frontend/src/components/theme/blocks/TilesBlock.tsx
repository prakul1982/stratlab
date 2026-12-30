import { tiles, type Block } from "../docspec";

/** deep206web (the cover promised "the line under a tile is the same figure over the years" and drew none): a tile's figure over the
 *  years as a small line under it, its latest point marked; drawn at its real size (a viewBox of its own pixels). */
function Spark({ values, label }: { values: number[]; label: string }) {
  const W = 120, H = 26, P = 3;
  const lo = Math.min(...values), hi = Math.max(...values), span = hi - lo || 1;
  const x = (i: number) => P + ((W - 2 * P) * i) / (values.length - 1), y = (v: number) => H - P - ((H - 2 * P) * (v - lo)) / span;
  const r1 = (n: number) => Math.round(n * 10) / 10;
  const pts = values.map((v, i) => `${r1(x(i))},${r1(y(v))}`).join(" ");
  return (
    <svg className="te-tile-spark" width={W} height={H} viewBox={`0 0 ${W} ${H}`} role="img" aria-label={label}>
      <polyline points={pts} fill="none" stroke="var(--series-1)" strokeWidth={1.5} strokeLinejoin="round" />
      <circle cx={x(values.length - 1)} cy={y(values[values.length - 1])} r={2.5} fill="var(--series-1)" />
    </svg>
  );
}

/** rel206 (ui-lint R10 on the steel theme at 390: "₹12.61 lakh cr" ran past the screen in a third of a phone's row): three to a row on a phone
 *  only where every printed figure is short enough for its third ("+26.5%", "1,340"); a value in words wraps, so it never counts. */
export const SHORT_FIGURE = 7;
export const thirdsFit = (values: string[]): boolean => values.every((v) => !/\d/.test(v) || v.length <= SHORT_FIGURE);

/** rel218 (the steel theme at 768: "₹12.61 lakh cr" over the "17%" beside it): the width in px the longest printed figure of a row needs at the
 *  figures' 22 px (IBM Plex Sans semibold); a tile is never narrower (docspec.css --te-tile, in steps), so the row takes fewer columns instead. */
const TILE_W = [120, 135, 155, 175, 200, 230];
export const tileMin = (values: string[]): number => {
  const w = (v: string) => [...v].reduce((n, c) => n + (/[.,:' ijl]/.test(c) ? 6.5 : /[rtf]/.test(c) ? 8.6 : /[%Mmw]/.test(c) ? 20 : /[\d₹$A-Z]/.test(c) ? 13.2 : 12.2), 2);
  const need = Math.max(0, ...values.filter((v) => /\d/.test(v)).map(w));
  return TILE_W.find((x) => x >= need) ?? TILE_W[TILE_W.length - 1];
};

/** KPI tiles: a label, the server's display value (with its model id) and a line under it. */
export function TilesBlock({ block }: { block: Block }) {
  const ts = tiles(block);
  if (ts.length === 0) return null;
  const values = ts.map((t) => String(t.value ?? ""));
  return (
    <ul className="te-tiles" data-n={ts.length} data-thirds={thirdsFit(values) ? "1" : undefined} data-w={tileMin(values)} aria-label={block.title || "Key figures"}>
      {ts.map((t, i) => (
        <li key={`${t.label}-${i}`} className="te-tile" style={t.ci != null ? { borderTopColor: `var(--wc-cat-${(t.ci % 8) + 1})` } : undefined}>
          <span className="te-tile-label">{t.label}</span>
          {/* web205 (ui-lint R10 on a narrow tile: "Not applicable" at the figure's size ran into its neighbour): a value in words, not a
              figure, wraps at the label's weight */}
          <span className={`te-tile-value te-num${/\d/.test(String(t.value ?? "")) ? "" : " is-words"}`} data-ref={t.ref}>{t.value}</span>
          {t.sub && <span className="te-tile-sub">{t.sub}</span>}
          {t.series && t.series.length >= 3 && <Spark values={t.series} label={`${t.label} over the years`} />}
        </li>
      ))}
    </ul>
  );
}
