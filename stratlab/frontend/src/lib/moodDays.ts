import { fmtDate, pct } from "./format";
import { fromHighText } from "./pulseMood";
import type { IndexLevel, PulseMood } from "./research";
import type { Figure } from "./viz";

/* Market mood's picture (Release 241): an index's days counted by their move, and the day in one sentence. */

export interface DayMove { day: string; v: number }
/** Each day's move from the close before it, in percent, two decimals (as the page writes a move), oldest first. */
export function dayMoves(candles: { t: string; c: number }[]): DayMove[] {
  const out: DayMove[] = [];
  for (let i = 1; i < candles.length; i++) if (candles[i].c > 0 && candles[i - 1].c > 0) out.push({ day: candles[i].t.slice(0, 10), v: Math.round((candles[i].c / candles[i - 1].c - 1) * 1e4) / 100 });
  return out;
}
/** The last `n` months of days ("" for all of them). */
export function lastMonths(moves: DayMove[], n: number): DayMove[] {
  if (!moves.length) return moves;
  const d = new Date(`${moves[moves.length - 1].day}T00:00:00Z`);
  d.setUTCMonth(d.getUTCMonth() - n);
  const from = d.toISOString().slice(0, 10);
  return moves.filter((m) => m.day > from);
}

/** The days between two typed ones, both among them. */
export const daysBetween = (moves: DayMove[], from: string, to: string): DayMove[] => moves.filter((m) => m.day >= from && m.day <= to);

export interface Bin { lo: number; hi: number; days: DayMove[]; /** the outermost holds every day past it */ open?: boolean }
/** The days in equal steps either side of nothing. The ends are the next whole step past nearly every day; the few beyond stand in the end bars. */
export function dayBins(moves: DayMove[], most = 48): Bin[] {
  if (!moves.length) return [];
  const size = moves.map((m) => Math.abs(m.v)).sort((a, b) => a - b);
  const reach = Math.max(1, Math.ceil(size[Math.floor(0.99 * (size.length - 1))] * 2) / 2);
  const step = [0.125, 0.25, 0.5, 1].find((s) => (2 * reach) / s <= most) ?? 1, n = Math.ceil(reach / step);
  const bins: Bin[] = Array.from({ length: 2 * n }, (_, i) => ({ lo: (i - n) * step, hi: (i - n + 1) * step, days: [] }));
  for (const m of moves) {
    const i = Math.floor(m.v / step) + n, k = Math.max(0, Math.min(bins.length - 1, i));
    if (k !== i) bins[k].open = true;
    bins[k].days.push(m);
  }
  return bins;
}
/** How many days moved as far, or further, the same way as the last one: "33 of 246 days were as bad or worse". */
export function asFar(moves: DayMove[]): { n: number; of: number; up: boolean } | null {
  const last = moves[moves.length - 1];
  if (!last || !last.v) return null;
  return { n: moves.filter((m) => (last.v > 0 ? m.v >= last.v : m.v <= last.v)).length, of: moves.length, up: last.v > 0 };
}

const WORDS = ["none", "one", "two", "three", "four", "five", "six"];
const word = (n: number) => WORDS[n] ?? String(n);
/** The day in a sentence, from Mood's own figures. `when`: the session's day or its time, always said, so an older read is never taken for the current one. */
export function moodLead(m: Pick<PulseMood, "moves" | "sectors" | "compare" | "is_open">, when: string): string | null {
  const moved = (m.moves ?? []).filter((x) => x.change_pct != null), up = moved.filter((x) => x.change_pct! > 0).length, down = moved.filter((x) => x.change_pct! < 0).length;
  if (!moved.length) return null;
  const all = up === moved.length || down === moved.length, verb = m.is_open ? (up >= down ? "are up" : "are down") : up >= down ? "rose" : "fell";
  const s = m.sectors, same = !!s && all && (up ? s.up : s.down) === s.of;
  const first = all ? `${moved.length === 1 ? `the ${moved[0].name}` : `all ${word(moved.length)} indices`} ${verb}` : `${word(up)} of the ${word(moved.length)} indices ${m.is_open ? (up === 1 ? "is up" : "are up") : "rose"} and ${word(down)} ${m.is_open ? (down === 1 ? "is down" : "are down") : "fell"}`;
  const sectors = !s ? "" : same ? `, and so did all ${s.of} sector indices` : `; ${s.up} of ${s.of} sector indices ${m.is_open ? "are up" : "rose"}`;
  const c = m.compare?.ratio != null ? ` The ${m.compare.index} moved ${m.compare.ratio.toFixed(1)} times what it usually does in a day.` : "";
  return `${when}, ${first}${m.is_open && same ? `, and so are all ${s!.of} sector indices` : sectors}.${c}`;
}

/** The indices a market's picture can count the days of, as its levels name them. */
export const MOOD_INDEX: Record<"IN" | "US", { symbol: string; name: string; match: RegExp }[]> = {
  IN: [{ symbol: "^NSEI", name: "NIFTY 50", match: /^NIFTY 50$/i }, { symbol: "^BSESN", name: "SENSEX", match: /^SENSEX$/i }, { symbol: "^NSEBANK", name: "NIFTY Bank", match: /^NIFTY BANK$/i }],
  US: [{ symbol: "^GSPC", name: "S&P 500", match: /^S&P 500$/i }, { symbol: "^IXIC", name: "Nasdaq", match: /^NASDAQ/i }, { symbol: "^DJI", name: "Dow Jones", match: /^DOW/i }],
};
export const levelText = (i: Pick<IndexLevel, "name" | "price">) => i.price.toLocaleString(/NIFTY|SENSEX/.test(i.name) ? "en-IN" : "en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
/** The market's three indices as figures under a picture (no levels read yet: their names, so no column moves when they come): the level, the day's move and how far it stands from its 52-week high. */
export function indexFigures(indices: IndexLevel[] | null | undefined, region: "IN" | "US"): Figure[] {
  return MOOD_INDEX[region].flatMap((x): Figure[] => {
    const i = (indices ?? []).find((q) => x.match.test(q.name)), high = i?.from_high_pct;
    if (!indices) return [{ label: x.name, value: "–", note: "" }];          // its level is still being read: its column is kept
    return i ? [{ label: x.name, value: levelText(i), note: `${pct(i.change_pct, 2)}${high == null ? "" : high < -0.05 ? `, ${fromHighText(high)} its high` : ", at its high"}`, tone: !i.change_pct ? undefined : i.change_pct > 0 ? "up" : "down" }] : [];
  });
}

/** A market's risers and fallers, only when they are of the day asked for: a count of 27 Oct never stands in a sentence, or under a word, about 28 Oct. */
export function countsOn(b: PulseMood["breadth"] | undefined, day: string | null | undefined): { adv: number; dec: number; group: string } | null {
  return b?.adv != null && b.dec != null && day && b.day?.slice(0, 10) === day.slice(0, 10) ? { adv: b.adv, dec: b.dec, group: b.group } : null;
}
/** The share above the 50-day average, with the day before's beside it; a count of an earlier day than the session's says its own day instead. */
export function half50Figure(b: PulseMood["breadth"] | undefined, session: string | null | undefined): { label: string; value: string; note?: string } | null {
  if (b?.pct50 == null) return null;
  const before = b.rows.find((r) => r.key === "pct50")?.before, same = !!countsOn(b, session);
  return { label: "Above 50-day average", value: `${b.pct50.toFixed(1)}%`, note: `${same ? "" : b.day ? `on ${fmtDate(b.day.slice(0, 10), { year: false })}, ` : ""}${same && before != null ? `${before.toFixed(1)}% the day before` : `of ${b.group} stocks`}` };
}
/** The figure "147 up, 35 down" under whose and when it is: "NIFTY 500 today", "NIFTY 500 on 27 Oct". No-break spaces: the figure is fitted to its box, never broken. */
export function countsFigure(b: PulseMood["breadth"] | undefined, today: string): { label: string; value: string; note?: string } | null {
  if (b?.adv == null || b.dec == null) return null;
  const n = (v: number) => v.toLocaleString("en-IN"), when = !b.day ? "at the last close" : b.day.slice(0, 10) === today ? "today" : `on ${fmtDate(b.day.slice(0, 10), { year: false })}`;
  return { label: `${b.group} ${when}`, value: `${n(b.adv)} up, ${n(b.dec)} down`.replace(/ /g, "\u00a0"), note: b.stocks == null ? undefined : `of ${n(b.stocks)} companies` };
}
