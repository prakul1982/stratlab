/* The sums behind the pictures of many companies at once (Release 241): where each circle sits, the round ends of a scale, which names have room.
 * Kept apart from the drawing (components/viz/Plot.tsx) so each is checked by its own test. */

/** The middle of a list; null for none. */
export function median(values: (number | null | undefined)[]): number | null {
  const v = values.filter((x): x is number => x != null && Number.isFinite(x)).sort((a, b) => a - b);
  if (!v.length) return null;
  const m = v.length >> 1;
  return v.length % 2 ? v[m] : (v[m - 1] + v[m]) / 2;
}

const ROUND = [1, 2, 3, 4, 6, 8, 10, 15, 20, 25, 30, 40, 50, 60, 80, 100, 150, 200, 300, 500, 1000];
/** A scale's end either side of nothing: the round figure at or above nearly every move (all but the `out` furthest share, who sit at the end, which
 * then says "or more"). `over` and `under`: whether any went past it. */
export function evenScale(values: (number | null | undefined)[], out = 0.01): { end: number; ticks: number[]; over: boolean; under: boolean } {
  const a = values.filter((x): x is number => x != null && Number.isFinite(x)).map(Math.abs).sort((x, y) => x - y);
  const at = a.length ? a[Math.max(0, Math.ceil(a.length * (1 - out)) - 1)] : 1;
  const end = ROUND.find((r) => r >= at) ?? ROUND[ROUND.length - 1];
  return { end, ticks: [-end, -end / 2, 0, end / 2, end], over: values.some((v) => v != null && v > end), under: values.some((v) => v != null && v < -end) };
}

/** The marks of a scale that multiplies, each `by` times the one before, that lie inside the figures. */
export function timesTicks(lo: number, hi: number, by: number, from = 1): number[] {
  if (!(lo > 0) || !(hi > lo)) return [];
  const out: number[] = [];
  let t = from;
  while (t / by >= lo) t /= by;
  while (t < lo) t *= by;
  for (; t <= hi && out.length < 12; t *= by) out.push(t);
  return out;
}

export interface SwarmItem { x: number; size: number }
export interface SwarmSpot { i: number; x: number; y: number; r: number }
/** Circles as near a middle line as they fit, the largest first, each at its own `x`. Where a column is full a circle steps aside by as little as it can
 * (a few pixels: its own figure is in its card), and when even that has no room the largest circle shrinks and all are set again. Fast enough for a
 * thousand: each is held only against the circles across from it. */
export function swarmSpots(items: SwarmItem[], w: number, h: number, o: { big: number; small?: number; pad?: number }): SwarmSpot[] {
  const all = items.map((t, i) => ({ ...t, i })).filter((t) => t.size > 0 && Number.isFinite(t.x)).sort((a, b) => b.size - a.size);
  if (!all.length || w <= 0 || h <= 0) return [];
  const pad = o.pad ?? 1, top = all[0].size;
  let small = o.small ?? 2.4;
  const mid = h / 2;
  for (let big = o.big; ; big *= 0.9) {
    const put: SwarmSpot[] = [];
    let wide = 0, ok = true;
    const yAt = (x: number, r: number): number | null => {
      if (r > mid) return null;
      const no: [number, number][] = [];
      for (const p of put) {
        const dx = Math.abs(p.x - x), need = p.r + r + pad;
        if (dx >= need) continue;
        const dy = Math.sqrt(need * need - dx * dx);
        no.push([p.y - dy, p.y + dy]);
      }
      const free = (y: number) => y - r >= 0 && y + r <= h && no.every(([a, b]) => y <= a + 1e-6 || y >= b - 1e-6);
      if (free(mid)) return mid;
      let best: number | null = null;
      for (const [a, b] of no) for (const y of [a, b]) if ((best == null || Math.abs(y - mid) < Math.abs(best - mid)) && free(y)) best = y;
      return best;
    };
    for (const t of all) {
      const r = Math.max(small, Math.sqrt(t.size / top) * big), x0 = Math.max(r + 0.5, Math.min(w - r - 0.5, t.x));
      let x = x0, y = yAt(x0, r);
      for (let e = 1; y == null && e <= 26; e += 1) for (const s of [1, -1]) {
        const q = x0 + s * e * 1.5;
        if (q - r < 0 || q + r > w) continue;
        y = yAt(q, r);
        if (y != null) { x = q; break; }
      }
      if (y == null) { ok = false; break; }
      wide = Math.max(wide, r);
      put.push({ i: t.i, x, y, r });
    }
    if (ok) return put;
    if (big <= small) { if (small <= 1) return put; small *= 0.8; }
  }
}

/** `n` seats in a half ring, as a parliament is drawn: left to right, each row as full as it is long. `W` wide; `r` the seat's own size. */
export function ringSeats(n: number, W: number, o: { rows?: number; hole?: number } = {}): { seats: { x: number; y: number }[]; r: number; h: number; hole: number } {
  if (n <= 0 || W <= 0) return { seats: [], r: 0, h: 0, hole: 0 };
  const R = W / 2, share = o.hole ?? 0.43;
  // as many rows as leave the seats as far apart along a row as the rows are from each other
  const area = Math.PI / 2 * R * R * (1 - share * share), cell = Math.sqrt(area / n);
  const rows = o.rows ?? Math.max(1, Math.round(R * (1 - share) / cell));
  const step = rows > 1 ? R * (1 - share) / rows : R * (1 - share);
  const radius = Array.from({ length: rows }, (_, k) => R * share + step * (k + 0.5));
  const sum = radius.reduce((a, b) => a + b, 0);
  const each = radius.map((q) => Math.floor(n * q / sum));
  let left = n - each.reduce((a, b) => a + b, 0);
  for (let k = rows - 1; left > 0; k = (k - 1 + rows) % rows) { each[k]++; left--; }
  const gap = Math.min(step, ...radius.map((q, k) => (each[k] > 1 ? Math.PI * q / (each[k] - 1) : step)));
  const r = Math.max(1, gap * 0.4), h = R + r + 1;
  const seats = radius.flatMap((q, k) => Array.from({ length: each[k] }, (_, i) => {
    const a = each[k] > 1 ? Math.PI * (1 - i / (each[k] - 1)) : Math.PI / 2;
    return { a, x: R + Math.cos(a) * q, y: R - Math.sin(a) * q, q };
  }));
  seats.sort((p, q) => q.a - p.a || p.q - q.q);
  return { seats: seats.map(({ x, y }) => ({ x, y })), r, h, hole: R * share };
}

export interface NameSpot { i: number; x: number; y: number; end: boolean }
/** Which marks get their name beside them: in the order given (the furthest out first), right of the mark, else left of it, and only where it covers no
 * other name, no other mark, and stays inside. `width`: the name's width in pixels. */
export function nameSpots(marks: { x: number; y: number; r: number; text: string }[], order: number[], w: number, o: { most: number; left?: number; width?: (t: string) => number }): NameSpot[] {
  const wide = o.width ?? ((t: string) => [...t].reduce((n, c) => n + (/[A-Z&@]/.test(c) ? (/[MW]/.test(c) ? 10.6 : 8.3) : 7), 0)), left = o.left ?? 0;
  const boxes: [number, number, number, number][] = [], out: NameSpot[] = [];
  for (const i of order) {
    if (out.length >= o.most) break;
    const m = marks[i], tw = wide(m.text);
    for (const end of [false, true]) {
      const x = end ? m.x - m.r - 5 - tw : m.x + m.r + 5;
      if (x < left || x + tw > w) continue;
      const box: [number, number, number, number] = [x - 3, m.y - 8, x + tw + 3, m.y + 8];
      if (boxes.some((b) => box[0] < b[2] && box[2] > b[0] && box[1] < b[3] && box[3] > b[1])) continue;
      if (marks.some((b) => b !== m && b.x + b.r > box[0] + 2 && b.x - b.r < box[2] - 2 && b.y + b.r > box[1] + 3 && b.y - b.r < box[3] - 3)) continue;
      boxes.push(box); out.push({ i, x: end ? m.x - m.r - 5 : x, y: m.y, end });
      break;
    }
  }
  return out;
}

/** The words under a row of days: a month's name where it starts ("Mar"; January says its year), the day itself up to four months, each with
 * `room` pixels at least and none cut by an edge. */
export function dayTicks(days: string[], w: number, room = 74): { i: number; x: number; t: string }[] {
  const n = days.length;
  if (n < 2 || w <= 0) return [];
  const X = (i: number) => (i + 0.5) / n * w, at = (d: string) => new Date(`${d.slice(0, 10)}T00:00:00Z`);
  const M = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], mon = (d: string) => M[Number(d.slice(5, 7)) - 1], yr = (d: string) => d.slice(0, 4);
  const span = (at(days[n - 1]).getTime() - at(days[0]).getTime()) / 86_400_000, long = span > 400;
  const all = span < 130 ? days.map((d, i) => ({ i, t: `${Number(d.slice(8, 10))} ${mon(d)}` }))
    : days.flatMap((d, i) => (i && d.slice(0, 7) !== days[i - 1].slice(0, 7) ? [{ i, t: long ? `${mon(d)} ${yr(d)}` : d.slice(5, 7) === "01" ? yr(d) : mon(d) }] : []));
  const every = Math.max(1, Math.ceil(all.length / Math.max(1, Math.floor(w / (long ? room + 22 : room)))));
  const edge = long ? 32 : 22;
  return all.filter((_, k) => (all.length - 1 - k) % every === 0).map((m) => ({ ...m, x: span < 130 ? Math.max(edge, Math.min(w - edge, X(m.i))) : X(m.i) })).filter((m) => m.x >= edge && m.x <= w - edge)
    // the last one, moved in from the edge to stay whole, may reach the one before it: the last is kept
    .filter((m, k, put) => k === put.length - 1 || put[k + 1].x - m.x >= edge * 2 + 4);
}
