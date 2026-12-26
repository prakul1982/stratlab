/* The sums behind the "spread" pictures (Release 241): every company, fund or issue as one circle along a scale, in one row or several. Kept apart from the
 * drawing so each is checked by its own test. */

export interface Dot { id: string; /** its place on the scale the page chose (already stretched, for a scale that isn't straight) */ at: number; size: number }
export interface Put { x: number; y: number; r: number }

/** Circles along one row, the largest first, each at its own place across and as near the row's middle as it fits. A place with no room left moves its circle
 * a few pixels sideways before anything overlaps; the largest shrinks until they all fit. `min` and `max` are the scale's ends: a value past one sits at it. */
export function packRow<T extends Dot>(items: T[], w: number, h: number, o: { min: number; max: number; big: number; small?: number; pad?: number }): (T & Put)[] {
  const all = items.filter((d) => d.size > 0 && Number.isFinite(d.at)).sort((a, b) => b.size - a.size || a.at - b.at);
  if (!all.length || w <= 0 || h <= 0 || o.max <= o.min) return [];
  const pad = o.pad ?? 1.2, top = all[0].size;
  const X = (v: number, r: number) => Math.max(r + 1, Math.min(w - r - 1, (Math.max(o.min, Math.min(o.max, v)) - o.min) / (o.max - o.min) * w));
  for (let big = Math.min(o.big, h / 2 - 1), small = Math.min(o.small ?? 4, big); ; ) {
    const out: (T & Put)[] = [];
    const free = (x: number, y: number, r: number) => out.every((p) => Math.abs(p.x - x) >= p.r + r + pad || (p.x - x) ** 2 + (p.y - y) ** 2 >= (p.r + r + pad) ** 2);
    const column = (x: number, r: number): number | null => {
      for (let d = 0; d <= h / 2 - r; d += 1) for (const s of d ? [1, -1] : [1]) if (free(x, h / 2 + s * d, r)) return h / 2 + s * d;
      return null;
    };
    let ok = true;
    for (const d of all) {
      const r = Math.max(small, Math.sqrt(d.size / top) * big), x0 = X(d.at, r), reach = Math.max(6, r);
      let x = x0, y = column(x0, r);
      for (let e = 2; y == null && e <= reach; e += 2) for (const s of [1, -1]) { const t = Math.max(r + 1, Math.min(w - r - 1, x0 + s * e)); y = column(t, r); if (y != null) { x = t; break; } }
      if (y == null) { ok = false; break; }
      out.push({ ...d, x, y, r });
    }
    if (ok) return out;
    if (big > small * 1.3) big *= 0.88;
    else if (small > 1.8) { small *= 0.85; big = small; }
    else return all.map((d) => ({ ...d, r: small, x: X(d.at, small), y: h / 2 }));       // more circles than the row has room for
  }
}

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

/** Where the names beside small circles stand: over the circle, else at its right, its left or under it, clear of every circle and of the other names. One
 * with no clear place is left out (the pointer still says it, and the page's list has it). */
export function placeCalls<T extends Put & { call?: string }>(put: T[], w: number, h: number, char = 8.2): { item: T; x: number; y: number }[] {
  const out: { item: T; x: number; y: number; a: number; b: number }[] = [];
  for (const p of put) {
    if (!p.call) continue;
    const half = (p.call.length * char) / 2, mid = Math.max(half, Math.min(w - half, p.x));
    for (const [x, y] of [[mid, Math.max(11, p.y - p.r - 6)], [p.x + p.r + 5 + half, p.y + 4], [p.x - p.r - 5 - half, p.y + 4], [mid, p.y + p.r + 14]]) {
      const a = x - half, b = x + half;
      if (a < 0 || b > w || y > h || put.some((c) => { const dx = Math.max(a - c.x, 0, c.x - b), dy = Math.max(y - 10 - c.y, 0, c.y - y - 2); return dx * dx + dy * dy < c.r * c.r; })
        || out.some((k) => a < k.b + 4 && b > k.a - 4 && Math.abs(k.y - y) < 14)) continue;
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
