/* The heatmap's arithmetic, kept apart from the page so it can be tested on its own (unit/heatmap.test.mjs): which figure a tile
 * is coloured and sized by, which of the legend's steps that figure falls in, and where each tile sits (a squarified treemap: every
 * tile's area is its share of the whole, drawn as close to a square as the space allows). Facts and geometry only. */

/** One company as the server sends it: `r` its change in percent over PERIODS, in order; `cap` its market value in the market's
 * unit (₹ crore, $ million); `vx` the last day's volume as a multiple of its 20-day average; `tv` the value traded that day. */
export type Tile = { s: string; n: string; sec: string | null; ind: string | null; cap: number | null; px: number | null;
  r: (number | null)[]; vx: number | null; tv: number | null;
  /** a theme's layer, set by the page when the tiles are a theme's companies */
  layer?: string };
export type HeatView = {
  market: "IN" | "US"; universe: string | null; universe_name: string | null; universes: { id: string; name: string }[];
  periods: string[]; as_of: string | null; cap_unit: string; index: { name: string; r: (number | null)[] | null };
  pending: boolean; min_cap: number | null; tiles: Tile[]; members: number; with_prices: number; matching: number; shown: number;
  /** a theme's companies with no closes drawn grey at their stored last price (LIVE6-005); absent from older answers */
  price_only?: number;
  /** Release 241: the first and last day whose closes are held, for a period the reader types; absent before the server kept them */ held?: string[] | null;
} & DayOf;

/** LIVE13A-012/-029: when the figures are of. `live`: the tiles are brought to the live round's prices of a later day than `as_of` (in
 * the session, or the day's last trades after the bell until the evening run stores its closes); `behind`: the latest session has
 * closed and nothing of it is in yet. Both absent from older answers. */
export type LiveOf = { day: string; time: string | null; close: boolean };
export type DayOf = { as_of: string | null; live?: LiveOf | null; behind?: boolean;
  /** LIVE17A-001: the stored day's prices were found off its settled closes (a copy read in the session) and are being read again */
  unsettled?: boolean };

/** The facts line's lead, its bold day and its tail, and the source sentence for an info note: "Prices at 14:00 IST, 18 Nov" while
 * live, "Last trades of 18 Nov" after the bell, "Closes of 17 Nov" with "the latest session's closes are being added" when behind
 * (at 16:05 IST the map said only "Closes of 17 Nov" beside Mood's 18 Nov close), else closesTail. `day` formats an ISO day; `zone`
 * is the market's clock (IST, ET). null before the first run. */
export function dayLine(v: DayOf, open: boolean, what: "map" | "lists", day: (iso: string) => string, zone: string):
  { lead: string; day: string; tail: string; source: string; price: string } | null {
  const lv = v.live;
  if (lv?.day && lv.close) return { lead: "Last trades of ", day: day(lv.day), tail: " · the official closes replace them after the evening run",
    source: `the last trades of ${day(lv.day)}`, price: "Last price" };
  if (lv?.day) return { lead: "Prices at ", day: `${lv.time ? `${lv.time} ${zone}, ` : ""}${day(lv.day)}`,
    tail: ` · the market is open; the ${what} ${what === "map" ? "is" : "are"} redrawn every 15 minutes`,
    source: `prices at ${lv.time ? `${lv.time} ${zone} on ` : ""}${day(lv.day)}`, price: "Last price" };
  if (!v.as_of) return null;
  // LIVE17A-001: never "Closes of 18 Nov" over prices read in that session (TJX +10.20% for a close of +8.05%)
  if (v.unsettled) return { lead: "Prices read during the session of ", day: day(v.as_of), tail: " · the day's closes are being read again and replace them",
    source: `prices read during the session of ${day(v.as_of)}`, price: "Last price" };
  const tail = v.behind ? " · the latest session's closes are being added" : open ? closesTail(open).replace("the map is", what === "map" ? "the map is" : "the lists are") : "";
  return { lead: "Closes of ", day: day(v.as_of), tail, source: `daily closes of ${day(v.as_of)}`, price: "Last close" };
}

/** The note under the map on companies without closes (LIVE6-005): those drawn grey at their last price, and those with neither closes
 *  nor a price, which are left out. null when every company has its closes. */
export function closesNote(v: Pick<HeatView, "members" | "with_prices" | "price_only">, where: string): string | null {
  const n = (x: number) => x.toLocaleString("en-IN");
  const grey = v.price_only ?? 0, gone = Math.max(0, v.members - v.with_prices - grey);
  const parts: string[] = [];
  if (grey) parts.push(`${n(grey)} of the ${n(v.members)} companies ${where} ${grey === 1 ? "has" : "have"} no closes on record yet and ${grey === 1 ? "is" : "are"} shown in grey at the last price.`);
  if (gone) parts.push(`${n(gone)} of the ${n(v.members)} companies ${where} ${gone === 1 ? "has" : "have"} no closes or price on record and ${gone === 1 ? "is" : "are"} not shown.`);
  return parts.length ? parts.join(" ") : null;
}

/** LIVE9A-010: what follows "Closes of <day>" on the facts line. The map is drawn from daily closes; while the market trades it says that day is
 * the last close and when the map is redrawn (at 14:29 ET with the NYSE open it said only "Closes of 13 Nov" beside Mood's live index levels). */
export const closesTail = (open: boolean): string => (open ? ", the last close · the market is open; the map is redrawn after today's close" : "");

export const PERIODS = ["1d", "1w", "1m", "3m", "ytd", "1y"] as const;
export type Period = (typeof PERIODS)[number];
export const PERIOD_LABEL: Record<Period, string> = { "1d": "1 day", "1w": "1 week", "1m": "1 month", "3m": "3 months", ytd: "Year to date", "1y": "1 year" };
export const PERIOD_SHORT: Record<Period, string> = { "1d": "1D", "1w": "1W", "1m": "1M", "3m": "3M", ytd: "YTD", "1y": "1Y" };
export type ColorBy = "change" | "vs" | "volume";
export type SizeBy = "cap" | "equal" | "traded";
export type GroupBy = "sector" | "industry" | "layer" | "none";

export const isPeriod = (v: unknown): v is Period => (PERIODS as readonly string[]).includes(v as string);
const fin = (v: number | null | undefined): v is number => v != null && Number.isFinite(v);

/** A period the map is drawn over: one of the six, or the reader's own days (lib/periods.ts), whose change stands after the six in a row and
 *  whose colour is at its strongest at `full` percent. */
export type Over = Period | { place: number; full: number };
const placeIn = (p: Over): number => (typeof p === "string" ? PERIODS.indexOf(p) : p.place);
const fullIn = (p: Over): number => (typeof p === "string" ? FULL[p] : p.full);

/** The figure a tile is coloured by: its change over the period, that change less the index's (percentage points), or the last
 * day's volume as a multiple of its average. null when the tile (or the index) has no figure. */
export function colorValue(t: Tile, by: ColorBy, period: Over, index: (number | null)[] | null | undefined): number | null {
  if (by === "volume") return fin(t.vx) ? t.vx : null;
  const i = placeIn(period), v = t.r[i];
  if (!fin(v)) return null;
  if (by === "change") return v;
  const base = index?.[i];
  return fin(base) ? Math.round((v - base) * 100) / 100 : null;
}

/** The sectors whose companies did best and worst together, each company weighted by its market value; null with fewer than two to compare. */
export function sectorEnds(tiles: Tile[], place: number): { up: { name: string; r: number }; down: { name: string; r: number } } | null {
  const by = new Map<string, { r: number; w: number; n: number }>();
  for (const t of tiles) {
    const r = t.r[place];
    if (!t.sec || !fin(r) || !fin(t.cap) || t.cap <= 0) continue;
    const g = by.get(t.sec) ?? { r: 0, w: 0, n: 0 };
    by.set(t.sec, { r: g.r + r * t.cap, w: g.w + t.cap, n: g.n + 1 });
  }
  const all = [...by].map(([name, g]) => ({ name, r: g.r / g.w })).sort((a, b) => b.r - a.r);
  return all.length < 2 ? null : { up: all[0], down: all[all.length - 1] };
}

/** A sector's move in words: "up 1.2%", "down 0.6%", and "unchanged" when it is nothing at one decimal. */
export const moveWords = (r: number): string => (Math.abs(r) < 0.05 ? "unchanged" : `${r > 0 ? "up" : "down"} ${Math.abs(r).toFixed(1)}%`);

/** The figure a tile is sized by: market value, one each, or the value traded on the last day. */
export function sizeValue(t: Tile, by: SizeBy): number | null {
  if (by === "equal") return 1;
  const v = by === "cap" ? t.cap : t.tv;
  return fin(v) && v > 0 ? v : null;
}

/** The change at which a period's colour is at its strongest, in percent: a day's 3%, a year's 36%. Each divides by six, so the
 * legend's steps are round figures. */
export const FULL: Record<Period, number> = { "1d": 3, "1w": 6, "1m": 12, "3m": 18, ytd: 30, "1y": 36 };
/** Where the volume colour steps up, as multiples of the 20-day average. */
export const VOLUME_STEPS = [0.5, 1, 1.5, 2, 3];

/** A figure as the map writes it, to one decimal: what its colour goes by, so a block that says −0.5% has the legend's −0.5% colour and a
 * sector that says 0.0% is neither up nor down (31 Dec 2026: Coca-Cola's −0.47% said "−0.5%" in the 0% grey, two sectors' 0.0% were green and red). */
export const asShown = (v: number | null): number | null => (fin(v) ? Math.sign(v) * Number(Math.abs(v).toFixed(1)) || 0 : null);

/** The colour step of a figure: for a change, −3 to 3 (0 within a sixth of the period's full change either side of nothing, then
 * ±1 to half of it, ±2 to all of it, ±3 beyond); for volume, 0 to 5 by VOLUME_STEPS. null for no figure. */
export function step(v: number | null, by: ColorBy, period: Over): number | null {
  if (!fin(v)) return null;
  if (by === "volume") return VOLUME_STEPS.filter((s) => v >= s).length;
  const full = fullIn(period), a = Math.abs(v);
  const n = a < full / 6 ? 0 : a < full / 2 ? 1 : a < full ? 2 : 3;
  return n === 0 ? 0 : v < 0 ? -n : n;
}

/** A step's CSS class: hm-d3 … hm-d1, hm-z, hm-u1 … hm-u3 for a change, hm-v0 … hm-v5 for volume, hm-na without a figure. */
export function stepClass(s: number | null, by: ColorBy): string {
  if (s == null) return "hm-na";
  if (by === "volume") return `hm-v${s}`;
  return s === 0 ? "hm-z" : s > 0 ? `hm-u${s}` : `hm-d${-s}`;
}

const trim = (n: number) => String(Math.round(n * 100) / 100);

/** The legend: each step with the words under it, weakest change in the middle. */
export function legend(by: ColorBy, period: Over): { cls: string; label: string }[] {
  if (by === "volume") {
    return [{ cls: "hm-v0", label: `under ${VOLUME_STEPS[0]}×` }, ...VOLUME_STEPS.map((s, i) => ({ cls: `hm-v${i + 1}`, label: `${s}×${i === VOLUME_STEPS.length - 1 ? " and up" : ""}` }))];
  }
  const full = fullIn(period), unit = by === "vs" ? " pts" : "%";
  const edge = [full, full / 2, full / 6];
  return [
    ...edge.map((e, i) => ({ cls: `hm-d${3 - i}`, label: `−${trim(e)}${unit}` })),
    { cls: "hm-z", label: `0${unit}` },
    ...[...edge].reverse().map((e, i) => ({ cls: `hm-u${i + 1}`, label: `+${trim(e)}${unit}` })),
  ];
}

/** Whether a tile matches what was typed in the search box: the start of its symbol, or any part of its name. */
export function matches(t: Tile, q: string): boolean {
  const want = q.trim().toLowerCase();
  if (!want) return true;
  return t.s.toLowerCase().startsWith(want) || t.n.toLowerCase().includes(want);
}

export type Rect = { x: number; y: number; w: number; h: number };

/** A squarified treemap of `values` (largest first works best) inside `box`: one rectangle per value, each with an area in
 * proportion to its value, laid out in rows along the shorter side so the rectangles stay close to squares. A value that is not
 * above zero gets an empty rectangle. */
export function squarify(values: number[], box: Rect): Rect[] {
  const out: Rect[] = values.map(() => ({ x: box.x, y: box.y, w: 0, h: 0 }));
  const live = values.map((v, i) => ({ v, i })).filter((p) => Number.isFinite(p.v) && p.v > 0);
  const total = live.reduce((n, p) => n + p.v, 0);
  if (!live.length || box.w <= 0 || box.h <= 0) return out;
  const k = (box.w * box.h) / total;
  const area = live.map((p) => p.v * k);
  let { x, y, w, h } = box, at = 0;
  // the worst width-to-height ratio in a row of areas (smallest lo, largest hi, sum) laid along a side of length `side`
  const worst = (lo: number, hi: number, sum: number, side: number) => Math.max((side * side * hi) / (sum * sum), (sum * sum) / (side * side * lo));
  while (at < area.length) {
    const side = Math.min(w, h);
    let end = at + 1, sum = area[at], lo = area[at], hi = area[at];
    while (end < area.length) {
      const a = area[end], lo2 = Math.min(lo, a), hi2 = Math.max(hi, a);
      if (worst(lo2, hi2, sum + a, side) > worst(lo, hi, sum, side)) break;
      sum += a; lo = lo2; hi = hi2; end++;
    }
    const last = end === area.length;
    if (w >= h) {                       // a column down the left of what is left
      const cw = last ? w : sum / h;
      let cy = y;
      for (let j = at; j < end; j++) { const ch = j === end - 1 ? y + h - cy : area[j] / cw; out[live[j].i] = { x, y: cy, w: cw, h: ch }; cy += ch; }
      x += cw; w -= cw;
    } else {                            // a row across the top of what is left
      const rh = last ? h : sum / w;
      let cx = x;
      for (let j = at; j < end; j++) { const rw = j === end - 1 ? x + w - cx : area[j] / rh; out[live[j].i] = { x: cx, y, w: rw, h: rh }; cx += rw; }
      y += rh; h -= rh;
    }
    at = end;
  }
  return out;
}

export type Placed = { tile: Tile; size: number; value: number | null; box: Rect };
export type Group = { name: string; total: number;
  /** the group's own figure: its tiles' colour figures averaged, each weighted by its size */
  value: number | null; box: Rect; head: number; tiles: Placed[] };
export type Layout = { groups: Group[]; left_out: number };

export const HEAD = 20, HEAD_TOUCH = 34;          // a group's name strip, in px; on a phone it is a button a finger can press (32 of it, the gap beside its tiles taken off)
const HEAD_MIN_W = 56, HEAD_MIN_H = 44;

export function groupName(t: Tile, by: GroupBy): string {
  if (by === "none") return "";
  const v = by === "sector" ? t.sec : by === "industry" ? t.ind ?? t.sec : t.layer;
  return v || "Other";
}

/** Every tile's place in a `w` × `h` box: the groups squarified by their totals, then each group's tiles squarified inside it under
 * the group's name. Tiles without a size figure are left out and counted (`left_out`). */
export function layout(tiles: Tile[], o: { size: SizeBy; color: ColorBy; period: Over; group: GroupBy; index?: (number | null)[] | null },
  w: number, h: number, strip = HEAD): Layout {
  const by = new Map<string, Placed[]>();
  let left_out = 0;
  for (const t of tiles) {
    const size = sizeValue(t, o.size);
    if (size == null) { left_out++; continue; }
    const name = groupName(t, o.group);
    if (!by.has(name)) by.set(name, []);
    by.get(name)!.push({ tile: t, size, value: colorValue(t, o.color, o.period, o.index), box: { x: 0, y: 0, w: 0, h: 0 } });
  }
  const groups: Group[] = [...by.entries()].map(([name, list]) => {
    list.sort((a, b) => b.size - a.size || a.tile.s.localeCompare(b.tile.s));
    const total = list.reduce((n, p) => n + p.size, 0);
    const have = list.filter((p) => p.value != null);
    const weight = have.reduce((n, p) => n + p.size, 0);
    const value = weight > 0 ? have.reduce((n, p) => n + p.size * (p.value as number), 0) / weight : null;      // rounded once, where it is written: 0.047 rounded to 0.05 here read +0.1% beside the line's 0.0%
    return { name, total, value, box: { x: 0, y: 0, w: 0, h: 0 }, head: 0, tiles: list };
  });
  groups.sort((a, b) => b.total - a.total || a.name.localeCompare(b.name));
  const boxes = squarify(groups.map((g) => g.total), { x: 0, y: 0, w, h });
  groups.forEach((g, i) => {
    g.box = boxes[i];
    g.head = o.group !== "none" && g.box.w >= HEAD_MIN_W && g.box.h >= HEAD_MIN_H + strip - HEAD ? strip : 0;
    const inner = squarify(g.tiles.map((p) => p.size), { x: g.box.x, y: g.box.y + g.head, w: g.box.w, h: g.box.h - g.head });
    g.tiles.forEach((p, j) => { p.box = inner[j]; });
  });
  return { groups, left_out };
}

/** The words a tile of `w` × `h` px has room for: the font size (15 or 12px; 0 for none) and whether the figure goes under the
 * symbol. `width(text, weight)` is the text's width at 10px in the page's font; a width grows with the size. Nothing is shown
 * that its tile would cut. */
/** One line of 12px words with the tile's padding. */
const TILE_LINE = 18;
export function tileWords(symbol: string, figure: string, w: number, h: number, width: (text: string, weight: number) => number): { px: number; fig: boolean; vert?: boolean; split?: number; clip?: boolean } {
  const room = w - 7;                                                    // the tile's padding and a pixel to spare
  const along = (px: number, r: number) => (width(symbol, 600) * px) / 10 + symbol.length * 0.01 * px <= r;
  const fits = (px: number) => along(px, room), along12 = (part: string) => (width(part, 600) * 12) / 10 + part.length * 0.12;
  // 31 Dec (the review: no words under 12px on any page): two sizes, 15 and 12. A tile with no room for both lines at 12px keeps its symbol alone, and its
  // figure is in the card that hovering or holding it opens; it used to shrink both to 10 or 9px
  const px = w >= 120 && h >= 72 && fits(15) ? 15 : h >= TILE_LINE && fits(12) ? 12 : 0;
  const fig = px > 0 && h >= (px === 15 ? 46 : 34) && (width(figure, 400) * (px === 15 ? 13.8 : 12)) / 10 <= room;
  // LIVE10A-012: a tall, narrow tile too thin for its symbol across (a large Commodities or Industrials tile was left unlabelled) names it
  // down its length
  if (!px && h > w && w >= TILE_LINE && along(12, h - 7)) return { px: 12, fig: false, vert: true };
  // LIVE12A-010: a tile tall enough for two lines but too narrow for a long symbol in one names it over two, rather than not at all
  // owner, 20 Nov ("whatever works and looks good"): never split inside a ticker ("SHRIR/AMFIN"): only at a hyphen or "&" near the middle,
  // where the name breaks anyway; otherwise one line cut with "…" (the full name is the tile's hover), when at least three letters show
  const fitsPart = (part: string) => along12(part) <= room;
  if (!px && h >= 34 && w >= 30 && symbol.length >= 4) {
    const mid = Math.ceil(symbol.length / 2);
    const k = [mid, mid - 1, mid + 1].find((x) => x > 0 && x < symbol.length && /[-&]/.test(symbol[x - 1]));
    if (k !== undefined && fitsPart(symbol.slice(0, k)) && fitsPart(symbol.slice(k))) return { px: 12, fig: false, split: k };
  }
  if (!px && h >= TILE_LINE && w >= 30 && symbol.length >= 4 && fitsPart(`${symbol.slice(0, 3)}…`)) return { px: 12, fig: false, clip: true };
  return { px, fig };
}

/** LIVE10A-012: a group's short name for a head too narrow for its full one ("Fast Moving Con…" was cut); the full name stays its label. */
const GROUP_SHORT: Record<string, string> = {
  "Fast Moving Consumer Goods": "FMCG", "Automobile and Auto Components": "Autos", "Oil Gas & Consumable Fuels": "Oil and gas",
  "Information Technology": "IT", "Media Entertainment & Publication": "Media", "Consumer Discretionary": "Cons. discretionary",
  "Consumer Staples": "Cons. staples", "Communication Services": "Communication", "Construction Materials": "Building materials",
  "Financial Services": "Financials", "Telecommunication": "Telecom", "Metals & Mining": "Metals",
};
/** The name a group goes by where its row has one line for it (Sector rotation, 31 Dec 2026: "Fast Moving Consumer Goods" took two on its button): the short one once the full one is
 * past `most` letters, and there is a short one. The full name stays its label. */
export const groupOnOneLine = (name: string, most = 22): string => (name.length > most && GROUP_SHORT[name]) || name;
export function groupWords(name: string, room: number, width: (text: string, weight: number) => number, px = 12): string {
  const fits = (t: string) => (width(t, 600) * px) / 10 <= room;
  return fits(name) || !GROUP_SHORT[name] ? name : GROUP_SHORT[name];
}
