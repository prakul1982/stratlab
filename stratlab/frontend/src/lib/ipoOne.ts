/* One IPO's page (Release 241, picture 71): the sums and words behind its picture, from the exchange's page and the offer document. Pure, so the unit
 * tests can read them. A figure that isn't given leaves its place out; nothing is guessed. */
import { fmtDate, inr, istToday, pct, price } from "./format";
import type { DocLink, Facts, IpoDetail, Subscription } from "./ipo";
import { bandText, clockText, croreText, partsText, sharesText, sizeText, timesText, yearKey } from "./ipoText";
import type { Figure } from "./viz";

type Row = IpoDetail["ipo"];
const DAY = 864e5;
const num = (iso: string) => Math.round(Date.parse(`${iso.slice(0, 10)}T00:00:00Z`) / DAY);
const splitOf = (f: Facts, key: string) => f.split?.rows.find((x) => x.key === key);
/** "$139.5 million", "$3.1 billion". */
export const dollars = (v: number) => (v >= 1e9 ? `$${(v / 1e9).toLocaleString("en-US", { maximumFractionDigits: 2 })} billion` : `$${(v / 1e6).toLocaleString("en-US", { maximumFractionDigits: 1 })} million`);
const share = (part: number, whole: number) => Math.round((part / whole) * 1000) / 10;

/** The six figures at the top: what a bid costs and its two days before the listing, how it trades after it. */
export function ipoFigures(d: IpoDetail, today = istToday()): (Figure & { due?: boolean })[] {
  const r = d.ipo, us = r.market === "US", ccy = r.currency, p = d.perf, out: (Figure & { due?: boolean })[] = [];
  const add = (label: string, value: string | null | undefined, note?: string | null, tone?: number | null) => {
    if (value && value !== "–" && out.length < 6) out.push({ label, value, note: note ?? undefined, tone: tone == null || Math.abs(tone) < 0.05 ? undefined : tone > 0 ? "up" : "down" });
  };
  const since = (v?: number | null) => (v == null ? undefined : `${pct(v, 1)} on the issue price`);
  if (r.stage === "listed" && p) {
    if (p.issue_price == null && r.price == null) add(us ? "Price range" : "Price band", bandText(r), "a share");      // the exchange hasn't given the issue price yet
    else add(us ? "Offer price" : "Issue price", price(p.issue_price ?? r.price, ccy, 2), !us && r.low != null && r.low !== r.high ? `band ${bandText({ ...r, price: undefined })}` : "a share");
    if (p.listing_price != null) add("First trade", price(p.listing_price, ccy, 2), since(p.listing_change_pct), p.listing_change_pct);
    else add("First day's close", price(p.day_close, ccy, 2), since(p.day_change_pct), p.day_change_pct);
    add(p.latest_date ? `Close on ${fmtDate(p.latest_date, { year: false })}` : "Latest close", price(p.latest, ccy, 2), since(p.change_pct), p.change_pct);
  } else add(us ? "Price" : "Price band", bandText(r), us && r.stage === "upcoming" ? "a share, the range is not final" : "a share");
  add(us ? "Size of the offering" : "Size of the issue", r.size != null ? sizeText(r) : null, newOrSold(r) ?? (r.size_base != null ? `${sizeText({ ...r, size: r.size_base })} without the extra option` : undefined));
  if (us) {
    const u = d.facts.us;
    add("Shares offered", r.shares != null ? sharesText(r.shares, "US") : null, u?.selling_shares ? `${sharesText(u.selling_shares, "US")} from holders` : u?.company_shares ? "all new shares" : undefined);
    add("Reaches the company", u?.net_total ? dollars(u.net_total) : null, "after the underwriters' cut");
    add("Holders can't trade for", u?.lockup_days ? `${u.lockup_days} days` : null, "the lock-up");
    add("Shares after it", u?.after ? sharesText(u.after, "US") : null, "in all");
    return out;
  }
  const face = r.face_value != null ? `face value ${price(r.face_value, "INR", Number.isInteger(r.face_value) ? 0 : 2)}` : undefined, listed = r.stage === "listed";
  if (listed && d.subscription?.times != null) add("Bids received", timesText(d.subscription.times), "the shares on offer");
  add("Lot", r.lot ? `${sharesText(r.lot)} shares` : null, face);
  add("Least you can apply for", r.min_amount != null ? inr(r.min_amount) : null, r.min_amount == null ? undefined : `${(r.min_lots ?? 1) > 1 ? `${r.min_lots} lots` : "1 lot"} at ${price(r.price ?? r.high ?? r.low, ccy, Number.isInteger(r.price ?? r.high ?? r.low) ? 0 : 2)}`);
  if (!listed && r.stage !== "withdrawn" && r.stage !== "social") {
    const n = r.close ? num(r.close) - num(today) : 99, clock = r.close_time ? clockText(r.close_time).toLowerCase() : null;
    if (r.close) out.push({ label: n < 0 ? "Bidding closed" : "Closes", value: `${n === 0 ? "Today" : n === 1 ? "Tomorrow" : fmtDate(r.close, { year: false, weekday: true })}${clock && n >= 0 && n <= 1 ? `, ${clock}` : ""}`,
      note: n === 0 || n === 1 ? fmtDate(r.close, { year: false, weekday: true }) : clock ? `at ${clock}` : undefined, due: n === 0 || n === 1 });
    add("Lists", r.listing ? fmtDate(r.listing, { year: false, weekday: true }) : null, r.listing_expected ? (r.listing && r.listing < today ? "by the timetable" : "expected") : undefined);
  }
  // an issue with fewer of these figures (listed long ago, a raise with no lot) has the rest of what is known in their place
  add("Goes to anchors", r.anchor_shares || splitOf(d.facts, "anchor")?.shares ? `${sharesText(r.anchor_shares ?? splitOf(d.facts, "anchor")!.shares!)}` : null, "shares");
  return out;
}

/** "all new shares", "₹400 cr new, ₹268 cr sold by holders", "all sold by holders": what the size is made of. */
export function newOrSold(r: Pick<Row, "market" | "fresh" | "ofs" | "fresh_cr" | "ofs_cr" | "size_parts">): string | null {
  if (r.market === "US") return null;
  const fresh = r.fresh_cr ?? r.fresh ?? r.size_parts?.fresh_cr ?? r.size_parts?.fresh, ofs = r.ofs_cr ?? r.ofs ?? r.size_parts?.ofs_cr ?? r.size_parts?.ofs;
  if (fresh && ofs) return r.size_parts ? partsText(r.size_parts).replace(/^Fresh (.+?) \+ offer for sale of (.+)$/, "$1 new, $2 sold by holders") : "new shares and holders' own";
  return fresh ? "all new shares" : ofs ? "all sold by holders" : null;
}

/** "Bids 10 am to 5 pm, and until 4 pm on the last day", from the exchange's own line; the line itself when it isn't of that shape. */
export function hoursText(hours: string | null | undefined): string | null {
  if (!hours) return null;
  const clock = /(\d{1,2})(?:\s*[:.]\s*(\d{2}))?\s*([ap])\s*\.?\s*m\.?/gi, say = (m: RegExpMatchArray) => `${Number(m[1])}${m[2] && m[2] !== "00" ? `:${m[2]}` : ""} ${m[3].toLowerCase()}m`;
  if (/;/.test(hours)) return `Bids ${hours.replace(/\.+$/, "")}`;
  const day = [...hours.replace(/\(.*?\)/g, " ").matchAll(clock)], last = /on issue clos\w*\s*up\s*to\s*([^)]*)/i.exec(hours);
  if (day.length !== 2) return `Bids ${hours.replace(/\.+$/, "")}`;
  const end = last ? [...last[1].matchAll(clock)][0] : null;
  return `Bids ${say(day[0])} to ${say(day[1])}${end && say(end) !== say(day[1]) ? `, and until ${say(end)} on the last day` : ""}`;
}

export interface Step { id: string; name: string; day: string; /** the timetable's day, not the exchange's own */ expected?: boolean; done: boolean; /** the one that comes next */ next: boolean }
/** The issue's days in order: bidding, allotment, credit and listing in India; filing, pricing and the first trade in the US. Empty with fewer than two days known. */
export function ipoDays(r: Row, today: string): Step[] {
  const closed = !!r.close && r.close < today, clock = r.close_time ? ` at ${clockText(r.close_time).toLowerCase()}` : "";
  const raw: [string, string, string | undefined, boolean?][] = r.market === "US"
    ? [["filed", "Filed with the SEC", r.filed], ["expected", "Expected to price", r.priced ? undefined : r.expected], ["priced", r.stage === "listed" ? "First trading day" : "Priced", r.priced]]
    : [["open", r.open && r.open <= today ? "Opened" : "Opens", r.open], ["close", closed ? "Closed" : `Closes${clock}`, r.close], ["allotment", "Allotment", r.allotment, r.allotment_expected], ["credit", "Shares credited", r.credit, true],
      ["listing", r.stage === "listed" ? "Listed" : "Lists", r.listing, r.listing_expected]];
  const got = raw.filter((x): x is [string, string, string, boolean?] => !!x[2]).sort((a, b) => num(a[2]) - num(b[2])), next = got.findIndex((x) => x[2] >= today);
  return got.length < 2 ? [] : got.map(([id, name, day, expected], i) => ({ id, name, day, expected, done: day < today, next: i === next }));
}

export interface PartOf { key: "own" | "rest" | "sold" | "new" | "a" | "b" | "c" | "d" | "e"; name: string; value: number; pct: number; words?: string }
export interface Whole { title: string; total: string; parts: PartOf[]; note?: string; page?: number }

/** Who owns the company once it lists: its promoters, its other holders and the new shares; with shares sold by holders, what they keep, what they sell and what is
 * new. Only from counts the documents give; before the issue alone when the new shares aren't known. */
export function ownedAfter(d: IpoDetail): Whole | null {
  const f = d.facts, r = d.ipo, us = r.market === "US", s = f.holding?.split, u = f.us;
  const made = (title: string, parts: Omit<PartOf, "pct">[], note?: string, page?: number): Whole | null => {
    const live = parts.filter((p) => p.value > 0), total = live.reduce((t, p) => t + p.value, 0);
    return live.length > 1 ? { title, total: `${sharesText(total, r.market)} shares`, parts: live.map((p) => ({ ...p, pct: share(p.value, total) })), note, page } : null;
  };
  const fresh = us ? u?.company_shares ?? null : splitOf(f, "fresh")?.shares ?? (f.split?.after && f.split.before ? f.split.after - f.split.before : r.fresh ?? null);
  const part = splitOf(f, "ofs"), sold = us ? u?.selling_shares ?? 0 : part?.shares ?? r.ofs ?? (part || r.ofs_cr || r.size_parts?.ofs_cr ? null : 0);
  // one share is never both: new shares and holders' own that come to more than the whole offer are two readings of it, and no bar is drawn
  const whole = us ? null : splitOf(f, "total")?.shares;
  if (whole && fresh != null && sold != null && fresh + sold > whole * 1.01) return null;
  const held = s ? s.promoter_shares + s.public_shares : null;
  const before = us ? u?.before ?? (u?.after && fresh != null ? u.after - fresh : null) : f.split?.before ?? held;
  const page = s?.page ?? f.split?.page;
  const now = s ? `Before the issue the promoters hold ${s.promoter_pct.toFixed(1)}%${s.post_promoter_pct != null ? `, after it ${s.post_promoter_pct.toFixed(1)}%` : ""}.` : undefined;
  if (before && fresh != null && sold != null && sold < before) {
    if (!sold && s && held && Math.abs(held - before) / before < 0.01)
      return made("Who owns the company once it lists", [{ key: "own", name: "Promoters", value: s.promoter_shares }, { key: "rest", name: "Other holders today", value: s.public_shares }, { key: "new", name: "New shares in this issue", value: fresh }], now, page);
    return made("Who owns the company once it lists", [{ key: "own", name: sold ? "Today's holders keep" : "Today's holders", value: before - sold }, { key: "sold", name: "They sell in this issue", value: sold }, { key: "new", name: "New shares in this issue", value: fresh }], now, page);
  }
  return s ? made("Who owns the company today", [{ key: "own", name: "Promoters", value: s.promoter_shares }, { key: "rest", name: "Other holders", value: s.public_shares }], "How many new shares there will be is known once the price is.", s.page) : null;
}

const FOR: Record<string, [PartOf["key"], string]> = { anchor: ["a", "Anchor investors"], qib: ["b", "Large institutions"], nii: ["c", "Bids over ₹2 lakh"], retail: ["d", "Small bids"], maker: ["e", "The market maker"], staff: ["e", "Its employees"], owners: ["e", "Its parent's shareholders"] };
/** Who the shares in the issue are kept for: by count when the document gives every part and they add up, else by the percentages it sets ("not less than 35%"). */
export function keptFor(f: Facts): Whole | null {
  const s = f.split;
  if (!s) return null;
  const row = (k: string) => s.rows.find((x) => x.key === k), qib = row("qib"), anchor = row("anchor")?.shares ?? 0;
  const counts = (["anchor", "qib", "nii", "retail", "maker", "staff", "owners"] as const).map((k) => ({ k, v: k === "qib" ? (qib?.shares ?? 0) - anchor : row(k)?.shares ?? 0 })).filter((x) => x.v > 0);
  const total = row("total")?.shares, sum = counts.reduce((t, x) => t + x.v, 0);
  if (total && qib?.shares && Math.abs(sum - total) / total < 0.01)
    return { title: "Who the shares are kept for", total: `${sharesText(total)} shares`, page: s.page, parts: counts.map(({ k, v }) => ({ key: FOR[k][0], name: k === "qib" && anchor ? "Other large institutions" : FOR[k][1], value: v, pct: share(v, total) })) };
  const set = (["qib", "nii", "retail"] as const).map((k) => ({ k, x: row(k) })).filter((x) => x.x?.pct != null);
  if (set.length !== 3 || Math.abs(set.reduce((t, x) => t + x.x!.pct!, 0) - 100) > 0.5) return null;
  return { title: "Who the shares are kept for", total: "of the shares open to the public", page: s.page,
    parts: set.map(({ k, x }) => ({ key: FOR[k][0], name: FOR[k][1], value: x!.pct!, pct: x!.pct!, words: `${x!.least ? "at least" : "at most"} ${x!.pct}%` })) };
}

/** Where a US offering's money goes: what reaches the company and the underwriters' cut. */
export function moneyWent(f: Facts): Whole | null {
  const u = f.us;
  if (!u?.net_total || !u.discount_total) return null;
  const all = u.net_total + u.discount_total;
  return { title: "Where the money goes", total: dollars(all), parts: [{ key: "own", name: "Reaches the company", value: u.net_total, pct: share(u.net_total, all), words: dollars(u.net_total) },
    { key: "rest", name: "Kept by the underwriters", value: u.discount_total, pct: share(u.discount_total, all), words: dollars(u.discount_total) }], note: "Before the offering's own costs." };
}

/** What the money is for, as short lines: the document's table, else the numbered list in its own words. */
export function objectLines(f: Facts): { name: string; amount?: number | null; figures?: string | null }[] {
  if (f.utilisation?.rows.length) return f.utilisation.rows.map((x) => ({ name: x.label, amount: x.amount }));
  if (f.objects?.table?.rows.length) return f.objects.table.rows.map((x) => ({ name: x.label, figures: x.figures && f.objects?.table?.unit ? `${x.figures} (${f.objects.table.unit})` : x.figures }));
  const t = f.objects?.text ?? "", out: string[] = [];
  for (let n = 1, at = t.search(/(?:^|\s)1[.)]\s/); at >= 0; n++) {
    const from = t.slice(at).replace(/^\s*\d+[.)]\s*/, ""), next = from.search(new RegExp(`(?:^|[\\s;])${n + 1}[.)]\\s`));
    const own = (next >= 0 ? from.slice(0, next) : from.split(/\.\s|\(Coll|;|$/)[0]).replace(/[;,.\s]*(?:\band\b)?[;,.\s]*$/i, "").trim();
    if (own) out.push(own[0].toUpperCase() + own.slice(1));
    if (next < 0) break;
    at = t.length - from.length + next;
  }
  return out.length > 1 && out.every((x) => x.length < 220) ? out.map((name) => ({ name })) : [];
}

export interface YearBar { year: string; rows: { key: string; label: string; value: number; share: number }[] }
/** Revenue and profit, a year at a time from the oldest, each bar against the largest figure. */
export function yearBars(f: Facts): YearBar[] {
  const fin = f.financials;
  if (!fin) return [];
  const rows = fin.rows.filter((x) => x.key === "revenue" || x.key === "profit"), top = Math.max(0, ...rows.flatMap((x) => x.values.map((v) => Math.abs(v ?? 0))));
  return top ? fin.years.map((year, i) => ({ year, rows: rows.flatMap((x) => (x.values[i] == null ? [] : [{ key: x.key, label: x.key === "profit" ? (x.values[i]! < 0 ? "Loss" : "Profit") : "Revenue", value: x.values[i]!, share: (Math.abs(x.values[i]!) / top) * 100 }])) })).filter((y) => y.rows.length).reverse() : [];
}
/** An amount of the document's own table, in its unit. */
export const amountText = (v: number | null | undefined, unit: string) => (v == null ? "–" : /\$/.test(unit) ? `${v < 0 ? "−" : ""}${dollars(Math.abs(v) * 1e6)}` : croreText(v));

export interface OwnerRow { name: string; role: string; sells: boolean; shares?: number; cost?: number | null }
/** Promoters, selling holders and what each paid a share: one line a person or company. */
export function ownerRows(f: Facts): OwnerRow[] {
  const key = (n: string) => n.toLowerCase().replace(/[^a-z0-9]/g, ""), out: OwnerRow[] = [], sells = new Set((f.selling ?? []).map((s) => key(s.name)));
  const put = (name: string, role: string) => { const was = out.find((x) => key(x.name) === key(name)); if (!was) out.push({ name, role, sells: sells.has(key(name)) }); return was ?? out[out.length - 1]; };
  (f.promoters ?? []).forEach((n) => put(n, "Promoter"));
  (f.selling ?? []).forEach((s) => put(s.name, s.kind));
  (f.cost?.rows ?? []).forEach((c) => { const x = put(c.name, /sell/i.test(c.role ?? "") ? "Selling shareholder" : /promoter/i.test(c.role ?? "") ? "Promoter" : "Holder"); x.shares = c.shares; x.cost = c.cost; });
  return out;
}

/** The document a reader would open first: the final prospectus, then the red herring, then the draft. */
export function mainDoc(docs: DocLink[]): DocLink | null {
  const rank = (d: DocLink) => (/424B/i.test(d.kind) ? 0 : /^RHP/i.test(d.kind) ? 1 : /^PROSP/i.test(d.kind) ? 0 : /DRHP/i.test(d.kind) ? 3 : 2);
  return [...docs].sort((a, b) => rank(a) - rank(b))[0] ?? null;
}

/** "Opens on Monday 28 December", "Closes today at 4 pm": what happens next, said once under the name. */
export function nextWords(r: Row, today: string): string | null {
  const long = (iso: string) => { const d = new Date(`${iso.slice(0, 10)}T00:00:00Z`), n = num(iso) - num(today);
    return n === 0 ? "today" : n === 1 ? "tomorrow" : `on ${d.toLocaleDateString("en-GB", { weekday: "long", timeZone: "UTC" })} ${d.getUTCDate()} ${d.toLocaleDateString("en-GB", { month: "long", timeZone: "UTC" })}`; };
  if (r.stage === "withdrawn" || r.stage === "social") return null;
  if (r.market === "US") return r.stage === "listed" && r.priced ? `Trading since ${fmtDate(r.priced)}` : r.priced ? `Priced ${fmtDate(r.priced)}` : r.expected ? `Expected to price ${long(r.expected)}` : null;
  if (r.stage === "upcoming" && r.open) return `Opens ${long(r.open)}`;
  if (r.stage === "open" && r.close) return `Closes ${long(r.close)}${r.close_time ? ` at ${clockText(r.close_time).toLowerCase()}` : ""}`;
  if (r.stage === "closed" && r.listing) return r.listing < today ? "Bidding is over, the listing isn't confirmed yet" : `Bidding is over, lists ${long(r.listing)}${r.listing_expected ? " by the timetable" : ""}`;
  return r.stage === "listed" && r.listing ? `Listed on ${fmtDate(r.listing)}` : null;
}

/** "1.61 crore", "25.3 lakh": a count of shares short enough for a line; the table has the whole number. */
export const roundShares = (n: number | null | undefined) => (n == null ? "–" : n >= 1e7 ? `${(n / 1e7).toFixed(2)} crore` : n >= 1e5 ? `${(n / 1e5).toFixed(1)} lakh` : sharesText(n));
/** A bidder's category in plain words; one the exchange names some other way keeps its name. */
export const bidderName = (label: string) => (/^qualified institutional/i.test(label) ? "Large institutions" : /^retail/i.test(label) ? "Small investors" : /^non-institutional investors?$/i.test(label) ? "Bids over ₹2 lakh"
  : label.replace(/^non-institutional, (.)/i, (_, c: string) => c.toUpperCase()));
/** The categories' bids as bars against the most sought one; without a count of times (an SME issue) by the shares bid for. `one`: where every share on offer has a bid. */
export function bidBars(s: Subscription) {
  const rows = s.rows.filter((r) => r.sr !== "total"), byTimes = rows.some((r) => r.times != null), top = Math.max(byTimes ? 1 : 0, ...rows.map((r) => (byTimes ? r.times : r.bid) ?? 0));
  return { one: byTimes && top ? 100 / top : null, rows: rows.map((r) => { const v = byTimes ? r.times : r.bid; return { name: bidderName(r.label), full: r.label, share: top ? ((v ?? 0) / top) * 100 : 0, value: v == null ? "–" : byTimes ? timesText(v).replace(" times", "x") : sharesText(v),
    tone: byTimes ? (v != null && v < 1 ? "orange" as const : "up" as const) : "blue" as const, note: r.offered ? `${roundShares(r.bid)} for ${roundShares(r.offered)}` : r.bid != null && byTimes ? roundShares(r.bid) : undefined }; }) };
}

/** The earnings per share of the periods that are not among the years of the revenue table (a part year), so nothing read is left out. */
export const otherEps = (f: Facts) => (f.eps?.rows ?? []).filter((x) => !(f.financials ?? f.statements)?.years.some((y) => sameYear(x.period, y)));
/** An earnings row's period is this year of the accounts: the same month, or "Fiscal 2026" beside the year that ends in 2026. */
export const sameYear = (period: string, year: string) => { const a = yearKey(period), b = yearKey(year), n = /^(?:fiscal|fy|financial year)\s*(\d{4})$/i.exec(period.trim()); return b != null && (a === b || (!!n && b.startsWith(n[1]))) || period === year; };
/** Basic and diluted earnings a share for one year of the accounts. */
export const epsOf = (f: Facts, year: string) => f.eps?.rows.find((x) => sameYear(x.period, year));
/** Shares that existing holders sell are part of this issue: by the exchange's row or by the document's own split. */
export const hasSale = (d: IpoDetail) => { const r = d.ipo; return !!(r.ofs_cr || r.ofs || r.size_parts?.ofs_cr || r.size_parts?.ofs || d.facts.split?.rows.some((x) => (x.key === "ofs" || /offer for sale/i.test(x.label)) && (x.shares || x.amount))); };
