/* The sums behind the site's pictures (Release 241), kept apart from the drawing so each is checked by its own test: no figure is typed in a
 * picture, and one that isn't there is left out, never guessed. */
import { bigMoney, fmtDate, pct, price } from "./format";
import { perYear } from "./halfYears";
import { metricText } from "./researchFormat";
import type { Company, MetricItem } from "./research";

/* ---------- a company's six figures ---------- */
export interface Figure { label: string; value: string; note?: string; tone?: "up" | "down" }

const CRORE = 1e7;
const item = (c: Company, label: RegExp, group?: RegExp): MetricItem | null => {
  for (const g of c.metrics) if (!group || group.test(g.title)) for (const m of g.items) if (label.test(m.label) && (m.value != null || m.text)) return m;
  return null;
};
/** "Sep 2026 vs Sep 2025" is a quarter's growth: "Quarter to Sep 2026" ("Half-year to Sep 2026" for a company that files twice a year); any other note is said as it stands. */
export const growthNote = (note?: string): string | undefined => {
  const m = note?.match(/^([A-Z][a-z]{2} \d{4}) vs [A-Z][a-z]{2} \d{4}$/);
  const half = note?.match(/^(Half-year to [A-Z][a-z]{2} \d{4}) vs /);
  return m ? `Quarter to ${m[1]}` : half ? half[1] : note?.replace(/ vs the 12 before$/, "");
};
/** What a figure is counted over, short enough for its place in the row: a long note keeps its first part ("Year to Dec 2025") or gives way to its period
 * (the full note is under Key numbers). */
const over = (m: MetricItem): string | undefined => {
  const head = m.note?.split(":")[0].replace(/, as filed$/, "");
  return head && head.length <= 34 ? head : m.period?.replace(/ vs the 12 before$/, "") ?? head;
};
const times = (c: Company, m: MetricItem) => (m.value == null ? metricText(m, c.currency) : `${metricText(m, c.currency)}x`);

/** The six figures under a company's picture. A lender has its own (bad loans and capital, never an EBITDA margin or debt to equity); a figure the
 * company doesn't report gives its place to the next one that says something about it. */
export function cardFigures(c: Company, most = 6): Figure[] {
  const ccy = c.currency, out: Figure[] = [], seen = new Set<string>();
  const add = (f: Figure | null) => { if (f && !seen.has(f.label) && out.length < most) { seen.add(f.label); out.push(f); } };
  const plain = (label: string, m: MetricItem | null, note?: string): Figure | null =>
    m && { label, value: m.unit === "x" ? times(c, m) : metricText(m, ccy), note: note ?? over(m) };
  const rate = (label: string, m: MetricItem | null): Figure | null =>
    m && { label, value: metricText(m, ccy), note: growthNote(over(m)), tone: m.value == null || m.value === 0 ? undefined : m.value > 0 ? "up" : "down" };

  const q = c.quarters, four = (xs?: (number | null)[]) => { const l = (xs ?? []).slice(-perYear(q)); return l.length === perYear(q) && l.every((v) => v != null) ? (l as number[]).reduce((a, b) => a + b, 0) : null; };
  const sales = c.region === "IN" ? four(q?.sales) : null, made = c.region === "IN" ? four(q?.profit) : null;
  const ps = item(c, /^P\/S$/)?.value ?? (c.market_cap && sales && sales > 0 && !c.bank ? c.market_cap / (sales * CRORE) : null);
  add(c.market_cap != null ? { label: "Market value", value: bigMoney(c.market_cap, ccy), note: ps != null ? `${ps.toFixed(1)}x its yearly sales` : undefined } : null);

  const pe = item(c, /^P\/E$/), fwd = item(c, /^Fwd P\/E$/);
  if (pe) add(plain("P/E", pe, fwd?.value != null ? `${metricText(fwd, ccy)}x on next year's estimates` : undefined));
  else if (made != null && made < 0) add({ label: "P/E", value: "No profit", note: `${bigMoney(Math.abs(made) * CRORE, ccy)} loss, 12 months` });
  else if (fwd) add(plain("Forward P/E", fwd));

  const bv = item(c, /^Book value$/), pb = item(c, /^P\/B$/);
  add(plain("Price to book", pb, bv?.value != null ? `Book value ${metricText(bv, ccy).replace(/\.00$/, "")}` : undefined));

  const grow = item(c, /^Latest YoY$/, /^(Sales|Revenue) growth$/) ?? item(c, /^Revenue YoY$/);
  if (c.bank) {
    add(plain("Return on equity", item(c, /^ROE$/)));
    const net = item(c, /^Net NPA$/), gross = item(c, /^Gross NPA$/);
    add(plain("Gross bad loans", gross, net?.value != null ? `Net ${metricText(net, ccy)}${gross && over(gross) ? `, ${over(gross)}` : ""}` : undefined));
    add(plain("Core capital (CET1)", item(c, /^CET1 ratio$/)));
    add(rate("Revenue growth", grow));
    add(plain("Net margin", item(c, /^Net margin$/)));
    add(plain("Return on assets", item(c, /^ROA$/)));
  } else {
    add(rate(c.region === "IN" ? "Sales growth" : "Revenue growth", grow));
    add(plain("EBITDA margin", item(c, /^EBITDA margin$/)) ?? plain("Operating margin", item(c, /^Operating margin$/)));
    const owed = item(c, /^Debt$/), de = item(c, /^Total debt \/ equity$/), lt = item(c, /^Long-term debt \/ equity$/);
    add(plain("Debt to equity", de, owed?.value != null ? `Debt ${metricText(owed, ccy)}` : undefined));
    if (!de) add(plain("Long-term debt to equity", lt));
    add(plain("Return on equity", item(c, /^ROE$/)));
    add(plain("Net margin", item(c, /^Net margin$/)));
  }
  add(plain("Dividend yield", item(c, /^Div yield$/)));
  add(plain("1-year return", item(c, /^(1Y return|1Y)$/)));
  return out;
}

/* ---------- a share's returns ---------- */
export type Period = "1M" | "3M" | "6M" | "1Y" | "3Y" | "5Y";
export const PERIOD_WORDS: Record<Period, string> = { "1M": "1 month", "3M": "3 months", "6M": "6 months", "1Y": "1 year", "3Y": "3 years", "5Y": "5 years" };
export const PERIODS = Object.keys(PERIOD_WORDS) as Period[];
/** The closes each period is counted from (GET /research/returns). `from`: the share's first candle read. */
export interface ReturnBases { as_of: string | null; last?: number; base: Partial<Record<Period, { day: string; close: number } | null>>; from: string | null }
export interface ReturnRow { period: Period; label: string; value: number | null; since: string | null }

/** Each period's change to the price on the page, so the rows move with it; null before the share traded. */
export function returnRows(b: ReturnBases | null, now: number | null | undefined): ReturnRow[] {
  return PERIODS.map((period) => {
    const at = b?.base[period];
    const px = now ?? b?.last ?? null;
    return { period, label: PERIOD_WORDS[period], value: at && at.close > 0 && px ? (px / at.close - 1) * 100 : null, since: at?.day ?? null };
  });
}

/* ---------- a year's line ---------- */
export interface Point { t: string; c: number; o?: number | null; h?: number | null; l?: number | null }
const DAY = 86_400_000;
/** Daily candles whose last year is held to the page's own year high and low. The 52-week pair is the one the page prints (India: the exchange's own report; the US: the company's
 * quote), so a day's candle that says more (a stray print, another basis) never draws a second high beside it, on any period the picture shows. */
export function heldToYear(pts: Point[], low?: number | null, high?: number | null): Point[] {
  if (!pts.length || (low == null && high == null)) return pts;
  const from = new Date(Date.parse(`${pts[pts.length - 1].t.slice(0, 10)}T00:00:00Z`) - 366 * DAY).toISOString().slice(0, 10);
  return pts.map((p) => {
    if (p.t.slice(0, 10) < from) return p;
    const h = p.h != null && high != null && p.h > high ? Math.max(high, p.c) : p.h, l = p.l != null && low != null && p.l < low ? Math.min(low, p.c) : p.l;
    return h === p.h && l === p.l ? p : { ...p, h, l };
  });
}
/** The days of one period: from the close its return is counted from, else as many months back as it is long. */
export function periodPoints(pts: Point[], period: Period, since?: string | null): Point[] {
  if (!pts.length) return pts;
  const last = new Date(`${pts[pts.length - 1].t.slice(0, 10)}T00:00:00Z`), n = Number(period.slice(0, -1)) * (period.endsWith("Y") ? 12 : 1);
  last.setUTCMonth(last.getUTCMonth() - n);
  const from = since ?? last.toISOString().slice(0, 10);
  return pts.filter((p) => p.t.slice(0, 10) >= from);
}
/** Candles of several days each, so that every one is wide enough to read: never more than `most`. */
export function fewerCandles(pts: Point[], most: number): Point[] {
  const k = Math.max(1, Math.ceil(pts.length / Math.max(1, most)));
  if (k === 1) return pts;
  const out: Point[] = [];
  for (let end = pts.length; end > 0; end -= k) {
    const part = pts.slice(Math.max(0, end - k), end);
    out.unshift({ t: part[part.length - 1].t, c: part[part.length - 1].c, o: part[0].o ?? part[0].c, h: Math.max(...part.map((p) => p.h ?? p.c)), l: Math.min(...part.map((p) => p.l ?? p.c)) });
  }
  return out;
}
/** Even steps between a picture's lowest and highest price, both ends said. */
export const priceSteps = (min: number, max: number, n = 5): number[] => (max > min ? Array.from({ length: n }, (_, i) => max - (max - min) * i / (n - 1)) : [max]);
export interface YearLineFacts { hi: { i: number; v: number; on: boolean }; lo: { i: number; v: number; on: boolean }; avg200: number | null; min: number; max: number }

/** What a year's line is drawn with: the day of its high and its low (the day's own extremes, as the 52-week range is), and the 200-day average. `low` and
 * `high` are the range the page already prints: the picture says those and never a second pair of figures for the same thing, whatever a day's candle holds
 * (Infosys drew a high of 1,805.83 beside a 52-week high of 1,728). `on`: the candles reach the figure that day; when none does, the day isn't said. */
export function yearFacts(pts: Point[], low?: number | null, high?: number | null): YearLineFacts | null {
  if (pts.length < 2) return null;
  let hi = 0, lo = 0;
  const H = (p: Point) => Math.min(p.h ?? p.c, high ?? Infinity), L = (p: Point) => Math.max(p.l ?? p.c, low ?? -Infinity);
  pts.forEach((p, i) => { if (H(p) > H(pts[hi])) hi = i; if (L(p) < L(pts[lo])) lo = i; });
  const hv = high ?? H(pts[hi]), lv = low ?? L(pts[lo]), near = (a: number, b: number) => Math.abs(a / b - 1) < 0.01;
  const last = pts.slice(-200), closes = pts.map((p) => p.c);
  return { hi: { i: hi, v: hv, on: near(H(pts[hi]), hv) }, lo: { i: lo, v: lv, on: near(L(pts[lo]), lv) },
    avg200: last.length === 200 ? last.reduce((a, p) => a + p.c, 0) / 200 : null, min: Math.min(lv, ...closes), max: Math.max(hv, ...closes) };
}

/** "9% under its high, 36% over its low". */
export function rangeLine(px: number | null | undefined, low?: number | null, high?: number | null): string | null {
  if (!px || !low || !high || high <= low) return null;
  const under = Math.round((1 - px / high) * 100), over = Math.round((px / low - 1) * 100);
  return `${under <= 0 ? "At its high" : `${under}% under its high`}, ${over <= 0 ? "at its low" : `${over}% over its low`}`;
}

/* ---------- every company as a circle ---------- */
export interface Bubble { id: string; name: string; size: number; value: number; tone?: "up" | "down" | "flat"; /** a colour of the blocks in place of its tone */ tint?: string; href?: string }
export interface Placed extends Bubble { x: number; y: number; r: number }

/** Circles packed around a middle line, the largest first, each at its own value across and as near the line as it fits. `min` and `max` are the scale's
 * ends: a value past one sits at it (the axis says "or more"). The largest circle shrinks until they all fit, so eighty companies draw as ten do. */
export function packBubbles(items: Bubble[], w: number, h: number, o: { min: number; max: number; pad?: number; big?: number; small?: number }): Placed[] {
  const all = items.filter((b) => b.size > 0 && Number.isFinite(b.value)).sort((a, b) => b.size - a.size);
  if (!all.length || w <= 0 || h <= 0) return [];
  const pad = o.pad ?? 2, top = all[0].size, small = o.small ?? 4;
  const X = (v: number, r: number) => { const x = (Math.max(o.min, Math.min(o.max, v)) - o.min) / (o.max - o.min) * w; return Math.max(r + 1, Math.min(w - r - 1, x)); };
  for (let big = o.big ?? Math.min(h * 0.27, w * 0.12); ; big *= 0.88) {
    const out: Placed[] = [];
    let ok = true;
    for (const b of all) {
      const r = Math.max(small, Math.sqrt(b.size / top) * big), x = X(b.value, r);
      let y: number | null = null;
      for (let d = 0; d <= h / 2 - r && y == null; d += 1) for (const s of d ? [1, -1] : [1]) {
        const t = h / 2 + s * d;
        if (out.every((p) => (p.x - x) ** 2 + (p.y - t) ** 2 >= (p.r + r + pad) ** 2)) { y = t; break; }
      }
      if (y == null) { ok = false; break; }
      out.push({ ...b, x, y, r });
    }
    if (ok || big < small * 1.2) {
      if (ok) return out;
      return all.map((b) => ({ ...b, r: small, x: X(b.value, small), y: h / 2 }));       // more circles than the picture has room for
    }
  }
}

/** The ends and the marks of a scale: wide enough for nearly all of the values, never past `cap` (the few that go further sit at the end, which then
 * says "or more"). Values that are never under nothing (a P/E, a debt) start at 0. */
export function moveScale(values: number[], o: { cap?: number; floor?: number } = {}): Scale {
  const v = [...values].filter(Number.isFinite).sort((a, b) => a - b);
  if (!v.length) return { min: -50, max: 50, ticks: [-50, 0, 50], over: false, under: false };
  const q = (p: number) => v[Math.min(v.length - 1, Math.max(0, Math.round(p * (v.length - 1))))];
  const cap = o.cap ?? 150, floor = o.floor ?? -100;
  const top = Math.min(cap, q(0.95)), low = Math.max(floor, q(0.03));
  const span = Math.max(Math.max(0, top) - Math.min(0, low), 1e-9), pow = 10 ** Math.floor(Math.log10(span / 4));
  const step = [1, 2, 2.5, 5, 10].map((x) => x * pow).find((x) => span / x <= 5) ?? pow * 10;
  const lo = v[0] >= 0 ? 0 : Math.max(floor, Math.min(-step, Math.floor(low / step) * step)), hi = Math.min(cap, Math.max(step, Math.ceil(top / step - 1e-9) * step));
  const ticks: number[] = [];
  for (let t = lo; t <= hi + step * 1e-6; t += step) ticks.push(Math.abs(t) < step * 1e-6 ? 0 : +t.toPrecision(6));
  if (ticks[ticks.length - 1] < hi - step * 0.4) ticks.push(hi);
  return { min: lo - step * (lo === 0 ? 0.12 : 0.2), max: hi + step * 0.2, ticks, over: v[v.length - 1] > hi, under: v[0] < lo };
}
export interface Scale { min: number; max: number; ticks: number[]; over: boolean; under: boolean }

/* ---------- what a whole is made of ---------- */
export interface Part { id: string; name: string; value: number; lead?: string | null; count?: number }
export interface MadePart extends Part { share: number }
/** The parts from the largest down, each with its share; those under 1% are counted, not drawn. */
export function madeOf(parts: Part[]): { shown: MadePart[]; small: MadePart[]; total: number } {
  const total = parts.reduce((s, p) => s + (p.value > 0 ? p.value : 0), 0);
  if (!(total > 0)) return { shown: [], small: [], total: 0 };
  const all = parts.filter((p) => p.value > 0).map((p) => ({ ...p, share: p.value / total * 100 })).sort((a, b) => b.share - a.share);
  return { shown: all.filter((p) => p.share >= 1), small: all.filter((p) => p.share < 1), total };
}

/** The line a year's picture is read out as. */
export function yearWords(name: string, f: YearLineFacts, pts: Point[], currency: string, over = "the past year"): string {
  const day = (i: number) => fmtDate(pts[i].t.slice(0, 10));
  return `${name} over ${over}: from ${price(pts[0].c, currency)} to ${price(pts[pts.length - 1].c, currency)} (${pct((pts[pts.length - 1].c / pts[0].c - 1) * 100)}); high ${price(f.hi.v, currency)}${f.hi.on ? ` on ${day(f.hi.i)}` : ""}, low ${price(f.lo.v, currency)}${f.lo.on ? ` on ${day(f.lo.i)}` : ""}${f.avg200 ? `; 200-day average ${price(f.avg200, currency)}` : ""}.`;
}

/** A company's name without its legal ending, for a label in a picture ("Hindustan Aeronautics Ltd" is "Hindustan Aeronautics"). */
export const shortCo = (name: string): string => name.replace(/[\s,]+(limited|ltd|incorporated|inc|corporation|corp|company|co|plc|llc|n\.?v|s\.?a|ag|se)\.?$/i, "").replace(/[\s,]+(and|&)$/i, "").trim() || name;
