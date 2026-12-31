/* The sums behind the "spread" pictures (Release 241): every company, fund or issue as one circle along a scale, in one row or several. Kept apart from the
 * drawing so each is checked by its own test. */

export interface Dot { id: string; /** its place on the scale the page chose (already stretched, for a scale that isn't straight) */ at: number; size: number }
export interface Put { x: number; y: number; r: number }

type Fit = { min: number; max: number; big: number; small?: number; pad?: number };
const drawable = <T extends Dot>(items: T[]) => items.filter((d) => d.size > 0 && Number.isFinite(d.at)).sort((a, b) => b.size - a.size || a.at - b.at);
const place = (o: Fit, w: number) => (v: number, r: number) => Math.max(r + 1, Math.min(w - r - 1, (Math.max(o.min, Math.min(o.max, v)) - o.min) / (o.max - o.min) * w));
/** One row with its circles at a given size, the largest first; null when they don't all find room. */
function tryRow<T extends Dot>(all: T[], w: number, h: number, o: Fit, top: number, big: number, small: number): (T & Put)[] | null {
  const pad = o.pad ?? 1.2, X = place(o, w), out: (T & Put)[] = [];
  const free = (x: number, y: number, r: number) => out.every((p) => Math.abs(p.x - x) >= p.r + r + pad || (p.x - x) ** 2 + (p.y - y) ** 2 >= (p.r + r + pad) ** 2);
  const column = (x: number, r: number): number | null => {
    for (let d = 0; d <= h / 2 - r; d += 1) for (const s of d ? [1, -1] : [1]) if (free(x, h / 2 + s * d, r)) return h / 2 + s * d;
    return null;
  };
  for (const d of all) {
    const r = Math.max(small, Math.sqrt(d.size / top) * big), x0 = X(d.at, r), reach = Math.max(6, r);
    let x = x0, y = column(x0, r);
    for (let e = 2; y == null && e <= reach; e += 2) for (const s of [1, -1]) { const t = Math.max(r + 1, Math.min(w - r - 1, x0 + s * e)); y = column(t, r); if (y != null) { x = t; break; } }
    if (y == null) return null;
    out.push({ ...d, x, y, r });
  }
  return out;
}

/** Circles along several rows, each at its own place across and as near its row's middle as it fits. A place with no room left moves its circle a few pixels sideways
 * before anything overlaps; the largest shrinks until all of them fit, in every row alike, so two circles of one size are worth the same wherever they stand.
 * `min` and `max` are the scale's ends: a value past one sits at it. */
export function packLanes<T extends Dot>(rows: { items: T[]; h: number }[], w: number, o: Fit): (T & Put)[][] {
  const all = rows.map((r) => drawable(r.items)), top = Math.max(0, ...all.map((r) => r[0]?.size ?? 0));
  if (!(top > 0) || w <= 0 || o.max <= o.min || rows.some((r, i) => all[i].length > 0 && r.h <= 0)) return rows.map(() => []);
  const room = Math.min(...rows.filter((_, i) => all[i].length).map((r) => r.h / 2 - 1));
  for (let big = Math.min(o.big, room), small = Math.min(o.small ?? 4, big); ; ) {
    const out = all.map((r, i) => (r.length ? tryRow(r, w, rows[i].h, o, top, big, small) : []));
    if (out.every((r) => r != null)) return out as (T & Put)[][];
    if (big > small * 1.3) big *= 0.88;
    else if (small > 1.8) { small *= 0.85; big = small; }
    else { const X = place(o, w); return all.map((r, i) => out[i] ?? r.map((d) => ({ ...d, r: small, x: X(d.at, small), y: rows[i].h / 2 }))); }       // more circles than the row has room for
  }
}
/** Circles along one row, the same way. */
export const packRow = <T extends Dot>(items: T[], w: number, h: number, o: Fit): (T & Put)[] => packLanes([{ items, h }], w, o)[0];

export interface Tick { at: number; text: string; /** drawn before the others when there isn't room for all */ keep?: boolean }
export interface DrawnTick { x: number; text: string; anchor: "start" | "middle" | "end" }
/** The scale's marks that fit under it without touching: the kept ones and the two ends first, the rest where there is room. */
export function fitTicks(ticks: Tick[], X: (v: number) => number, w: number, char = 7.3): DrawnTick[] {
  const wide = (t: Tick) => t.text.length * char;
  const place = (t: Tick) => {
    const x = X(t.at), half = wide(t) / 2;
    return x + half > w ? { x: w, a: w - wide(t), b: w, anchor: "end" as const } : x - half < 0 ? { x: 0, a: 0, b: wide(t), anchor: "start" as const } : { x, a: x - half, b: x + half, anchor: "middle" as const };
  };
  const last = ticks.length - 1;
  const order = ticks.map((t, i) => ({ t, i, first: t.keep ? 0 : i === 0 || i === last ? 1 : 2 })).sort((p, q) => p.first - q.first || p.i - q.i);
  const taken: { a: number; b: number }[] = [], out: (DrawnTick & { i: number })[] = [];
  for (const { t, i } of order) {
    const p = place(t);
    if (taken.some((k) => p.a < k.b + 8 && p.b > k.a - 8)) continue;
    taken.push(p);
    out.push({ x: p.x, text: t.text, anchor: p.anchor, i });
  }
  return out.sort((p, q) => p.i - q.i).map(({ x, text, anchor }) => ({ x, text, anchor }));
}

/** A place already written on (a line's own words, a name over a circle): from, to, top and end. */
export interface Taken { a: number; b: number; t: number; e: number }
/** The least room between two names on one line: closer than this, "Lam Research" and "KLA" read as one name (30 Dec 2026). */
export const APART = 10;
/** Where the names beside small circles stand: over the circle, else at its right, its left or under it, clear of every circle and of the other names. One
 * with no clear place is left out (the pointer still says it, and the page's list has it). */
export function placeCalls<T extends Put & { call?: string }>(put: T[], w: number, h: number, char = 8.2, taken: Taken[] = []): { item: T; x: number; y: number }[] {
  const out: { item: T; x: number; y: number; a: number; b: number }[] = [];
  for (const p of put) {
    if (!p.call) continue;
    const half = (p.call.length * char) / 2, mid = Math.max(half, Math.min(w - half, p.x));
    for (const [x, y] of [[mid, Math.max(11, p.y - p.r - 6)], [p.x + p.r + 5 + half, p.y + 4], [p.x - p.r - 5 - half, p.y + 4], [mid, p.y + p.r + 14]]) {
      const a = x - half, b = x + half;
      if (a < 0 || b > w || y > h || put.some((c) => { const dx = Math.max(a - c.x, 0, c.x - b), dy = Math.max(y - 10 - c.y, 0, c.y - y - 2); return dx * dx + dy * dy < c.r * c.r; })
        || out.some((k) => a < k.b + APART && b > k.a - APART && Math.abs(k.y - y) < 14) || taken.some((k) => a < k.b + APART && b > k.a - APART && y - 11 < k.e && y + 3 > k.t)) continue;
      out.push({ item: p, x, y, a, b });
      break;
    }
  }
  return out.map(({ item, x, y }) => ({ item, x, y }));
}

/** The middle of a set of figures (the average of the two middle ones for an even count). */
export function middle(values: (number | null | undefined)[]): number | null {
  const v = values.filter((x): x is number => x != null && Number.isFinite(x)).sort((a, b) => a - b);
  if (!v.length) return null;
  const m = v.length >> 1;
  return v.length % 2 ? v[m] : (v[m - 1] + v[m]) / 2;
}

/** A lane's name in the room at its left, on one line or two; a longer one ends in "…" (its table says it whole). */
export function twoLines(name: string, w: number, char = 7.1): string[] {
  const most = Math.max(6, Math.floor(w / char));
  if (name.length <= most) return [name];
  let a = "";
  const words = name.split(" ");
  while (words.length && (a ? `${a} ${words[0]}` : words[0]).length <= most) a = a ? `${a} ${words.shift()}` : words.shift()!;
  if (!a) return [`${name.slice(0, most - 1)}…`];
  const b = words.join(" ");
  return b.length <= most ? [a, b] : [a, `${b.slice(0, most - 1).trimEnd()}…`];
}

export interface Tag { id: string; text: string; x: number; y: number; anchor: "start" | "end" | "middle" }
/** Names beside the circles too small to hold them, the largest circle first: right of it, left, under or over it, wherever nothing is in the way yet and the row
 * has room; one with no room is left to the pointer. `lines`: places down the picture a name may not cross (a row's middle line). */
export function tagsBeside(put: (Put & { id: string; tag?: string })[], o: { left: number; right: number; top: number; bottom: number; lines?: number[] }, char = 7.2, high = 13, taken: Taken[] = []): Tag[] {
  const out: Tag[] = [], boxes: { a: number; b: number; t: number; e: number; id?: string }[] = put.map((p) => ({ a: p.x - p.r - 1, b: p.x + p.r + 1, t: p.y - p.r - 1, e: p.y + p.r + 1, id: p.id }));
  boxes.push(...taken);
  for (const p of [...put].sort((a, b) => b.r - a.r)) {
    if (!p.tag) continue;
    const w = p.tag.length * char, mid = high / 2;
    const spots: [number, number, Tag["anchor"], number][] = [[p.x + p.r + 5, p.y, "start", 0], [p.x - p.r - 5, p.y, "end", w], [p.x, p.y + p.r + mid + 2, "middle", w / 2], [p.x, p.y - p.r - mid - 2, "middle", w / 2]];
    for (const [x, y, anchor, back] of spots) {
      const box = { a: x - back, b: x - back + w, t: y - mid, e: y + mid };
      if (box.a < o.left || box.b > o.right || box.t < o.top || box.e > o.bottom || boxes.some((k) => k.id !== p.id && k.a < box.b + (k.id ? 2 : APART) && k.b > box.a - (k.id ? 2 : APART) && k.t < box.e && k.e > box.t) || o.lines?.some((l) => l > box.a - 2 && l < box.b + 2)) continue;
      boxes.push(box);
      out.push({ id: p.id, text: p.tag, x, y: y + 4.5, anchor });
      break;
    }
  }
  return out;
}
