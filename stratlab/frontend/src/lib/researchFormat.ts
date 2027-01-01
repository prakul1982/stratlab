/* Formatting for the research pages that needs no browser: the unit a group of amounts reads in, trend values,
 * metric figures, and the market read's focus parameter. Re-exported by research.ts. */
import { CRORE, bigMoney, inrCompact, minus, currencySymbol } from "./format";
import type { MetricGroup, MetricItem } from "./research";

/** What a price read between a market's close and its settle point is called (the company header, the scans, Pulse). */
export const SETTLING = "Latest, closing prints still settling";

/** The market a research address names ("in", "US"), or null for one research doesn't cover: /research/XX/TCS is not
 * India's page (DD-005). */
export function regionOf(r: string | null | undefined): "IN" | "US" | null {
  const u = String(r ?? "").toUpperCase();
  return u === "IN" || u === "US" ? u : null;
}

/** Whether a page opened by a six-digit BSE code is an NSE company's (the code of its BSE listing): its one page is at the
 * NSE symbol's address (DD-003: 500325 is RELIANCE). A company listed only on BSE stays at its code. */
export function bseTwinMoved(addressed: string, c: { symbol?: string | null; exchange?: string | null }): boolean {
  return /^\d{6}$/.test(addressed.trim()) && c.exchange === "NSE" && !!c.symbol && c.symbol.toUpperCase() !== addressed.trim().toUpperCase();
}

export interface Delisted { how: string; on?: string | null; into?: string | null; into_symbol?: string | null; last_price?: number | null }

/** The line a page of a company that no longer trades opens with: what became of it, when, and that its figures are its
 * last reported ones (DD-012: HDFC Ltd opened as if live). */
export function delistedLine(name: string, d: Delisted, day: (iso: string) => string): string {
  const what = d.into ? `it was merged into ${d.into}` : d.how === "merged" ? "it was merged into another company" : `the exchange lists it as ${d.how}`;
  const when = d.on ? `${d.into || d.how === "merged" ? " and" : ","} delisted on ${day(d.on)}` : "";
  const last = d.last_price != null ? ` Its last price on record is ₹${d.last_price.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}.` : "";
  return `${name} no longer trades: ${what}${when}. The figures below are its last reported ones.${last}`;
}

/** Whether a yearly growth rate starts from a base so small the rate says more about the base than the business: the
 * latest figure 20 times the first or more, at 100% a year or faster (DD-018: TONBO's profit, ₹1 cr to ₹50 cr, "+268.4% a
 * year"). The same rule as the server's deepdive.tiny_base. */
export function tinyBase(first: number, last: number, years: number, sales?: number | null): boolean {
  if (!(first > 0) || !(last > 0) || years <= 0) return false;
  // a profit's base must also be a sliver (under 3%) of that year's sales: a low year of a large business is no tiny base
  if (sales !== undefined && !(sales != null && sales > 0 && first / sales < 0.03)) return false;
  return last / first >= 20 && (Math.pow(last / first, 1 / years) - 1) * 100 >= 100;
}

/** "&focus=..." for a focus that was typed; nothing for none (an empty parameter is no focus). */
export function focusParam(focus: string): string {
  const f = focus.trim();
  return f ? `&focus=${encodeURIComponent(f)}` : "";
}

/** The currency a US filing's amounts are in: "$", or a foreign filer's own ("CAD million" → "CAD"). */
export function millionsOf(unit: string | null | undefined): string {
  const m = /^([A-Z]{3}) million$/.exec(unit ?? "");
  return m ? m[1] : "$";
}

/** The unit a group of amounts (one chart, one table) reads best in. US filings are in $ million and Indian figures in
 * ₹ crore; a group switches to $ billion or ₹ lakh crore only when it's large AND every number in it still shows to
 * within 1% (so a small loss is never printed as 0.00). Only the display unit changes, never the amount. `unit`: a
 * US-listed foreign filer's own ("CAD million"), labelled "CAD million" / "CAD billion". */
export type Scale = { k: number; unit: string; fmt: (x: number | null | undefined) => string };
export function scaleFor(values: (number | null | undefined)[], us: boolean, unit?: string | null): Scale {
  const nz = values.filter((x): x is number => x != null && Number.isFinite(x) && x !== 0).map(Math.abs);
  const max = nz.length ? Math.max(...nz) : 0, min = nz.length ? Math.min(...nz) : 0;
  const make = (k: number, unit: string, dp: number, locale: string): Scale =>
    ({ k, unit, fmt: (x) => (x == null ? "–" : minus((x / k).toLocaleString(locale, { minimumFractionDigits: dp, maximumFractionDigits: dp }))) });
  if (us) {
    const cur = millionsOf(unit);
    if (max >= 10000 && min >= 5000) return make(1000, `${cur} billion`, 1, "en-US");
    if (max >= 10000 && min >= 500) return make(1000, `${cur} billion`, 2, "en-US");
    return { k: 1, unit: `${cur} million`, fmt: (x) => (x == null ? "–" : minus(x.toLocaleString("en-US", { maximumFractionDigits: 2 }))) };
  }
  if (max >= 100000 && min >= 50000) return make(100000, "₹ lakh cr", 2, "en-IN");
  return { k: 1, unit: "₹ cr", fmt: (x) => (x == null ? "–" : minus(x.toLocaleString("en-IN", { maximumFractionDigits: 2 }))) };
}

/** A trend value in its unit: "₹ Cr" values are already crores, "USD" values are dollars. */
export function trendValue(v: number, unit: string): string {
  // Indian figures are in crore: show them whole (₹2,812 Cr), with a decimal only for small ones (₹4.6 Cr)
  if (/billion/i.test(unit)) return minus(v.toLocaleString("en-US", { minimumFractionDigits: 1, maximumFractionDigits: Math.abs(v) < 10 ? 2 : 1 }));
  if (/lakh/i.test(unit)) return minus(v.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }));
  if (/cr/i.test(unit)) {
    const a = Math.abs(v);
    return a < 10 ? minus(v.toFixed(1)) : minus(Math.round(v).toLocaleString("en-IN"));
  }
  const a = Math.abs(v);      // other markets report in whole currency units
  return minus(a >= 1e9 ? `${(v / 1e9).toFixed(2)}B` : a >= 1e6 ? `${(v / 1e6).toFixed(1)}M` : Math.round(v).toLocaleString("en-US"));
}

/** A negative amount's sign in front of its currency, as a true minus ("−$1.2", never "$-1.2"); none when it rounds to
 * zero (never "−$0"). `body` is the amount without its sign. */
function signFirst(v: number, body: string): string {
  return `${v < 0 && /[1-9]/.test(body) ? "−" : ""}${body}`;
}

/** A US filing's amount (in millions of `cur`) as the deep dive writes it: "$950 million", "−$1.50 billion". */
export function usdAmount(v: number | null | undefined, cur = "$"): string {
  if (v == null) return "–";
  const s = cur === "$" ? "$" : `${cur} `, a = Math.abs(v);
  return signFirst(v, a >= 1000
    ? `${s}${(a / 1000).toLocaleString("en-US", a >= 10000 ? { minimumFractionDigits: 1, maximumFractionDigits: 1 } : { minimumFractionDigits: 2, maximumFractionDigits: 2 })} billion`
    : `${s}${a.toLocaleString("en-US", { maximumFractionDigits: 2 })} million`);
}

/** A screen's figure to `dp` decimals with its unit; one that rounds to zero is "0.0", never "−0.0". */
export function screenNum(v: number | null, dp = 1, unit = ""): string {
  if (v == null) return "–";
  const s = v.toFixed(dp);
  return `${+s === 0 ? (0).toFixed(dp) : minus(s)}${unit}`;
}

/** A screen's market value, written as the company's page and its public page write it (RC7-004; RC6-015): "₹18.95 lakh cr",
 * "₹92,248 cr", "$2.76T", "$85.8B", "$950M" (one rule, `bigMoney`). India's figures arrive in crore, the US's in millions of
 * dollars; the column sorts on the number itself, so the text is only for reading. One too small for a million reads in dollars. */
export function screenCap(v: number | null, region: "IN" | "US" | string): string {
  if (v == null) return "–";
  return bigMoney(region === "IN" ? v * CRORE : v * 1e6, region === "IN" ? "INR" : "USD");
}

/** An EBITDA margin: a whole percent when the source gives it whole ("17%", as the public page writes it), else one decimal
 * ("17.5%"), so the figure reads the same on the company page, its public page, the screens and the deep dive (RC7-005). */
export const marginText = (v: number | null | undefined): string =>
  v == null || !Number.isFinite(v) ? "–" : Number.isInteger(v) ? minus(`${v}%`) : minus(`${v.toFixed(1)}%`);

/** The valuation multiples written to one decimal wherever they appear ("22.8", as the watchlist, the screens, the deep dive and the
 * public page write a P/E; the key numbers had "22.80"). */
const ONE_DECIMAL = /^(Fwd P\/E|P\/E|P\/S|P\/FFO|EV\/EBITDA)$/;

export function metricText(m: MetricItem, currency: string): string {
  if (m.value == null) return m.text ?? "–";          // "n/m": a rate off a tiny base is no figure (DD-018)
  const v = m.value;
  // the same fact is written the same everywhere (RC7-005): a dividend yield to two decimals, as the screens and the public page write it
  // (the key numbers had "0.7%" beside "0.71%"), an EBITDA margin whole when it is whole, a multiple to one decimal
  if (m.unit === "%" && m.label === "Div yield") return minus(`${v.toFixed(2)}%`);
  if (m.unit === "%" && m.label === "EBITDA margin") return marginText(v);
  if (m.unit === "x" && ONE_DECIMAL.test(m.label)) return minus(v.toFixed(1));
  // a percentage that isn't zero never reads as "0.0%": a tiny one keeps two decimals (a 0.01% net margin)
  // one formatter per unit, fixed decimals per metric: a percentage shows one decimal, two for a tiny one (acc113, LIVE20-032). A growth rate the
  // source gives only in whole numbers (`dp` 0, the same for every rate of its row: company.same_rounding) is shown whole: "+8%", never a
  // "+8.0%" nobody worked out (Release 225: ten of them read as precise and disagreed with the full analysis)
  const dp = m.unit === "%±" && m.dp === 0 ? 0 : v !== 0 && Math.abs(v) < 0.05 ? 2 : 1;
  if (m.unit === "%") return minus(`${v.toFixed(dp)}%`);
  if (m.unit === "%±") return `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(dp)}%`;
  if (m.unit === "money") return signFirst(v, `${currencySymbol(currency)}${Math.abs(v).toLocaleString(currency === "INR" ? "en-IN" : "en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`);
  if (m.unit === "cr") return inrCompact(v * CRORE);        // the figure is in crore: ₹925 cr, ₹1.51 lakh cr
  return minus(v.toFixed(Math.abs(v) >= 100 ? 0 : 2));
}


/* ---------- how old a reported period or a headline is ---------- */
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** The last day of a period labelled like "Jun 2025" (a quarter or a year to that month); null for another label. */
export function periodEnd(label: string): Date | null {
  const m = /^([A-Z][a-z]{2})\s+(\d{4})$/.exec(String(label).trim());
  const i = m ? MONTHS.indexOf(m[1]) : -1;
  return i < 0 ? null : new Date(Date.UTC(Number(m![2]), i + 1, 0));
}

/** Whether a results day has already brought its results: the day is today or past and the quarter just before it is
 * in the page's quarterly table (TCS at 23:47 on 8 Oct 2026: "Results on Thu, 8 Oct" above a table with Sep 2026, R6O-016). */
export function resultsFiled(day: string | null | undefined, latestQuarter: string | null | undefined, today: string): boolean {
  if (!day || !latestQuarter || day.slice(0, 10) > today) return false;
  const end = periodEnd(latestQuarter);
  if (!end) return false;
  const gap = (Date.parse(`${day.slice(0, 10)}T00:00:00Z`) - end.getTime()) / 86400000;
  return gap >= 0 && gap <= 75;
}

/** The name a "Who owns it" row goes by. The filing's "Promoters" row is the whole promoter group (every promoter entity
 * together), so it is not read as the figure of the one largest holder in the named holders table beside it. */
export const holderRowName = (label: string): string => (/^promoters?$/i.test(label.trim()) ? "Promoter group total" : label);

/** How many whole months old a quarter's figures are, when a newer quarter's should be out by now (companies file
 * results within 45 days of a quarter's end, 60 for the year's last; shareholding within 21): `lagDays` after the end
 * of a later quarter has passed. null when the figures are the latest that can be out, or the label can't be read. */
export function staleQuarter(label: string, lagDays: number, now: Date = new Date(), months = 3): number | null {
  const end = periodEnd(label);
  if (!end) return null;
  const next = new Date(Date.UTC(end.getUTCFullYear(), end.getUTCMonth() + 1 + months, 0));     // the next quarter's last day (the next half-year's, `months` 6)
  if (now.getTime() < next.getTime() + lagDays * 86400000) return null;
  return (now.getUTCFullYear() - end.getUTCFullYear()) * 12 + now.getUTCMonth() - end.getUTCMonth();
}

/** "15 months old", "over 2 years old": for a marker beside dated figures. */
export function monthsOld(n: number): string {
  if (n >= 24) return `over ${Math.floor(n / 12)} years old`;
  return `${n} month${n === 1 ? "" : "s"} old`;
}

/** " (16 months old)" when a newer quarter's shareholding should have been filed by now (within 21 days of its end). */
export function holdersAge(asOf: string, now: Date = new Date()): string {
  const n = staleQuarter(asOf, 21, now);
  return n != null ? ` (${monthsOld(n)})` : "";
}

/** Whole calendar days from `t`'s date to `now`'s (the viewer's own days): two headlines of one date have one age, whatever time
 * of day each came (RC1-012: "1 day old" and "2 days old" on 23 Oct headlines, by hours elapsed). */
function calendarDays(t: Date, now: Date): number {
  const day = (d: Date) => Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()) / 86400000;
  return Math.round(day(now) - day(t));
}

/** A headline's age beside its date once it is over a week old ("24 Sep 2026 · 2 weeks old"), so an old item never
 * reads as today's news; null for a fresh one (its "3 h ago" says enough). */
export function newsAge(iso: string | null | undefined, now: Date = new Date()): string | null {
  if (!iso) return null;
  const days = Math.floor((now.getTime() - new Date(iso).getTime()) / 86400000);
  if (!Number.isFinite(days) || days < 7) return null;
  if (days < 60) { const w = Math.floor(days / 7); return `${w} week${w === 1 ? "" : "s"} old`; }
  return monthsOld(Math.floor(days / 30.4));
}

/** A headline's time in one style for every item (DD-022: "3 d ago" beside "12 Oct 2026 · 1 week old"): within the day
 * "40 min ago" or "5 hours ago"; after that its date and its age, "21 Oct · 3 days old", "12 Oct · 1 week old",
 * "4 Jun · 4 months old", with the year when it isn't this one. */
export function newsWhen(iso: string | null | undefined, now: Date = new Date()): string | null {
  if (!iso) return null;
  const t = new Date(iso);
  const s = (now.getTime() - t.getTime()) / 1000;
  if (!Number.isFinite(s)) return null;
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) { const h = Math.floor(s / 3600); return `${h} hour${h === 1 ? "" : "s"} ago`; }
  const days = Math.max(1, calendarDays(t, now));
  const date = t.toLocaleDateString("en-GB", { day: "numeric", month: "short", ...(t.getFullYear() === now.getFullYear() ? {} : { year: "numeric" }) });
  // the age from the same calendar days as the date: by elapsed hours a headline 7 calendar days back can be 6.9 days old, and
  // newsAge's null was printed as "7 Nov · null" (LIVE8B-011)
  const weeks = Math.floor(days / 7);
  const age = days < 7 ? `${days} day${days === 1 ? "" : "s"} old` : days < 60 ? `${weeks} week${weeks === 1 ? "" : "s"} old` : (newsAge(iso, now) ?? monthsOld(Math.floor(days / 30.4)));
  return `${date} · ${age}`;
}

/** Pulse's opening line, naming only the sections the page shows (R12-011: it promised "where money is flowing" on a
 * page that showed the mood and headlines alone). `ai` is the mood read as loaded, or null before it comes. */
export function pulseLede(closedDay?: string | null, settling = false, delayedAt?: string | null): string {
  // after the close the levels are the close's: "Last close, 9 Oct", never "Live" (R13-007); in the session a level the source stopped
  // updating is "as of" its time, never "Live" (LIVE14A-001: 10:52 ET levels under "Live index levels" at 14:35 ET)
  const lead = closedDay && settling ? `${SETTLING} · ${closedDay}: index levels` : closedDay ? `Last close, ${closedDay}: index levels`
    : delayedAt ? `Index levels as of ${delayedAt}, the latest the price source has sent,` : "Live index levels";
  // the page is the figures behind the mood (how many stocks took part, sectors, flows, risk), then what the headlines say (MOOD-1).
  // Two short sentences that name only what the page always shows: the AI's sections were listed in one run-on sentence that
  // grew when the read arrived, moving the page (LIVE3-016, LIVE3-012)
  return `${lead} and the figures behind the market's mood. Below them, what the headlines say.`;
}

/** The time of the oldest delayed level while none is live (LIVE14A-001), for the line under Pulse's title; null otherwise. */
export function pulseDelayedAt(indices: { live?: boolean; delayed?: boolean; at?: string | null }[] | null | undefined): string | null {
  if (!indices?.length || !indices.some((i) => i.delayed)) return null;
  return indices.filter((i) => i.delayed && i.at).map((i) => i.at as string).sort()[0] ?? null;
}

/** The session Pulse's index levels are the close of, when none of them is live (the market has closed); null while any
 * index trades, or before the levels load. */
export function pulseClosedDay(indices: { live?: boolean; delayed?: boolean; day?: string | null }[] | null | undefined): string | null {
  // a delayed level is of a session still trading, not a closed one (LIVE14A-001)
  if (!indices?.length || indices.some((i) => i.live || i.delayed || !i.day)) return null;
  return indices.map((i) => i.day as string).sort().slice(-1)[0];
}

/* ---------- what a company page says is missing, and its outside links, with no data provider's name (DESIGN.md) ---------- */
type SourceLike = { source: string; ok: boolean; what?: string[] };

// the server's plain labels for a source, when a row doesn't say what it was for
const WHAT_BY_LABEL: Record<string, string> = {
  "Live prices": "prices", "Market data": "prices", "Fundamentals": "financials", "Company data": "company data",
  "News": "news", "Company profile": "the company profile",
};

// a failed source whose label isn't one of the above, and that doesn't say what it was for
const OTHER = "other data";

/** What the failed sources were for ("prices", "news", "the company profile", "financials"), each once, in order; "other
 * data" for a source that doesn't say. */
export function missingWhat(sources: SourceLike[]): string[] {
  const out: string[] = [];
  for (const s of sources) {
    if (s.ok) continue;
    for (const w of s.what?.length ? s.what : [WHAT_BY_LABEL[s.source] ?? OTHER]) if (!out.includes(w)) out.push(w);
  }
  return out;
}

/** "Some data is missing: prices and news." Never a provider's name or its error text. A source that doesn't say what
 * it was for is "other data" beside named ones ("prices and other data"), and alone the line names nothing. */
export function missingLine(sources: SourceLike[]): string {
  const got = missingWhat(sources);
  const w = [...got.filter((x) => x !== OTHER), ...(got.includes(OTHER) ? [OTHER] : [])];
  if (!w.length || (w.length === 1 && w[0] === OTHER)) return "Some data is missing.";
  return `Some data is missing: ${w.length > 1 ? `${w.slice(0, -1).join(", ")} and ${w[w.length - 1]}` : w[0]}.`;
}

const LINK_BY_KIND: Record<string, string> = { quote: "Quote page", profile: "Profile", financials: "Financials" };

/** The label of an outside link on a company page, from the kind of page it opens; an exchange's own page keeps its label. */
export function linkLabel(l: { label: string; kind?: string }): string {
  return (l.kind && LINK_BY_KIND[l.kind]) || l.label;
}


/** A company's figures that rest on the price, moved to a newer price (the page reads the price again each minute while the market
 * trades): the market value and the multiples of price move with it, the dividend yield against it, and the year's range takes in
 * the new price. Without this the price moved and the market value, P/E and range beside it stayed at the first read (RC7-007). Pure:
 * the figures that don't follow the price (EV/EBITDA, margins, growth) are left as they were. */
export function atPrice<T extends { market_cap: number | null; metrics: MetricGroup[]; range52: { low: number | null; high: number | null; since?: string | null } }>(
  c: T, was: number | null | undefined, now: number | null | undefined,
): T {
  if (!was || !now || !(was > 0) || !(now > 0) || was === now) return c;
  const k = now / was;
  const by = (i: MetricItem): MetricItem => {
    if (i.value == null) return i;
    if (i.unit === "x" && /^(Fwd P\/E|P\/E|P\/S|P\/B)$/.test(i.label)) return { ...i, value: i.value * k };
    if (i.unit === "%" && i.label === "Div yield") return { ...i, value: i.value / k };
    return i;
  };
  const r = c.range52;
  return {
    ...c,
    market_cap: c.market_cap == null ? null : c.market_cap * k,
    metrics: c.metrics.map((g) => ({ ...g, items: g.items.map(by) })),
    range52: { ...r, low: r.low != null ? Math.min(r.low, now) : r.low, high: r.high != null ? Math.max(r.high, now) : r.high },
  };
}

/** A company's figures at its last close, while its market trades (ov r43: Wipro stood at ₹2.55 lakh cr and 19.1 times its profit at the moving price over a deck of the same
 * page at the close's ₹2.56 lakh cr and 19.3). Unchanged with the market shut, or without the day before's close. */
export function atLastClose<T extends Parameters<typeof atPrice>[0] & { market_open?: boolean; quote?: { price?: number | null; prev_close?: number | null } | null }>(c: T): T {
  return c.market_open ? { ...atPrice(c, c.quote?.price, c.quote?.prev_close), range52: c.range52 } : c;
}

/** The measures a company has no figure for, a sentence each reason: "Not meaningful for Net margin and Profit growth, 3 years: the last four reported quarters
 * together are a loss." (Release 266: each was two notes run together, "no figure, gain-driven. Not meaningful: … are a loss", with no stop after it.) */
export function noFigures(rows: { name: string; text?: string; note?: string | null }[]): string {
  const why = new Map<string, { lead: string; reason: string; names: string[] }>();
  for (const r of rows) {
    const note = (r.note ?? "").trim().replace(/\.$/, "");
    const said = note.match(/^(Not (?:meaningful|shown)): ([^]+)$/);
    const own = r.text?.match(/^n\/m \((.+)\)$/)?.[1];
    const lead = said ? said[1] : "No figure", reason = said ? said[2] : note || own || "";
    const at = why.get(`${lead}|${reason}`) ?? { lead, reason, names: [] };
    at.names.push(r.name);
    why.set(`${lead}|${reason}`, at);
  }
  const join = (n: string[]) => (n.length > 1 ? `${n.slice(0, -1).join("; ")} and ${n[n.length - 1]}` : n[0]);
  return [...why.values()].map((x) => `${x.lead} for ${join(x.names)}${x.reason ? `: ${x.reason}` : ""}.`).join(" ");
}
