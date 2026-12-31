import { useEffect, useLayoutEffect, useMemo, useRef, useState, type MouseEvent, type PointerEvent, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { watchSize } from "../../lib/resize";
import { asShown, groupWords, HEAD, HEAD_TOUCH, layout, legend, matches, step, stepClass, tileWords, type ColorBy, type GroupBy, type Over, type Placed, type SizeBy, type Tile } from "../../lib/heatmap";
import "./treemap.css";

/* The heatmap's drawing: a treemap of tiles, each a link to its company's page, sized and coloured by the figures the page picks
 * (lib/heatmap.ts does the arithmetic). A tile big enough shows its symbol and its figure, so the colour is never the only signal;
 * every tile says both in its tooltip and to a screen reader, and the page's Table view lists them all. */

const GAP = 2;                    // the surface showing between two tiles, in px
const TIP_W = 250;

// A tile shows its symbol and its figure only at a size they fit at, so no word is ever cut by its tile's edge: each text is
// measured once in the page's own font (at 10px; a width grows with the size), and again once the fonts have loaded.
let pen: CanvasRenderingContext2D | null | undefined;
const measured = new Map<string, number>();
/** A text's width at 10px in the page's font. */
export function textWidth(text: string, weight: number): number {
  const key = `${weight}|${text}`;
  const hit = measured.get(key);
  if (hit != null) return hit;
  if (pen === undefined) pen = typeof document === "undefined" ? null : document.createElement("canvas").getContext("2d");
  if (!pen) return text.length * 6.8;
  pen.font = `${weight} 10px ${getComputedStyle(document.body).fontFamily}`;
  const w = pen.measureText(text).width;
  measured.set(key, w);
  return w;
}
export type TreemapProps = {
  tiles: Tile[]; size: SizeBy; color: ColorBy; period: Over; group: GroupBy; index?: (number | null)[] | null;
  /** what was typed in the search box: tiles that don't match fade */
  query?: string;
  /** a tile's address and its figure as text ("+1.2%") */
  href: (t: Tile) => string; figure: (v: number | null) => string;
  /** the tooltip's lines for a tile */
  tip: (p: Placed) => ReactNode;
  label: string;
  /** a group's strip pressed: seen alone */ onGroup?: (name: string) => void; /** the one seen alone now */ alone?: string;
  /** at least this tall (the map over the whole screen) */ tall?: number;
};

/** The drawing's height for its width: wider than tall on a desktop, taller than wide on a phone; shorter when there are only a few
 * tiles, and taller when there are many, so an average tile keeps room for its symbol (a phone's map of 200 tiles is about three
 * screens long, and scrolls with the page). */
export function mapHeight(width: number, tiles: number): number {
  if (width <= 0) return 0;
  const few = tiles <= 12 ? 0.7 : tiles <= 40 ? 0.85 : 1;
  if (width < 640) return Math.round(Math.min(1500, Math.max(Math.max(360, Math.min(720, width * 1.45)) * few, (tiles * 1850) / width)));
  return Math.round(Math.min(900, Math.max(Math.max(420, Math.min(700, width * 0.56)) * few, (tiles * 1500) / width)));
}

export function Treemap({ tiles, size, color, period, group, index, query = "", href, figure, tip, label, onGroup, alone, tall = 0 }: TreemapProps) {
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  const [hover, setHover] = useState<{ p: Placed; x: number; y: number } | null>(null);
  const [, setFonts] = useState(0);
  useEffect(() => {
    let live = true;
    document.fonts?.ready.then(() => { if (live) { measured.clear(); setFonts((n) => n + 1); } }).catch(() => undefined);
    return () => { live = false; };
  }, []);
  // the width read before the first paint (LIVE10A-012: drawn first at its 360px floor, the map then grew to its real height, 833px for 500
  // tiles at 1280, and moved the legend and the page under it: CLS 0.154)
  useLayoutEffect(() => {
    const el = box.current;
    if (!el) return;
    const read = () => setWidth(Math.floor(el.clientWidth));
    read();
    return watchSize(el, read);
  }, []);
  const height = Math.max(tall, mapHeight(width, tiles.length));
  const laid = useMemo(() => (width > 0 ? layout(tiles, { size, color, period, group, index }, width, height, onGroup && width < 640 ? HEAD_TOUCH : HEAD) : null), [tiles, size, color, period, group, index, width, height, !onGroup]);
  const searching = query.trim() !== "";
  const move = (p: Placed) => (e: MouseEvent) => {
    const r = box.current?.getBoundingClientRect();
    if (r) setHover({ p, x: e.clientX - r.left, y: e.clientY - r.top });
  };
  // a small tile says its symbol alone, so a finger's first press opens the tile's card with every figure, and a second goes to its page, as on every other picture
  const touch = useRef(false), first = useRef(false);
  const down = (p: Placed) => (e: PointerEvent) => { touch.current = e.pointerType === "touch"; first.current = touch.current && hover?.p.tile.s !== p.tile.s; if (touch.current) move(p)(e); };
  // a finger's card stays when the page moves under it (a late part coming in above sends "the mouse left"); the next press anywhere else puts it away
  useEffect(() => {
    if (!hover || !touch.current) return;
    const away = (e: Event) => { if (!(e.target as Element | null)?.closest?.(".hm-tile") || !box.current?.contains(e.target as Node)) setHover(null); };
    document.addEventListener("pointerdown", away);
    return () => document.removeEventListener("pointerdown", away);
  }, [hover]);
  const tipLeft = hover ? Math.max(0, Math.min(width - TIP_W, hover.x + 14 + TIP_W > width ? hover.x - TIP_W - 10 : hover.x + 14)) : 0;
  const tipUp = !!hover && hover.y > height * 0.55;
  return (
    <div className="hm-map" ref={box} role="group" aria-label={label} style={{ height: width > 0 ? height : undefined }} onMouseLeave={() => { if (!touch.current) setHover(null); }}>
      {laid?.groups.map((g) => (
        <div key={g.name || "all"} className="hm-group" role="group" aria-label={g.name ? `${g.name}${g.value != null ? `, ${figure(g.value)}` : ""}` : undefined}>
          {g.head > 0 && (
            <GroupHead name={g.name} alone={alone === g.name} onGroup={onGroup} at={{ left: g.box.x + GAP / 2, top: g.box.y + GAP / 2, width: Math.max(0, g.box.w - GAP), height: g.head - GAP / 2 }}>
              <span className="hm-group-name">{groupWords(g.name, Math.max(0, g.box.w - GAP) - 12 - (g.value != null && g.box.w >= 150 ? (textWidth(figure(g.value), 500) * 12) / 10 + 8 : 0), textWidth)}</span>
              {g.value != null && g.box.w >= 150 && <span className={`hm-group-fig${color === "volume" ? "" : asShown(g.value)! > 0 ? " k-up" : asShown(g.value)! < 0 ? " k-down" : ""}`}>{figure(g.value)}</span>}
            </GroupHead>
          )}
          {g.tiles.map((p) => {
            const w = Math.max(0, p.box.w - GAP), h = Math.max(0, p.box.h - GAP);
            if (w < 1 || h < 1) return null;
            const cls = stepClass(step(asShown(p.value), color, period), color);
            const text = figure(p.value);
            const { px, fig, vert, split, clip } = tileWords(p.tile.s, text, w, h, textWidth);
            const scale = (px === 15 ? " lg" : "") + (vert ? " vert" : "");
            const off = searching && !matches(p.tile, query);
            return (
              <Link key={p.tile.s} to={href(p.tile)} tabIndex={-1} className={`hm-tile ${cls}${scale}${off ? " off" : searching ? " hit" : ""}`}
                style={{ left: p.box.x + GAP / 2, top: p.box.y + GAP / 2, width: w, height: h }}
                aria-label={`${p.tile.n}, ${text}`} onMouseEnter={move(p)} onMouseMove={move(p)}
                onPointerDown={down(p)} onClick={(e) => { if (first.current) { e.preventDefault(); first.current = false; } }}>
                {/* the link's name says both in words; the tile's own letters are the picture */}
                {px > 0 && <span className={split ? "hm-sym two" : clip ? "hm-sym clip" : "hm-sym"} aria-hidden="true">{split ? <>{p.tile.s.slice(0, split)}<wbr />{p.tile.s.slice(split)}</> : p.tile.s}</span>}
                {fig && <span className="hm-fig" aria-hidden="true">{text}</span>}
              </Link>
            );
          })}
        </div>
      ))}
      {hover && (
        <div className={`hm-tip${tipUp ? " up" : ""}`} aria-hidden="true" style={{ left: tipLeft, top: tipUp ? undefined : hover.y + 16, bottom: tipUp ? height - hover.y + 10 : undefined, width: TIP_W }}>
          {tip(hover.p)}{touch.current && <span className="viz-tip-go">Press it again for its page</span>}
        </div>
      )}
    </div>
  );
}

/** A group's strip over its tiles: a button that shows that group alone, where the page can. */
function GroupHead({ name, alone, onGroup, at, children }: { name: string; alone: boolean; onGroup?: (name: string) => void; at: { left: number; top: number; width: number; height: number }; children: ReactNode }) {
  return onGroup ? <button type="button" className="hm-group-head" style={at} aria-label={alone ? "See every group again" : `See ${name} alone`} aria-pressed={alone} title={alone ? "See every group again" : `See ${name} alone`} onClick={() => onGroup(name)}>{children}</button>
    : <div className="hm-group-head" aria-hidden="true" style={at}>{children}</div>;
}

/** The legend under the map: each colour step with the figure it starts at. */
export function TreemapLegend({ color, period, title }: { color: ColorBy; period: Over; title: string }) {
  const steps = legend(color, period);
  return (
    <div className="hm-legend" role="group" aria-label={title}>
      <span className="hm-legend-title">{title}</span>
      <span className="hm-legend-steps">
        {steps.map((s) => <span key={s.cls} className={`hm-legend-step ${s.cls}`}>{s.label}</span>)}
        <span className="hm-legend-step hm-na">no figure</span>
      </span>
    </div>
  );
}
