/* Test a SIP's picture (Release 241): the pot against the money put in, day by day, and the line over it. Pure, with unit tests. */
import type { IconName, Tint } from "../components/kit/blocks/icons";
import { inr, inrCompact, monthLong, pctPlain } from "./format";
import { numberProblem, type Limits } from "./validate";

export interface SipAsk { mode: "amount" | "qty"; amount: number; qty: number; freq: "daily" | "weekly" | "monthly"; dom: number; weekday: number; step: number }
export interface SipPoint { d: string; invested: number; value: number }
/** Every setting of the test, as it is kept in the address and on this device: `years` is 1 to 10, or two days typed ("c:2021-03-01..2024-09-30"). */
export const SIP_VIEW = { symbol: "", mode: "amount", amount: "10000", qty: "1", freq: "monthly", dom: "1", day: "0", years: "5", start: "", step: "0", fee: "0", rule: "plain", dip: "10", high: "252", extra: "50", also: "none", unit: "money" };
/** What each typed setting may hold: the server's own bounds. */
export const SIP_LIMITS: Record<"amount" | "qty" | "dom" | "step" | "fee" | "dip" | "high" | "extra", Limits> = { amount: { min: 1, max: 1e8 }, qty: { min: 1, max: 100000, whole: true }, dom: { min: 1, max: 28, whole: true },
  step: { min: 0, max: 50 }, fee: { min: 0, max: 1000 }, dip: { min: 1, max: 60 }, high: { min: 5, max: 1000, whole: true }, extra: { min: 1, max: 500 } };
/** A setting from an address or this device; one that is out of bounds is the page's default. */
export const sipKept = (key: keyof typeof SIP_LIMITS, v: string): string => (numberProblem(v, SIP_LIMITS[key]) ? SIP_VIEW[key] : v);
/** What the drop-downs over the picture don't say, a tile each: the day it buys on, and the dip rule. */
export interface SipSet { rule: string; dip: string; high: string; extra: string; fee: string; freq: string; dom: string; day: string }
export function sipTiles(s: SipSet): { buys: [string, string]; dip: [string, string] } {
  const fall = `${pctPlain(Number(s.dip), 1).replace(".0%", "%")} below its ${s.high}-day high`;
  return {
    buys: s.freq === "monthly" ? [`Day ${s.dom}`, "of each month"] : s.freq === "weekly" ? [DAYS[Number(s.day)] ?? "Monday", "of each week"] : ["Every trading day", "at its close"],
    dip: s.rule === "plain" ? ["None", "buys on schedule"] : s.rule === "only_dips" ? ["Only on dips", fall] : [`${s.extra}% extra`, `when ${fall}`],
  };
}
/** The bars of "If you had started in another month": each start month's yearly return as a share of the chart, from its line of nothing. */
export function startBars(runs: { start: string; xirr: number; plain_xirr?: number | null }[]) {
  const all = runs.flatMap((r) => [r.xirr, r.plain_xirr ?? r.xirr]), up = Math.max(0, ...all), down = Math.max(0, ...all.map((v) => -v)), span = up + down || 1, at = (v: number) => ((up - v) / span) * 100;
  const low = runs.reduce((a, b) => (b.xirr < a.xirr ? b : a), runs[0]), high = runs.reduce((a, b) => (b.xirr > a.xirr ? b : a), runs[0]);
  return { zero: at(0), bars: runs.map((r) => ({ start: r.start, top: at(Math.max(0, r.xirr)), height: (Math.abs(r.xirr) / span) * 100, plain: r.plain_xirr == null ? null : at(r.plain_xirr), tone: high === low ? "" : r === low ? "low" : r === high ? "high" : "" })) };
}
export const EACH: Record<SipAsk["freq"], string> = { daily: "trading day", weekly: "week", monthly: "month" };
const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"];

/** "₹10,000 a month became ₹7.54 lakh", from the settings the test was run with. */
export function sipTitle(ask: SipAsk, value: number): string {
  const what = ask.mode === "amount" ? inr(ask.amount) : `${ask.qty.toLocaleString("en-IN")} share${ask.qty === 1 ? "" : "s"}`;
  return `${what} a ${EACH[ask.freq]}${ask.step ? `, raised ${ask.step}% a year,` : ""} became ${inrCompact(value)}`;
}
/** Where it went (one stock or fund with its name: a reader new to it met "NIFTYBEES" alone), when, and how much was put in. */
export function sipWords(ask: SipAsk, legs: { symbol: string; name?: string; weight: number }[], start: string, invested: number, until?: string): string {
  const into = legs.length > 1 ? legs.map((l) => `${l.weight}% ${l.symbol}`).join(", ") : legs[0] ? `${legs[0].symbol}${legs[0].name && legs[0].name.toUpperCase() !== legs[0].symbol ? ` (${legs[0].name})` : ""}` : "";
  const when = ask.freq === "daily" ? "every trading day" : ask.freq === "weekly" ? `every ${DAYS[ask.weekday] ?? "week"}` : ask.dom === 1 ? "the first trading day of each month" : `day ${ask.dom} of each month`;
  return `${into}, ${when} ${until ? `from ${monthLong(start.slice(0, 7))} to ${monthLong(until.slice(0, 7))}` : `since ${monthLong(start.slice(0, 7))}`}. You would have put in ${inrCompact(invested)}.`;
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

/** The drawing beside one of the server's assumptions, by what it is about. */
export function sipFact(text: string): { icon: IconName; tint: Tint } {
  const LOOK: [RegExp, IconName, Tint][] = [[/^Charges/, "receipt", "purple"], [/^Value is/, "percent", "green"], [/^Worst fall/, "pulse", "red"], [/step-up/i, "plus", "teal"], [/dips/i, "scale", "orange"], [/lump sum/i, "coins", "gold"], [/^Closes are/, "candles", "blue"], [/whole shares/, "wallet", "gold"]];
  const hit = LOOK.find(([re]) => re.test(text));
  return hit ? { icon: hit[1], tint: hit[2] } : { icon: "book", tint: "grey" };
}
