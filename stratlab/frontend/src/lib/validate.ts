/** Checking what's typed in a form before it's sent, and reading the server's own checks back onto the fields, so a
 * problem is said under the box it belongs to, with the limit named ("Enter at most 1,00,00,00,000"), instead of a
 * toast saying something somewhere is out of range. Pure functions (tested in unit/review-r1.test.mjs). */

export type Limits = {
  /** The lowest value allowed; `above: true` makes it "more than". */
  min?: number; above?: boolean;
  max?: number;
  /** `max` itself isn't allowed: "less than" (a margin under 100%). */
  below?: boolean;
  whole?: boolean;
  optional?: boolean;
  /** Written in front of the limit in a message: "₹", "$"; or after it: "%". */
  unit?: string;
};

/** A limit as the message writes it: Indian grouping, the unit in place ("₹1,00,000", "60%"). */
export function limitText(v: number, unit = ""): string {
  const n = v.toLocaleString("en-IN", { maximumFractionDigits: 4 });
  return unit === "%" ? `${n}%` : unit === "% / yr" ? `${n}% a year` : unit ? `${unit}${n}` : n;
}

/** What's wrong with a number typed in a box, or null when it's fine. Commas are allowed ("1,00,000"). */
export function numberProblem(text: string, lim: Limits = {}): string | null {
  const t = text.trim().replace(/,/g, "");
  if (!t) return lim.optional ? null : "Fill this in.";
  // DP2-005: "1e5" read as 1,00,000; a number is typed in digits
  if (/[eE]/.test(t) && /\d/.test(t)) return "Type the number in digits, like 100000.";
  const n = Number(t);
  if (!Number.isFinite(n)) return "Enter a number, like 10.";
  if (lim.whole && !Number.isInteger(n)) return "Enter a whole number.";
  if (lim.min != null && (lim.above ? n <= lim.min : n < lim.min)) {
    return lim.above ? `Enter more than ${limitText(lim.min, lim.unit)}.` : `Enter ${limitText(lim.min, lim.unit)} or more.`;
  }
  if (lim.max != null && (lim.below ? n >= lim.max : n > lim.max)) return lim.below ? `Enter less than ${limitText(lim.max, lim.unit)}.` : `Enter at most ${limitText(lim.max, lim.unit)}.`;
  return null;
}

/** What is wrong with a number typed in a box that has a range, said with the range ("Enter 0.1 to 100."), or null when it is fine (Release 226: a
 * value out of range went back to the old one with no word). `keeps`: the value that stays until a good one is typed. */
export function rangeProblem(text: string, lim: Limits, keeps?: string): string | null {
  if (!numberProblem(text, lim)) return null;
  const say = (v: number) => limitText(v, lim.unit);
  const what = lim.whole ? "a whole number" : "";
  const range = lim.min != null && lim.max != null ? (what ? `${what} from ${say(lim.min)} to ${say(lim.max)}` : `${say(lim.min)} to ${say(lim.max)}`)
    : lim.min != null ? `${what ? `${what}, ` : ""}${lim.above ? `more than ${say(lim.min)}` : `${say(lim.min)} or more`}`
    : lim.max != null ? `${what ? `${what}, ` : ""}${say(lim.max)} at most` : what || "a number";
  return `Enter ${range}.${keeps ? ` Until then it stays ${keeps}.` : ""}`;
}

/** What is wrong with a quantity typed for a stock: the number's own limits, and for a stock listed in India that shares come in
 * whole units (LIVE1B-046: TCS 2.5 was saved); US brokers sell fractions. `kept`: a quantity the row already has, which stays
 * allowed untouched (a bonus can leave a fraction). */
export function qtyProblem(text: string, market: "IN" | "US", lim: Limits, kept?: number): string | null {
  const p = numberProblem(text, lim);
  if (p) return p;
  const n = Number(text.trim().replace(/,/g, ""));
  if (market !== "US" && !Number.isInteger(n) && n !== kept) return "Whole shares only: Indian shares trade in whole units.";
  return null;
}

/** Each box of the add-a-trade form that can't be sent, with why (the date is checked by its own picker's limit). */
export function tradeProblems(f: { d: string; sym: string; qty: string; price: string; fees: string }): Partial<Record<"d" | "sym" | "qty" | "price" | "fees", string>> {
  const out: Partial<Record<"d" | "sym" | "qty" | "price" | "fees", string>> = {};
  if (!f.d) out.d = "Pick the date.";
  if (!f.sym.trim()) out.sym = "Type the ticker, like AAPL.";
  const q = numberProblem(f.qty, { min: 0, above: true });
  if (q) out.qty = q === "Fill this in." ? "Enter the number of shares." : q.startsWith("Enter more than") ? "Enter more than 0 shares." : q;
  const p = numberProblem(f.price, { min: 0, max: 1e7, unit: "$" });
  if (p) out.price = p === "Fill this in." ? "Enter the price in dollars." : p;
  const fee = numberProblem(f.fees, { min: 0, optional: true, unit: "$" });
  if (fee) out.fees = fee;
  return out;
}

/** The problems of a whole form: field key → message, only for the fields with one. */
export function problems<K extends string>(checks: Record<K, string | null>): Partial<Record<K, string>> {
  const out: Partial<Record<K, string>> = {};
  for (const k of Object.keys(checks) as K[]) if (checks[k]) out[k] = checks[k]!;
  return out;
}

type Invalid = { loc?: (string | number)[]; type?: string; msg?: string; ctx?: Record<string, unknown> };

/** One of the server's checks (a 422's list) in plain words, with its limit. */
export function invalidText(it: Invalid): string {
  const c = it.ctx ?? {};
  const num = (k: string) => (typeof c[k] === "number" ? limitText(c[k] as number) : String(c[k] ?? ""));
  switch (it.type) {
    case "less_than_equal": return `Enter at most ${num("le")}.`;
    case "less_than": return `Enter less than ${num("lt")}.`;
    case "greater_than_equal": return `Enter ${num("ge")} or more.`;
    case "greater_than": return `Enter more than ${num("gt")}.`;
    case "string_too_long": return `Use at most ${num("max_length")} characters.`;
    case "string_too_short": return "Fill this in.";
    case "too_long": return `Use at most ${num("max_length")} items.`;
    case "too_short": return `Pick at least ${num("min_length")}.`;
    case "missing": return "Fill this in.";
    case "float_parsing": case "int_parsing": case "float_type": case "int_type": return "Enter a number, like 10.";
    case "int_from_float": return "Enter a whole number.";
    default: return "Check this value.";
  }
}

/** The field a server check is about: the last name in its location ("body", "items", 0, "qty" → "qty"). */
export const invalidField = (it: Invalid): string | null => [...(it.loc ?? [])].reverse().find((x): x is string => typeof x === "string" && x !== "body") ?? null;

/** The server's 422 list as field → message (the first problem of each field). */
export function serverProblems(items: unknown): Record<string, string> {
  const out: Record<string, string> = {};
  if (!Array.isArray(items)) return out;
  for (const it of items as Invalid[]) {
    const f = invalidField(it);
    if (f && !out[f]) out[f] = invalidText(it);
  }
  return out;
}

/** A field's key in words for a message that can't sit under its box ("tenure_months" → "tenure months"). */
export const fieldWords = (k: string) => ({ qty: "quantity", avg: "average price", dom: "day of the month" } as Record<string, string>)[k] ?? k.replace(/_/g, " ");
