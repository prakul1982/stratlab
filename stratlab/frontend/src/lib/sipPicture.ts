/* Test a SIP's picture (Release 241): the pot against the money put in, day by day, and the line over it. Pure, with unit tests. */
import { inr, inrCompact, monthLong } from "./format";

export interface SipAsk { mode: "amount" | "qty"; amount: number; qty: number; freq: "daily" | "weekly" | "monthly"; dom: number; weekday: number; step: number }
export interface SipPoint { d: string; invested: number; value: number }
export const SIP_VIEW = { symbol: "", amount: "10000", freq: "monthly", years: "5", step: "0", also: "none", unit: "money" };
export const EACH: Record<SipAsk["freq"], string> = { daily: "trading day", weekly: "week", monthly: "month" };
const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"];

/** "₹10,000 a month became ₹7.54 lakh", from the settings the test was run with. */
export function sipTitle(ask: SipAsk, value: number): string {
  const what = ask.mode === "amount" ? inr(ask.amount) : `${ask.qty.toLocaleString("en-IN")} share${ask.qty === 1 ? "" : "s"}`;
  return `${what} a ${EACH[ask.freq]}${ask.step ? `, raised ${ask.step}% a year,` : ""} became ${inrCompact(value)}`;
}
/** Where it went, when, and how much was put in. */
export function sipWords(ask: SipAsk, legs: { symbol: string; weight: number }[], start: string, invested: number): string {
  const into = legs.length > 1 ? legs.map((l) => `${l.weight}% ${l.symbol}`).join(", ") : legs[0]?.symbol ?? "";
  const when = ask.freq === "daily" ? "every trading day" : ask.freq === "weekly" ? `every ${DAYS[ask.weekday] ?? "week"}` : ask.dom === 1 ? "the first trading day of each month" : `day ${ask.dom} of each month`;
  return `${into}, ${when} since ${monthLong(start.slice(0, 7))}. You would have put in ${inrCompact(invested)}.`;
}

/** Each day of the picture: what was put in, what it was worth, and what another way of putting the same money in was worth by then. */
export function sipDays(series: SipPoint[], lump: { d: string; value: number }[] | undefined, invested: number, unit: string) {
  const at = new Map((lump ?? []).map((p) => [p.d, p.value]));
  const gain = unit === "gain", share = (v: number, on: number) => (on > 0 ? (v / on - 1) * 100 : null);
  let seen: number | null = null;
  return {
    days: series.map((p) => p.d),
    worth: series.map((p) => (gain ? share(p.value, p.invested) : p.value)),
    put: series.map((p) => (gain ? 0 : p.invested)),
    // the lump sum's days are read on their own step, so a day between two of them keeps the one before
    lump: series.map((p) => { seen = at.get(p.d) ?? seen; return seen == null ? null : gain ? share(seen, invested) : seen; }),
  };
}
