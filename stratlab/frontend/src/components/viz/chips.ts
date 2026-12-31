import { parseDay, showDay } from "../../lib/dateInput";

/** What stands under a page's row of filters (the calm rule, Release 241): a chip for each filter that is set, wherever it was set, and the words on the
 * button that opens the rest of them. */

export interface FilterChip { /** the filter's own name: "Sectors" */ label: string; /** what it stands at: "Banks, Oil and 2 more" */ value: string; onRemove: () => void }

export interface FilterSpec { label: string; /** its value, or its values when several can be picked */ value: string | string[]; /** what it stands at when nothing is set */ fallback?: string;
  /** the names of its values; one with no name here says its value (what was typed in a box) */ options?: { value: string; label: string }[];
  /** the unit of a value typed under "Custom…" */ unit?: string; onRemove: () => void }

/** A chip for each filter that isn't at its default, in the order given. */
export function filterChips(specs: (FilterSpec | null | false | undefined)[]): FilterChip[] {
  return specs.flatMap((s): FilterChip[] => {
    if (!s) return [];
    const name = (v: string) => s.options?.find((o) => o.value === v)?.label ?? (parseCustom(v) ? customLabel(v, s.unit) : v);
    if (Array.isArray(s.value)) {
      if (!s.value.length) return [];
      const first = s.value.slice(0, 2).map(name), rest = s.value.length - first.length;
      return [{ label: s.label, value: rest ? `${first.join(", ")} and ${rest} more` : first.join(" and "), onRemove: s.onRemove }];
    }
    const v = s.value.trim();
    return !v || v === (s.fallback ?? "") ? [] : [{ label: s.label, value: name(v), onRemove: s.onRemove }];
  });
}

/** The button's words: how many of the filters behind it are set. */
export const moreFiltersLabel = (set = 0, name = "More filters"): string => (set > 0 ? `${name}, ${set} set` : name);

/* ---------- "Custom…" (the owner, 26 Dec: "everywhere there should be a custom option … people can input whatever they want to") ----------
 * A choice with fixed steps of a number, a date or a length of time ends with it. What was typed is one string, for the address and for this device:
 * "c:12..48" a range (one end may be open: "c:12..", "c:..48"), "c:2026-03-03..2026-11-19" two days, "c:45" one number. */
export interface CustomSpec { /** "days": one whole number of days */ kind: "range" | "number" | "dates" | "days"; /** "%", "×", "₹ cr", "$", "years" */ unit?: string;
  /** what the data holds: a number, or a day (YYYY-MM-DD) for dates */ min?: number | string; max?: number | string; /** 1: whole numbers only */ step?: number }
export type CustomValue = { kind: "range"; from: number | null; to: number | null } | { kind: "dates"; from: string; to: string } | { kind: "number"; n: number };

const NUM = "-?\\d+(?:\\.\\d+)?", DAY = "\\d{4}-\\d{2}-\\d{2}";
const RANGE = new RegExp(`^c:(${NUM})?\\.\\.(${NUM})?$`), DATES = new RegExp(`^c:(${DAY})\\.\\.(${DAY})$`), ONE = new RegExp(`^c:(${NUM})$`);

/** What a typed value holds; null for a value that isn't one, or that a hand-made address got wrong. */
export function parseCustom(value: string | null | undefined): CustomValue | null {
  const v = value ?? "", d = v.match(DATES);
  if (d) return parseDay(d[1]) && parseDay(d[2]) && d[1] <= d[2] ? { kind: "dates", from: d[1], to: d[2] } : null;
  const r = v.match(RANGE);
  if (r) {
    const from = r[1] == null ? null : Number(r[1]), to = r[2] == null ? null : Number(r[2]);
    return (from == null && to == null) || (from != null && to != null && from > to) ? null : { kind: "range", from, to };
  }
  const n = v.match(ONE);
  return n ? { kind: "number", n: Number(n[1]) } : null;
}
/** Whether a number is inside a typed range (both ends count); a missing one never is. */
export const inCustom = (c: CustomValue | null, x: number | null | undefined): boolean =>
  x != null && c?.kind === "range" && (c.from == null || x >= c.from) && (c.to == null || x <= c.to);
/** Whether a number passes a choice of size: "" is any, a fixed step "at least" it ("at most" with `most`), and what was typed under "Custom…" a range. */
export const fits = (value: string, x: number | null | undefined, most = false): boolean =>
  !value ? true : parseCustom(value) ? inCustom(parseCustom(value), x) : x != null && (most ? x <= Number(value) : x >= Number(value));
/** What the data holds for a "Custom…" range: its smallest and largest number, out to the next whole `to`; nothing for no numbers. */
export function holdsOf(xs: (number | null | undefined)[], to = 1): { min?: number; max?: number } {
  let a = Infinity, b = -Infinity;
  for (const x of xs) if (x != null && Number.isFinite(x)) { if (x < a) a = x; if (x > b) b = x; }
  const out = (x: number) => Number((x * to).toFixed(6)) + 0;
  return a > b ? {} : { min: out(Math.floor(a / to)), max: out(Math.ceil(b / to)) };
}

/** A figure with its unit: "12%", "2.5×", "₹5,000 cr", "1 day", "45 days". */
export function withUnit(n: number, unit = ""): string {
  const money = unit.match(/^([₹$])\s*(.*)$/), num = Math.abs(n).toLocaleString(money?.[1] === "$" ? "en-US" : "en-IN", { maximumFractionDigits: 4 }), sign = n < 0 ? "−" : "";
  if (money) return `${sign}${money[1]}${num}${money[2] ? ` ${money[2]}` : ""}`;
  return !unit ? sign + num : /^[%×]/.test(unit) ? `${sign}${num}${unit}` : `${sign}${num} ${Math.abs(n) === 1 ? unit.replace(/ies$/, "y").replace(/s$/, "") : unit}`;
}
/** A typed value in words, for its chip and its drop-down: "12% to 48%", "12% or more", "up to 48%", "3 Mar to 19 Nov 2026", "45 days". "" for no typed value. */
export function customLabel(value: string, unit = ""): string {
  const c = parseCustom(value);
  if (!c) return "";
  if (c.kind === "number") return withUnit(c.n, unit);
  if (c.kind === "dates") return `${c.from.slice(0, 4) === c.to.slice(0, 4) ? showDay(c.from).replace(/ \d{4}$/, "") : showDay(c.from)} to ${showDay(c.to)}`;
  if (c.from == null) return `up to ${withUnit(c.to!, unit)}`;
  return c.to == null ? `${withUnit(c.from, unit)} or more` : `${/^[₹$%×]/.test(unit) ? withUnit(c.from, unit) : withUnit(c.from)} to ${withUnit(c.to, unit)}`;
}

/** A number as people type it: "1,000", "12%", "₹ 500", "−5"; null when the box is empty, NaN when it isn't one. */
const typed = (text: string): number | null => { const t = text.replace(/[,\s%×₹$]/g, "").replace(/[−–]/g, "-"); return !t ? null : /^-?(\d+\.?\d*|\.\d+)$/.test(t) ? Number(t) : NaN; };

/** What was typed in the boxes, as a value or as the reason it can't be used, in plain words. Nothing typed is ever changed. */
export function readCustom(spec: CustomSpec, a: string, b = ""): { value: string } | { problem: string } {
  const { kind, unit, min, max } = spec, no = (problem: string) => ({ problem });
  if (kind === "dates") {
    if (!a || !b) return no("Give both days, the first and the last.");
    if (a > b) return no("The first day is after the last one: put the earlier day first.");
    if (a === b) return no("The two days are the same: give two different ones.");
    if (typeof min === "string" && a < min) return no(`The days held start on ${showDay(min)}: give that day or a later one.`);
    if (typeof max === "string" && b > max) return no(`The newest day held is ${showDay(max)}: give that day or an earlier one.`);
    return { value: `c:${a}..${b}` };
  }
  const one = kind !== "range", x = typed(a), y = one ? null : typed(b), days = kind === "days" ? unit ?? "days" : unit;
  for (const [n, t] of [[x, a], [y, b]] as const) if (Number.isNaN(n)) return no(`"${t.trim()}" isn't a number.`);
  if (x == null && y == null) return no(one ? "Type a number." : "Type a number in at least one of the boxes.");
  if ((kind === "days" || spec.step === 1) && [x, y].some((n) => n != null && !Number.isInteger(n))) return no("Type a whole number.");
  if (x != null && y != null && x > y) return no("The first number is larger than the second: put the smaller one first.");
  for (const n of [x, y]) {
    if (n == null) continue;
    if (typeof min === "number" && n < min) return no(`The smallest here is ${withUnit(min, days)}: ${withUnit(n, days)} is below it.`);
    if (typeof max === "number" && n > max) return no(`The largest here is ${withUnit(max, days)}: ${withUnit(n, days)} is above it.`);
  }
  return { value: one ? `c:${x}` : `c:${x ?? ""}..${y ?? ""}` };
}
/** What the data holds, said under the boxes before anything is typed; "" when the page gives no ends. */
export function customHolds({ kind, unit, min, max }: CustomSpec): string {
  const say = (v: number | string) => (typeof v === "string" ? showDay(v) : withUnit(v, kind === "days" ? unit ?? "days" : unit));
  return min != null && max != null ? `Anything from ${say(min)} to ${say(max)}.` : min != null ? `${say(min)} or ${kind === "dates" ? "later" : "more"}.` : max != null ? `Up to ${say(max)}.` : "";
}

/** A drop-down that leaves nothing out ("All", "Any", "Everything", "None"): in a row with no room for it only its name shows (evenRow, and a phone's one line). */
export const saysAny = (said?: string): "" | undefined => (/^(All|Any|Everything|None)$/.test(said ?? "") ? "" : undefined);
