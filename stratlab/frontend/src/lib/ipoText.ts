/* IPOs (Invest → IPOs): the small pure helpers the two pages use to write dates, prices, sizes and bids. Facts and arithmetic
 * only; where the exchange has not published a date, the one SEBI's timetable gives is marked "expected". */
import { fmtDate, inr, inrCompact, istToday, money, price } from "./format";
import type { IpoRow, Market, Stage } from "./ipo";

/** The tabs of a market, in order: the open tab is India's only (a US offering has no public bidding window). */
export function tabsFor(m: Market): { value: Stage; label: string }[] {
  return m === "IN"
    ? [{ value: "upcoming", label: "Upcoming" }, { value: "open", label: "Open" }, { value: "closed", label: "Closed" }, { value: "listed", label: "Recently listed" }]
    : [{ value: "upcoming", label: "Upcoming" }, { value: "closed", label: "Priced" }, { value: "listed", label: "Recently listed" }];
}

/** What a tab holds, in a line under it (the Closed tab is the issues whose bidding has ended and whose shares aren't trading yet). */
export const TAB_LINE: Record<Market, Partial<Record<Stage, string>>> = {
  IN: { upcoming: "Dates announced, bidding not open yet.", open: "Open for bidding now. Each issue's closing time on its last day is the one its exchange page gives.",
    closed: "Bidding has ended; the shares are not trading yet.", listed: "Listed in the last few months." },
  US: { upcoming: "Expected to price. A US offering has no public bidding window: the price is set the evening before trading starts.",
    closed: "Priced; trading starts at the next session.", listed: "Priced and trading in the last few months." },
};

/** "17:00" is "5 PM", "19:30" is "7:30 PM" (a time the exchange's issue page gives; none is written when it does not). */
export function clockText(hm: string): string {
  const [h, m] = hm.split(":").map(Number);
  return `${h % 12 || 12}${m ? `:${String(m).padStart(2, "0")}` : ""} ${h >= 12 ? "PM" : "AM"}`;
}

/** Said where an issue price is the exchange's base price of the listing day (ipo.ts price_source). */
export const BASE_PRICE = "The exchange's list gives no final price for this issue, so its issue price is the base price in the exchange's own file of its first trading day.";

/** "₹153 to ₹162", a single price when the band has none, or "–". */
export function bandText(r: Pick<IpoRow, "low" | "high" | "price" | "currency">): string {
  const dp = r.currency === "USD" ? 2 : 0;
  const p = (v: number) => price(v, r.currency, Number.isInteger(v) ? dp : 2);
  if (r.low != null && r.high != null && r.low !== r.high) return `${p(r.low)} to ${p(r.high)}`;
  const one = r.high ?? r.low ?? r.price;
  return one != null ? p(one) : "–";
}

/** "Fresh ₹500 cr + offer for sale of 1,00,00,000 shares": an issue with one part in rupees and the other in shares. */
export function partsText(p: NonNullable<IpoRow["size_parts"]>): string {
  const fresh = p.fresh_cr != null ? inrCompact(p.fresh_cr * 1e7) : p.fresh != null ? `${sharesText(p.fresh)} shares` : null;
  const ofs = p.ofs_cr != null ? inrCompact(p.ofs_cr * 1e7) : p.ofs != null ? `${sharesText(p.ofs)} shares` : null;
  return [fresh && `Fresh ${fresh}`, ofs && `${fresh ? "offer for sale of" : "Offer for sale of"} ${ofs}`].filter(Boolean).join(" + ");
}

/** The issue's size: ₹ crore in India, dollars in the US ("₹275 cr", "$150 million"). With a part in shares and no price band yet,
 *  the parts instead of the rupee part alone ("Fresh ₹500 cr + offer for sale of 1,00,00,000 shares"). */
export function sizeText(r: Pick<IpoRow, "size" | "currency" | "market"> & Partial<Pick<IpoRow, "size_parts">>): string {
  if (r.size == null && r.size_parts) return partsText(r.size_parts);
  if (r.size == null) return "–";
  if (r.market === "US") return r.size >= 1e9 ? `$${(r.size / 1e9).toLocaleString("en-US", { maximumFractionDigits: 2 })} billion` : `$${(r.size / 1e6).toLocaleString("en-US", { maximumFractionDigits: 1 })} million`;
  return inrCompact(r.size * 1e7);
}

/** "28 Oct to 30 Oct 2026" (the year only at the end), "28 Oct 2026" for one day. */
export function spanText(a?: string | null, b?: string | null): string {
  if (a && b && a !== b) return `${fmtDate(a, { year: false })} to ${fmtDate(b)}`;
  return fmtDate(a ?? b ?? null);
}

/** A date with "expected" after it when it is the one SEBI's timetable gives, not the exchange's own; once that day has passed with no
 *  confirmation it is "(timetable)", the day the rule gives, not a day still to come (owner, 5 Nov: closed BSE SME issues read "Not published
 *  yet" for both). `today` is India's date (the list's own), else this device's reading of it. */
export const expectedText = (d: string | null | undefined, expected?: boolean, today: string = istToday()) =>
  (d ? `${fmtDate(d)}${expected ? (today && d < today ? " (timetable)" : " (expected)") : ""}` : "Not published yet");

/** "46.06 times" / "5.9 times": how many times the shares offered the bids came to. */
export function timesText(t: number | null | undefined): string {
  if (t == null) return "–";
  return `${t >= 100 ? Math.round(t).toLocaleString("en-IN") : t.toLocaleString("en-IN", { maximumFractionDigits: 2, minimumFractionDigits: t < 10 ? 2 : 1 })} times`;
}

/** The smallest bid's cost: "₹14,742", and on the SME board, where one lot isn't enough, "₹2,66,000 (2 lots)" (Release 225). */
export const minText = (r: Pick<IpoRow, "min_amount" | "min_lots" | "currency">) =>
  (r.min_amount != null ? `${r.currency === "USD" ? money(r.min_amount, "USD", 2) : inr(r.min_amount)}${(r.min_lots ?? 1) > 1 ? ` (${r.min_lots} lots)` : ""}` : "–");

/** A number of shares with its market's grouping. */
export const sharesText = (n: number | null | undefined, market: Market = "IN") => (n == null ? "–" : n.toLocaleString(market === "IN" ? "en-IN" : "en-US"));

/** ₹ crore as the offer document gives it. */
export const croreText = (v: number | null | undefined) => (v == null ? "–" : inrCompact(v * 1e7));

export const STAGE_BADGE: Record<Stage, { word: string; tone: "ok" | "warn" | "plain" | "live" }> = {
  filed: { word: "Filed, no dates yet", tone: "plain" }, upcoming: { word: "Upcoming", tone: "ok" }, open: { word: "Open for bidding", tone: "live" },
  closed: { word: "Closed, not listed yet", tone: "plain" }, listed: { word: "Listed", tone: "plain" },
  withdrawn: { word: "Withdrawn", tone: "warn" }, social: { word: "Fund raise", tone: "plain" },   // (VR1-121: the long wording wrapped to three lines in a pill; the section and the issue page say "not an IPO")
};

/** What the exchange says happened to an issue that did not go ahead: "Withdrawn", "Postponed" or "Cancelled". */
export const STATUS_WORD: Record<NonNullable<IpoRow["issue_status"]>, string> = { withdrawn: "Withdrawn", postponed: "Postponed", cancelled: "Cancelled" };

/** The badge of an issue: its stage's, but an issue that did not go ahead says which way (withdrawn, postponed or cancelled). */
export function badgeOf(r: Pick<IpoRow, "stage" | "issue_status">) {
  return r.stage === "withdrawn" && r.issue_status ? { ...STAGE_BADGE.withdrawn, word: STATUS_WORD[r.issue_status] } : STAGE_BADGE[r.stage];
}

export const segmentWord = (r: Pick<IpoRow, "segment" | "market">) => (r.market === "US" ? "" : r.segment === "sme" ? "SME" : r.segment === "mainboard" ? "Mainboard" : "");

/** The note under the title when a read had trouble. The job's raw lines name a company and a server's error code ("SEC filings for
 *  Amaero Inc.: The SEC is having trouble (500)"), which says nothing to a reader: one plain sentence says what is affected. When only
 *  the filings of single companies failed, the list of issues itself was read (LIVE1A-061). */
export function problemNote(problems: string[], at: string | null, next?: string | null): string {
  const when = at ? ` of ${at}` : "";
  const filingsOnly = problems.length > 0 && problems.every((p) => /^(SEC filings|final prospectuses)/i.test(p));
  // LIVE20A-007: when the list is read next, from the server (it said "within the hour" 10.4 h after the read, the next read being that evening's)
  const again = next ? `It is read again at ${next}.` : "It is read again at the list's next read.";
  return filingsOnly
    ? `At the list's read${when} some companies' filings couldn't be read, so a few details (the offer documents and what they say) may be missing. The list of issues itself was read. ${again}`
    : `At the list's read${when} a source couldn't be read, so this list may be missing a few issues. ${again}`;
}

/* ---------- the issue page's tables (O7): the figures the offer document gives, worked out in the open ---------- */
const MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"];
/** "Mar 2026" and "March 31, 2026" are the same year end: "2026-03" (null when the label is neither). */
export function yearKey(label: string): string | null {
  const m = /^([A-Za-z]{3})[a-z]*\.?\s+(?:\d{1,2},\s*)?(\d{4})$/.exec(label.trim());
  const mi = m ? MONTHS.indexOf(m[1].toLowerCase()) : -1;
  return m && mi >= 0 ? `${m[2]}-${String(mi + 1).padStart(2, "0")}` : null;
}

/** The change on the year before, in percent; none when the year before was not positive (a change from a loss is not a percentage). */
export function growthPct(cur: number | null | undefined, prev: number | null | undefined): number | null {
  return cur == null || prev == null || !(prev > 0) ? null : ((cur - prev) / prev) * 100;
}

/** A figure with the grouping of its market and the places it needs ("1,570.07"); none is "–". */
export const figure = (v: number | null | undefined, dp = 2) => (v == null ? "–" : v.toLocaleString("en-IN", { minimumFractionDigits: dp, maximumFractionDigits: dp }));

/** The fresh issue in ₹ crore: the exchange's own figure, else its shares at the top of the band (null when neither is known). */
export function freshCrore(r: Pick<IpoRow, "price" | "high"> & { fresh?: number; fresh_cr?: number }): number | null {
  if (r.fresh_cr != null) return r.fresh_cr;
  const top = r.price ?? r.high;
  return r.fresh != null && top != null ? Math.round((r.fresh * top) / 1e5) / 100 : null;
}

/** The objects of the issue as a table: each with its amount in ₹ crore and its share of the fresh issue (where both are known). */
export function objectRows(rows: { label: string; amount: number | null }[], fresh: number | null) {
  return rows.map((x, i) => ({ n: i + 1, label: x.label, amount: x.amount, share: x.amount != null && fresh ? (x.amount / fresh) * 100 : null }));
}

/** The company's own price to earnings at the top of the band (or the issue price), from the document's latest earnings per share. */
export function priceToEarnings(price: number | null | undefined, eps: number | null | undefined): number | null {
  return price != null && eps != null && eps > 0 ? Math.round((price / eps) * 100) / 100 : null;
}

/** The first `n` of a list and the rest, for one fold ("Show the other 7"). */
export const firstAndRest = <T,>(xs: T[], n: number): [T[], T[]] => [xs.slice(0, n), xs.slice(n)];

/** The key indicators the offer document sets beside its peers', in its order, with the unit each is in. */
export const KPI_LABELS: { key: string; label: string; unit: "crore" | "pct" | "times" }[] = [
  { key: "revenue", label: "Revenue from operations", unit: "crore" }, { key: "ebitda", label: "EBITDA", unit: "crore" }, { key: "ebitda_margin", label: "EBITDA margin", unit: "pct" },
  { key: "pat", label: "Profit after tax", unit: "crore" }, { key: "pat_margin", label: "Profit after tax margin", unit: "pct" }, { key: "roe", label: "Return on equity", unit: "pct" },
  { key: "roce", label: "Return on capital employed", unit: "pct" }, { key: "net_debt", label: "Net debt", unit: "crore" }, { key: "net_worth", label: "Net worth", unit: "crore" },
  { key: "debt_equity", label: "Debt to equity", unit: "times" }, { key: "order_book", label: "Order book", unit: "crore" },
];
export function kpiText(v: number | null | undefined, unit: "crore" | "pct" | "times"): string {
  if (v == null) return "–";
  return unit === "pct" ? `${figure(v, 2)}%` : unit === "times" ? `${figure(v, 2)}×` : figure(v, 2);
}
/** "the three months ending June 30, 2026" as "3 months to June 30, 2026"; a fiscal year as the document names it. */
export const periodText = (label: string) => label.replace(/^the three months ending /i, "3 months to ").replace(/^the (\w+) months ending /i, "$1 months to ").replace(/^the /i, "");
/** Days after its listing that an issue with no prices read yet stays in the Recently listed table, not the fold below it (LIVE6-010:
 *  Antala Industries listed on 11 Nov and sat folded under "no prices read yet", so on its listing day it was on the page nowhere in sight). */
export const JUST_LISTED_DAYS = 3;
const daysBetween = (a: string, b: string) => Math.round((Date.parse(`${b}T00:00:00Z`) - Date.parse(`${a}T00:00:00Z`)) / 86_400_000);
/** The listed issues that go in the fold: no listing price and no latest close, listed more than JUST_LISTED_DAYS days before `today`. */
export function unpricedRows(rows: IpoRow[], market: Market, today: string): IpoRow[] {
  return rows.filter((r) => {
    if (r.perf?.latest != null || r.perf?.listing_price != null) return false;
    const day = market === "US" ? r.priced : r.listing;
    return !(day && today && daysBetween(day, today) <= JUST_LISTED_DAYS);
  });
}

/** LIVE15A-015: "Changed on 19 Nov from ₹9,001 cr": an issue size that changed between two reads says what it was and when. */
export function sizeWasText(r: Pick<IpoRow, "size_was" | "currency" | "market">): string | null {
  return r.size_was ? `Changed on ${fmtDate(r.size_was.on, { year: false })} from ${sizeText({ ...r, size: r.size_was.amount })}` : null;
}
