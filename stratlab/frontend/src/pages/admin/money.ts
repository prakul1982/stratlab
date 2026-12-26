/** What Admin → Money → Payments draws (Release 245): the money that came in, month by month, by what was bought. No React here, so the unit tests read it as it is. */
export type Bought = "basic" | "pro" | "deck_pass" | "tax_pass" | "other";
export type Payment = { number: string | null; date: string; email: string | null; bought: string; total: number; currency: string };
export const THINGS: { id: Bought; label: string }[] = [{ id: "basic", label: "Basic" }, { id: "pro", label: "Pro" }, { id: "deck_pass", label: "Single decks" }, { id: "tax_pass", label: "Tax pass" }, { id: "other", label: "Other" }];
const known = (b: string): Bought => (THINGS.some((t) => t.id === b) ? (b as Bought) : "other");
export const thingLabel = (b: string): string => THINGS.find((t) => t.id === known(b))!.label;

export type MonthBar = { month: string; total: number; count: number; parts: { id: Bought; value: number }[] };
/** One bar a month from `from` to `to` (days), in rupees, a month with nothing in it kept. A dollar payment counts at `rate` rupees a dollar; any other currency is left
 * out and counted in `left`. */
export function monthBars(rows: Payment[], from: string, to: string, rate: number): { bars: MonthBar[]; left: number } {
  const bars: MonthBar[] = [];
  let [y, m] = from.split("-").map(Number);
  for (const last = to.slice(0, 7); bars.length < 60; m === 12 ? (y++, m = 1) : m++) {
    const month = `${y}-${String(m).padStart(2, "0")}`;
    if (month > last) break;
    bars.push({ month, total: 0, count: 0, parts: THINGS.map((t) => ({ id: t.id, value: 0 })) });
  }
  let left = 0;
  for (const r of rows) {
    const bar = bars.find((b) => b.month === r.date.slice(0, 7));
    if (!bar || r.date < from || r.date > to) continue;
    const inr = r.currency === "INR" ? r.total : r.currency === "USD" ? r.total * rate : null;
    if (inr == null) { left++; continue; }
    bar.total += inr; bar.count++;
    bar.parts.find((p) => p.id === known(r.bought))!.value += inr;
  }
  return { bars, left };
}

/** The first and last day of a period: "3m", "6m", "12m" count whole months back with this one, "c:2026-11-01..2026-12-26" is as typed. */
export function periodDays(period: string, today: string): { from: string; to: string } {
  const own = period.match(/^c:(\d{4}-\d\d-\d\d)\.\.(\d{4}-\d\d-\d\d)$/);
  if (own) return { from: own[1], to: own[2] };
  const back = (Number(period.replace(/\D/g, "")) || 6) - 1, d = new Date(`${today.slice(0, 7)}-01T00:00:00Z`);
  d.setUTCMonth(d.getUTCMonth() - back);
  return { from: d.toISOString().slice(0, 10), to: today };
}
/** "₹38.4k", "₹940", "₹1.2 L": a bar's total, short. */
export const shortRupees = (v: number): string => (v >= 1e7 ? `₹${(v / 1e7).toFixed(1)} cr` : v >= 1e5 ? `₹${(v / 1e5).toFixed(1)} L` : v >= 1e3 ? `₹${(v / 1e3).toFixed(1)}k` : `₹${Math.round(v)}`).replace(".0", "");

/** What a subscription's state is in plain words. */
export type SubState = "paid" | "unpaid" | "trouble" | "ended";
export function subState(s: { status: string; paid_count: number | null }): SubState {
  if (["halted", "pending"].includes(s.status)) return "trouble";
  if (["cancelled", "completed", "expired"].includes(s.status)) return "ended";
  return s.status === "created" ? "unpaid" : "paid";
}
export const SUB_WORDS: Record<SubState, string> = { paid: "Paid", unpaid: "Checkout not paid", trouble: "Payment in trouble", ended: "Ended" };

/** The last eight weeks' counts and sums, oldest first, this week last (Monday to Sunday). */
export function weeksOf<T extends { date: string }>(rows: T[], today: string, value: (r: T) => number, n = 8): number[] {
  const at = (d: string) => Math.floor((Date.parse(`${d}T00:00:00Z`) / 864e5 + 3) / 7), now = at(today), out = Array<number>(n).fill(0);
  for (const r of rows) { const i = n - 1 - (now - at(r.date)); if (i >= 0 && i < n) out[i] += value(r); }
  return out;
}
