/* The sums behind the scatter and the slider pictures (Release 241): scales with round marks, where a circle's name fits, and a slider's place as a value.
 * Kept apart from the drawing, each checked in unit/scatter.test.mjs. */

export interface Scale { min: number; max: number; ticks: number[]; log: boolean; /** some values lie past an end and are drawn at it */ over: boolean; under: boolean }

/** A round step that cuts `span` into about `n` parts: 1, 2, 2.5 or 5 times a power of ten. */
export function niceStep(span: number, n = 5): number {
  const raw = span / Math.max(1, n), p = 10 ** Math.floor(Math.log10(raw || 1)), m = raw / p;
  return (m <= 1 ? 1 : m <= 2 ? 2 : m <= 2.5 ? 2.5 : m <= 5 ? 5 : 10) * p;
}

const at = (sorted: number[], q: number) => sorted[Math.max(0, Math.min(sorted.length - 1, Math.round(q * (sorted.length - 1))))];

/** An axis for these values with round marks. It holds the middle of them (2% to 97%): a few far ones are drawn at its end rather than pressing the rest
 * into a corner. A short list (under 25) is held whole. `log`: a scale of multiples (market values), only where every value is above zero. */
export function axisScale(values: number[], o: { log?: boolean; n?: number; zero?: boolean; /** every value inside, however far one is */ whole?: boolean } = {}): Scale {
  const v = values.filter((x) => Number.isFinite(x) && (!o.log || x > 0)).sort((a, b) => a - b);
  if (!v.length) return { min: 0, max: 1, ticks: [0, 1], log: false, over: false, under: false };
  const few = o.whole || v.length < 25;
  let lo = few ? v[0] : at(v, 0.02), hi = few ? v[v.length - 1] : at(v, 0.97);
  if (o.log) {
    if (hi / lo < 1.5) { lo /= 1.5; hi *= 1.5; }
    const all: number[] = [];
    for (let e = Math.floor(Math.log10(lo)); e <= Math.ceil(Math.log10(hi)); e++) for (const m of [1, 2, 5]) all.push(m * 10 ** e);
    let inside = all.filter((t) => t >= lo * 0.999 && t <= hi * 1.001);
    if (inside.length < 3) {          // a narrow range: marks between the 1, 2 and 5
      const fine: number[] = [];
      for (let e = Math.floor(Math.log10(lo)); e <= Math.ceil(Math.log10(hi)); e++) for (const m of [1, 1.5, 2, 3, 4, 5, 7]) fine.push(Number((m * 10 ** e).toPrecision(6)));
      const got = fine.filter((t) => t >= lo * 0.999 && t <= hi * 1.001);
      if (got.length >= 3) inside = got;
    }
    let ticks = inside.length >= 2 ? inside : all.filter((t) => t >= lo / 2.6 && t <= hi * 2.6);
    while (ticks.length > (o.n ?? 5) + 1) ticks = ticks.filter((_, i) => i % 2 === 0);
    const min = Math.min(lo, ticks[0]) / 1.08, max = Math.max(hi, ticks[ticks.length - 1]) * 1.08;
    return { min, max, ticks, log: true, over: v[v.length - 1] > max, under: v[0] < min };
  }
  if (o.zero) { lo = Math.min(lo, 0); hi = Math.max(hi, 0); }
  if (hi - lo < 1e-9) { const pad = Math.abs(hi) * 0.1 || 1; lo -= pad; hi += pad; }
  const step = niceStep(hi - lo, o.n ?? 5), min = Math.floor(lo / step + 1e-9) * step, max = Math.ceil(hi / step - 1e-9) * step;
  const ticks: number[] = [];
  for (let i = 0; min + i * step <= max + step * 1e-6; i++) ticks.push(Number((min + i * step).toPrecision(12)));
  return { min, max, ticks, log: false, over: v[v.length - 1] > max, under: v[0] < min };
}

/** A value's place on a scale, 0 to 1; one past an end is at it. */
export function placeOn(s: Pick<Scale, "min" | "max" | "log">, v: number): number {
  const g = s.log ? Math.log : (x: number) => x;
  const c = Math.max(s.min, Math.min(s.max, v));
  return (g(c) - g(s.min)) / (g(s.max) - g(s.min));
}

export interface Spot { id: string; x: number; y: number; r: number }
export interface NameSpot { id: string; x: number; y: number; end: boolean }

/** Which circles get their name beside them: in the order given (the most telling first), to the right or else the left, where it covers neither another
 * name nor another circle, and stays inside the picture. Then over or under it (only where the picture has few enough for every name). The rest say theirs when pointed at. */
export function placeNames(spots: Spot[], w: number, h: number, o: { most?: number; char?: number; /** where the picture starts (its marks are to the left) */ from?: number; text?: (id: string) => string } = {}): NameSpot[] {
  const out: (NameSpot & { x0: number; x1: number })[] = [], char = o.char ?? 7.8;
  for (const p of spots) {
    if (out.length >= (o.most ?? 24)) break;
    const len = (o.text?.(p.id) ?? p.id).length * char, y = p.y + 4;
    if (y < 10 || y > h) continue;
    for (const end of [false, true]) {
      const x = end ? p.x - p.r - 5 : p.x + p.r + 5, x0 = end ? x - len : x, x1 = end ? x : x + len;
      if (x0 < (o.from ?? 0) || x1 > w) continue;
      if (out.some((q) => x0 < q.x1 + 4 && x1 > q.x0 - 4 && Math.abs(y - q.y) < 14)) continue;
      if (spots.some((q) => q !== p && q.x + q.r > x0 - 2 && q.x - q.r < x1 + 2 && Math.abs(q.y - p.y) < q.r + 7)) continue;
      out.push({ id: p.id, x, y, end, x0, x1 });
      break;
    }
  }
  // a picture few enough for every name says one it had no room for beside its circle over it, or else under it
  if (spots.length <= (o.most ?? 24)) for (const p of spots) {
    if (out.some((q) => q.id === p.id)) continue;
    const len = (o.text?.(p.id) ?? p.id).length * char, x0 = Math.max(o.from ?? 0, Math.min(w - len, p.x - len / 2)), x1 = x0 + len;
    const y = [p.y - p.r - 6, p.y + p.r + 15].find((y) => y >= 10 && y <= h && !out.some((q) => x0 < q.x1 + 4 && x1 > q.x0 - 4 && Math.abs(y - q.y) < 14)
      && !spots.some((q) => q !== p && q.x + q.r > x0 - 2 && q.x - q.r < x1 + 2 && Math.abs(q.y - (y - 4)) < q.r + 7));
    if (y != null) out.push({ id: p.id, x: x0, y, end: false, x0, x1 });
  }
  return out.map(({ id, x, y, end }) => ({ id, x, y, end }));
}

/* ---------- a slider over a picture of where everything sits ---------- */
export interface Spread { lo: number; hi: number; log: boolean; bins: number[]; n: number }
export const NOTCHES = 200;

/** A notch as a value, rounded so a drag gives 15, not 14.873. The two ends mean "no limit" and give null. */
export function notchValue(s: Spread, notch: number): number | null {
  if (notch <= 0 || notch >= NOTCHES) return null;
  const t = notch / NOTCHES;
  if (s.log) {
    const v = Math.exp(Math.log(s.lo) + t * (Math.log(s.hi) - Math.log(s.lo)));
    return Number(v.toPrecision(2));
  }
  const step = niceStep((s.hi - s.lo), NOTCHES / 2), v = s.lo + t * (s.hi - s.lo);
  return Number((Math.round(v / step) * step).toPrecision(10));
}

/** Where a typed limit puts its handle; none typed is the slider's end. */
export function valueNotch(s: Spread, v: number | null | undefined, side: "min" | "max"): number {
  if (v == null || !Number.isFinite(v)) return side === "min" ? 0 : NOTCHES;
  if (s.log && v <= 0) return 0;
  return Math.round(placeOn({ min: s.lo, max: s.hi, log: s.log }, v) * NOTCHES);
}

/** The value a handle takes when it moves from one notch to another. The values are rounded, so one key press can round back to where the handle stood: it then goes on
 * to the next value that does move it, and a handle can always be walked from end to end. */
export function pulledTo(s: Spread, side: "min" | "max", from: number, to: number): number | null {
  const d = Math.sign(to - from);
  if (!d) return notchValue(s, to);
  for (let n = to; ; n += d) {
    const v = notchValue(s, n);
    // the lowest limit pulled to the far right end, or the highest to the far left: it stays at its last value (the end means "no limit" only on a handle's own side)
    if (v == null && (side === "min") === (d > 0)) return notchValue(s, d > 0 ? NOTCHES - 1 : 1);
    if (v == null || (valueNotch(s, v, side) - from) * d > 0) return v;
  }
}
