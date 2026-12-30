import { yearHasTrades } from "./fy";
/* Money home's picture (Release 246): which of its parts are shown and in what order, what the tax card draws, and where a day stands on the line of dates ahead.
 * Every figure is the server's own (GET /tax): nothing about the tax is worked out here. */
export const MONEY_VIEW = { p: "1y", line: "value", fy: "", regime: "", ahead: "180" };
export const AHEAD = [{ value: "60", label: "60 days" }, { value: "180", label: "6 months" }, { value: "365", label: "1 year" }];
/** The calendar gives at most this many days at once. */
export const AHEAD_MOST = 390;
export const aheadDays = (v: string): number => { const n = Number(v.replace(/^c:/, "")); return Number.isFinite(n) && n >= 1 ? Math.min(AHEAD_MOST, Math.round(n)) : 180; };

export const CARDS = [{ id: "holdings", name: "My Holdings", half: true }, { id: "tax", name: "Tax", half: true }, { id: "coming", name: "Coming up", half: false }, { id: "more", name: "The rest of your money", half: false }] as const;
export type CardId = (typeof CARDS)[number]["id"];
export interface Kept { id: CardId; on: boolean }
/** The parts as kept on this device ("tax,-coming,holdings": a minus is hidden); one the page has since gained is at its own place, shown. */
export function keptCards(kept: string): Kept[] {
  const seen = new Set<string>(), out: Kept[] = [];
  for (const w of kept.split(",")) { const id = w.replace(/^-/, ""), c = CARDS.find((x) => x.id === id); if (c && !seen.has(id)) { seen.add(id); out.push({ id: c.id, on: !w.startsWith("-") }); } }
  CARDS.forEach((c, i) => { if (!seen.has(c.id)) out.splice(i, 0, { id: c.id, on: true }); });
  return out;
}
export const cardsText = (cards: Kept[]): string => { const t = cards.map((c) => (c.on ? c.id : `-${c.id}`)).join(","); return t === CARDS.map((c) => c.id).join(",") ? "" : t; };
export const moveCard = (cards: Kept[], id: CardId, by: -1 | 1): Kept[] => { const i = cards.findIndex((c) => c.id === id), j = i + by, out = [...cards]; if (i < 0 || j < 0 || j >= out.length) return cards; [out[i], out[j]] = [out[j], out[i]]; return out; };
/** The rows they are drawn in: two halves next to each other share one, and a half alone has the whole width. */
export function cardRows(cards: Kept[]): CardId[][] {
  const half = (id: CardId) => CARDS.find((c) => c.id === id)!.half, rows: CardId[][] = [];
  for (const c of cards) { if (!c.on) continue; const last = rows[rows.length - 1]; if (half(c.id) && last?.length === 1 && half(last[0])) last.push(c.id); else rows.push([c.id]); }
  return rows;
}

export interface TaxYear { fy: number; label: string; count: number; intraday: { count: number }; business: { segments: unknown[] }; units?: unknown; tax_with_cess: number; stcg: { net: number }; ltcg: { net: number }; exemption: { left: number; used?: number; limit?: number | null };
  buckets?: { key: string; rate: number | null }[]; rows?: { term: string; gain?: number }[]; not_counted?: { sales: number } | null; audit?: string | null;
  foreign?: { st: { net: number }; lt: { net: number }; count: number } | null; mutual_funds?: { count: number; gain: number } | null; carry_forward?: { st: number; lt: number }; tax?: number;
  total?: TaxSum & { available: boolean; income?: { business?: number; intraday?: number; total?: number; standard_deduction?: number; deductions?: number }; carry_forward?: { speculative: number; business: number }; brought_forward?: { used?: number }[] };
  other_regime?: (TaxSum & { regime: string }) | null }
/** What a year's tax is added up from (tax_total.estimate). */
export interface TaxSum { regime?: string; total?: number | null; slab_tax?: number | null; special_tax?: number | null; rebate?: number | null; surcharge?: number | null; surcharge_rate?: number | null; cess?: number | null }
/** What the year being filed still needs (GET /tax `payable`): the tax less what is paid, with the interest and the late fee, as the Calendar's own item has it. */
export interface TaxDue { fy: number; label?: string; locked?: boolean; tax?: number; tds?: number; tcs?: number; advance?: number; self_assessment?: number; refund?: number; interest_234a?: number; interest_234b?: number; interest_234c?: number; fee_234f?: number; interest_held?: boolean; total?: number }

export const REGIME = { new: "New", old: "Old" } as Record<string, string>;
/** The year's tax as the report gives it, under the rules asked for: the person's own (the default), or the other's, when the report worked that out too. */
export function taxFigure(y: TaxYear | null, regime: string): { value: number; regime: string | null; both: boolean } {
  const own = y?.total?.available ? y.total.regime ?? null : null, other = y?.other_regime;
  const both = own != null && !!other && other.total != null;
  if (both && regime && regime === other!.regime) return { value: other!.total!, regime: other!.regime, both };
  return { value: y?.total?.available ? y.total.total ?? 0 : y?.tax_with_cess ?? 0, regime: own, both };
}
/** "Short-term gains, 20%": the rate beside the kind where the year has just one for it. */
const rated = (y: TaxYear, start: string) => { const rates = new Set((y.buckets ?? []).filter((b) => b.key.startsWith(start)).map((b) => b.rate)); const one = rates.size === 1 ? [...rates][0] : null; return one != null ? `, ${Number((one * 100).toFixed(2))}%` : ""; };
export interface TaxBar { id: string; name: string; value: number; tone?: "muted" | "down" }
/** What the year's tax comes from: the gains of each kind, the part of the long-term gains with no tax, and business income where there is any. */
export function taxBars(y: TaxYear | null): TaxBar[] {
  if (!y || !yearHasTrades(y)) return [];
  const tone = (v: number) => (v < 0 ? "down" as const : undefined), biz = y.total?.income?.business ?? 0, intra = y.total?.income?.intraday ?? 0;
  return [{ id: "st", name: `Short-term gains${rated(y, "st")}`, value: y.stcg.net, tone: tone(y.stcg.net) }, { id: "lt", name: `Long-term gains${rated(y, "lt")}`, value: y.ltcg.net, tone: tone(y.ltcg.net) },
    { id: "free", name: "Of that, tax-free", value: y.exemption.used ?? 0, tone: "muted" as const },
    ...(biz ? [{ id: "biz", name: "F&O and other business", value: biz, tone: tone(biz) }] : []), ...(intra ? [{ id: "intra", name: "Intraday income", value: intra, tone: tone(intra) }] : [])];
}
/** The lots sold in a year by how long they were held: "3 long-term, 2 short-term". */
export function lotsSaid(y: TaxYear | null): string {
  const lt = y?.rows?.filter((r) => /^L/i.test(r.term)).length ?? 0, st = (y?.rows?.length ?? 0) - lt;
  return [lt ? `${lt} long-term` : "", st ? `${st} short-term` : ""].filter(Boolean).join(", ");
}
/** A date's detail as one line under the picture, its first sentence; the closed table has the whole of it. */
export const firstLine = (t: string): string => t.split(/(?<=[a-z)%\d]\.)\s+(?=[A-Z])/)[0];

/** The unpaid part of the year on show, when the report has it: the person's own regime only, and never a bill for a salary whose TDS isn't entered (the Calendar's rule). */
export const dueOf = (y: TaxYear | null, p: TaxDue | null | undefined, regime: string): TaxDue | null =>
  (!y || !p || p.locked || p.interest_held || p.fy !== y.fy || (regime && y.total?.available && regime !== y.total.regime) ? null : p);
export const lateOf = (p: TaxDue | null): { interest: number; fee: number } => ({ interest: (p?.interest_234a ?? 0) + (p?.interest_234b ?? 0) + (p?.interest_234c ?? 0), fee: p?.fee_234f ?? 0 });

export interface Kept3 { made: number; keep: number; tax: number; late: number; lateName: string }
/** What was made in the year and where it goes: kept, tax, and late interest. Said in words instead for a year with nothing made, or with a loss the year couldn't use. */
export function keepOf(y: TaxYear | null, value: number, p: TaxDue | null): Kept3 | string {
  if (!y) return "Nothing sold in this year yet.";
  const t = y.total, i = t?.income;
  const lost = (y.carry_forward?.st ?? 0) + (y.carry_forward?.lt ?? 0) + (t?.carry_forward?.speculative ?? 0) + (t?.carry_forward?.business ?? 0);
  if (lost > 0.5) return "This year has a loss it couldn't use, so there is no bar of what you keep.";
  const made = t?.available && i?.total != null ? i.total + (i.standard_deduction ?? 0) + (i.deductions ?? 0) + (t.brought_forward ?? []).reduce((a, b) => a + (b.used ?? 0), 0) : y.stcg.net + y.ltcg.net;
  if (!(made > 0.5)) return "Nothing was made in this year, so there is no bar of what you keep.";
  const { interest, fee } = lateOf(p), late = interest + fee, keep = made - value - late;
  if (keep < 0) return "The tax and interest are more than the year made, so there is no bar of what you keep.";
  return { made, keep, tax: value, late, lateName: fee ? (interest ? "Interest and late fee" : "Late fee") : "Late interest" };
}

export interface ClimbStep { id: string; name: string; value: number; from: number; to: number; tone: "part" | "whole" | "late" | "pay" | "less"; whole?: boolean }
const rateWord = (r: number | null | undefined) => (r ? ` ${Number((r * 100).toFixed(2))}%` : "");
/** The tax as bars that climb: income tax, less a rebate, surcharge, cess, the tax; then what is paid already, late interest and the late fee, to what is still to pay. A step of nothing is left out. */
export function taxClimb(y: TaxYear | null, regime: string, p: TaxDue | null): ClimbStep[] {
  if (!y) return [];
  const own: TaxSum | null = y.total?.available ? y.total : null, sum = own && regime && y.other_regime?.regime === regime && y.other_regime.total != null ? y.other_regime : own;
  const tax = sum ? sum.total ?? 0 : y.tax_with_cess, income = sum ? (sum.slab_tax ?? 0) + (sum.special_tax ?? 0) : y.tax ?? y.tax_with_cess;
  let at = 0;
  const out: ClimbStep[] = [], add = (id: string, name: string, value: number, tone: ClimbStep["tone"]) => { if (Math.abs(value) < 0.5) return; out.push({ id, name, value, from: at, to: at + value, tone }); at += value; };
  const all = (id: string, name: string, value: number, tone: ClimbStep["tone"]) => { out.push({ id, name, value, from: 0, to: value, tone, whole: true }); at = value; };
  if (tax < 0.5) return [];
  add("income", "Income tax", income, "part"); add("rebate", "Rebate", -(sum?.rebate ?? 0), "less"); add("surcharge", `Surcharge${rateWord(sum?.surcharge_rate)}`, sum?.surcharge ?? 0, "part"); add("cess", "Cess 4%", sum ? sum.cess ?? 0 : tax - income, "part");
  all("tax", "Tax", tax, "whole");
  if (!p) return out;
  const { interest, fee } = lateOf(p), paid = (p.tds ?? 0) + (p.tcs ?? 0) + (p.advance ?? 0) + (p.self_assessment ?? 0);
  add("paid", "Already paid", -Math.min(paid, tax), "less"); add("late", "Late interest", interest, "late"); add("fee", "Late fee", fee, "late");
  if (paid > 0.5 || interest + fee > 0.5) all("pay", "To pay", p.total ?? 0, "pay");
  return out;
}
/** A step's amount on a bar: in lakh (or thousand) for the whole picture, so the bars can be read against each other. */
export function climbUnit(steps: readonly ClimbStep[]): { words: string; say: (v: number) => string } {
  const top = Math.max(0, ...steps.flatMap((s) => [s.from, s.to])), [by, words, tail] = top >= 1e5 ? [1e5, "in ₹ lakh", " L"] : top >= 1e4 ? [1e3, "in ₹ thousand", "k"] : [1, "in ₹", ""], dp = by === 1 ? 0 : top / by >= 20 ? 1 : 2;
  return { words, say: (v) => (Math.abs(v) / by).toLocaleString("en-IN", { minimumFractionDigits: dp, maximumFractionDigits: dp }) + tail };
}
/** The two regimes beside each other, where the report worked both out: which comes to less, and by how much. */
export function regimesSaid(y: TaxYear | null): { less: string; by: number; other: string; otherTotal: number } | null {
  const own = y?.total?.available ? y.total : null, o = y?.other_regime;
  if (!own?.regime || own.total == null || !o || o.total == null) return null;
  const mine = own.total <= o.total;
  return { less: mine ? own.regime : o.regime, by: Math.abs(own.total - o.total), other: mine ? o.regime : own.regime, otherTotal: Math.max(own.total, o.total) };
}
/** Every line the year's income can have, for the tax card's figures: business first, then the gains; one that isn't there is left out, but the gains of both terms are always said. */
export function taxLines(y: TaxYear | null): TaxBar[] {
  const bars = taxBars(y), us = (y?.foreign?.st.net ?? 0) + (y?.foreign?.lt.net ?? 0), rank = ["biz", "intra", "st", "lt", "free"];
  return [...bars.sort((a, b) => rank.indexOf(a.id) - rank.indexOf(b.id)), ...(y?.foreign?.count ? [{ id: "us", name: "US stocks", value: us, tone: us < 0 ? "down" as const : undefined }] : [])];
}

export interface StockBar { id: string; name: string; full: string; value: number | null; /** in rupees: what was put in that is still there, the gain on top, or what was lost */ put: number; gain: number; lost: number; pnl: number | null }
/** Each stock held as a bar of the money put in with its gain on top (or what was lost), the largest first, all to one scale. One with no buy price is a bar of its value. */
export function stockBars(rows: readonly { symbol: string; name: string; value: number | null; invested: number | null; pnl: number | null; market?: string }[], usdInr: number | null | undefined): StockBar[] {
  return rows.map((r) => {
    const x = r.market === "US" ? usdInr ?? null : 1, v = r.value ?? r.invested, value = v == null || x == null ? null : v * x, pnl = r.pnl == null || x == null ? null : r.pnl * x;
    const gain = Math.max(0, pnl ?? 0), lost = Math.max(0, -(pnl ?? 0));
    return { id: `${r.market ?? "IN"}:${r.symbol}`, name: r.symbol, full: r.name, value, put: Math.max(0, (value ?? 0) - gain), gain, lost, pnl };
  }).sort((a, b) => (b.value ?? -1) - (a.value ?? -1));
}
/** A year's sales at a gain and at a loss. */
export const soldSides = (y: TaxYear | null): { gain: number; loss: number; sum: number } => { const r = y?.rows ?? []; return { gain: r.filter((x) => (x.gain ?? 0) > 0).length, loss: r.filter((x) => (x.gain ?? 0) < 0).length, sum: r.reduce((a, x) => a + (x.gain ?? 0), 0) }; };
/** Twelve months of dividends to this one, by the day each was recorded; a month with none is there with nothing. */
export function monthsPaid(list: readonly { record_date?: string | null; ex_date: string; total: number }[], today: string): { month: string; value: number }[] {
  const [y, m] = [Number(today.slice(0, 4)), Number(today.slice(5, 7))];
  return Array.from({ length: 12 }, (_, i) => { const n = y * 12 + m - 1 - (11 - i), month = `${Math.floor(n / 12)}-${String((n % 12) + 1).padStart(2, "0")}`; return { month, value: list.filter((d) => (d.record_date ?? d.ex_date).startsWith(month)).reduce((a, d) => a + d.total, 0) }; });
}
/** A date's title without the amount its row says at the right. */
export const titleOnly = (title: string, amount: number | null | undefined): string => (amount == null ? title : title.replace(/:\s*₹[\d,.]+(\s+still due)?$/, ""));
