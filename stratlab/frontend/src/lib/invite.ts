import { dateOnly } from "./format";

/* The invite page's words: what a friend gets, what you get on your plan, and this year's count, in plain words.
 * No React here, so the unit tests read it as it is. */

export type Invites = {
  code: string; link: string; joined: number; months?: number; free_basic_until?: string | null; banked_days?: number;
  use_months?: number; use_cap?: number; paid_months?: number; paid_cap?: number; extras?: number; extra_cap?: number;
  extra_pct?: number; extra_days?: number; waiting_to_subscribe?: number;
  /** auto105: the invite bonus (backend growth.bonuses_of): backtests each side gets, the inviter's monthly cap and how much of it is used,
   *  and the extra backtests this account has this month */
  bonus?: number; bonus_cap?: number; bonus_used?: number; bonus_this_month?: number;
};
type Plan = "free" | "basic" | "pro";

const PLAN: Record<Plan, string> = { free: "Free", basic: "Basic", pro: "Pro" };
export const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

/** What a friend gets: the same for everyone. */
export const FRIEND_GETS = "A friend who joins with your link and uses StratLab on 3 different days in their first 2 weeks gets a month of Basic free.";

/** auto105: the invite bonus in words: both sides get more backtests in the month of the friend's first backtest. */
export function bonusLine(v: Pick<Invites, "bonus" | "bonus_cap">): string {
  const n = v.bonus ?? 5, cap = v.bonus_cap ?? 5;
  return `You both get ${n} more backtests that month, for up to ${cap} friends a month.`;
}

export interface YouGet { id: "use" | "paid" | "extra"; name: string; line: string; gets: string }
/** What you get and for what, a row each (DP2-035: it was one dense paragraph). */
export function youGet(v: Pick<Invites, "use_cap" | "paid_cap" | "extra_days" | "extra_cap">): YouGet[] {
  const use = v.use_cap ?? 2, pay = v.paid_cap ?? 2;
  return [
    { id: "use", name: "A friend uses StratLab on 3 days", line: `in their first 2 weeks, for your first ${plural(use, "friend")} a year`, gets: "A month of Basic" },
    { id: "paid", name: "A friend subscribes", line: `your first ${plural(pay, "friend")} a year`, gets: "A month of Basic" },
    { id: "extra", name: "Every friend who subscribes after that", line: `up to ${v.extra_cap ?? 8} times a year`, gets: plural(v.extra_days ?? 8, "more day", "more days") },
  ];
}
/** When the free time starts, on the plan you have now (`paid`: the plan you have without the launch offer): at once on Free; on Basic or Pro it is kept for when that plan stops. */
export const youStart = (paid: Plan) => (paid === "free" ? "The free time starts straight away." : `You're on ${PLAN[paid]}, so it's kept for you and starts only if your ${PLAN[paid]} plan stops.`);

/** This year's count and the time you have, as label and value rows. */
export function inviteRows(v: Invites, paid: Plan): [string, string][] {
  const rows: [string, string][] = [
    ["Friends who joined", String(v.joined)],
    ["Free months earned", String(v.months ?? 0)],
    ["This year: friends who used StratLab", `${v.use_months ?? 0} of ${v.use_cap ?? 2} months`],
    ["This year: friends who subscribed", `${v.paid_months ?? 0} of ${v.paid_cap ?? 2} months`],
  ];
  if ((v.extras ?? 0) > 0 || (v.paid_months ?? 0) >= (v.paid_cap ?? 2)) rows.push(["This year: extra time", plural((v.extras ?? 0) * (v.extra_days ?? 8), "day")]);
  if ((v.waiting_to_subscribe ?? 0) > 0) rows.push(["Waiting to subscribe", plural(v.waiting_to_subscribe ?? 0, "friend")]);
  if (v.bonus_this_month != null) rows.push(["This month: extra backtests from invites", String(v.bonus_this_month)]);
  if (paid !== "free") rows.push(["Kept for when your plan stops", (v.banked_days ?? 0) > 0 ? plural(v.banked_days ?? 0, "day") + " of Basic" : "Nothing yet"]);
  else if (v.free_basic_until) rows.push(["Free Basic", `Until ${dateOnly(v.free_basic_until)}`]);
  return rows;
}

export interface Earned { id: string; name: string; value: string; /** what stands after the figure or under it */ note: string; used?: number; cap?: number }
/** The same rows as boxes: a count with a cap has a bar, the rest says what it is of. A row added above has a box here by itself. */
export function earned(v: Invites, paid: Plan): Earned[] {
  const NAME: Record<string, [id: string, name: string, note: string]> = {
    "Friends who joined": ["joined", "Friends joined", "with your link"], "Free months earned": ["months", "Free months earned", "of Basic"],
    "This year: friends who used StratLab": ["use", "Friends who used it, this year", "a month of Basic each"], "This year: friends who subscribed": ["paid", "Friends who subscribed, this year", "a month of Basic each"],
    "This year: extra time": ["extra", "Extra time, this year", "of Basic"], "Waiting to subscribe": ["waiting", "Waiting to subscribe", "joined, on Free so far"],
    "This month: extra backtests from invites": ["bonus", "Extra backtests, this month", "from invites"], "Kept for when your plan stops": ["kept", "Kept for when your plan stops", `starts if your ${PLAN[paid]} plan stops`], "Free Basic": ["until", "Free Basic", "from invites"],
  };
  const rows = inviteRows(v, paid).map(([k, value]): Earned => {
    const [id, name, note] = NAME[k] ?? [k, k, ""], m = /^(\d+) of (\d+) months$/.exec(value);
    return m ? { id, name, value: m[1], note, used: Number(m[1]), cap: Number(m[2]) } : { id, name, value, note };
  });
  const cap = v.bonus_cap ?? 5;
  return v.bonus_used == null ? rows : [...rows, { id: "ran", name: "Friends who ran a backtest, this month", value: String(v.bonus_used), note: `${v.bonus ?? 5} more backtests each`, used: v.bonus_used, cap }];
}
