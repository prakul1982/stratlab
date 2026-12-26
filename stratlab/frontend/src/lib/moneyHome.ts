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
  buckets?: { key: string; rate: number }[]; rows?: { term: string }[]; not_counted?: { sales: number } | null; audit?: string | null;
  total?: { available: boolean; total?: number; regime?: string; income?: { business?: number; intraday?: number } }; other_regime?: { regime: string; total?: number | null } | null }

export const REGIME = { new: "New", old: "Old" } as Record<string, string>;
/** The year's tax as the report gives it, under the rules asked for: the person's own (the default), or the other's, when the report worked that out too. */
export function taxFigure(y: TaxYear | null, regime: string): { value: number; regime: string | null; both: boolean } {
  const own = y?.total?.available ? y.total.regime ?? null : null, other = y?.other_regime;
  const both = own != null && !!other && other.total != null;
  if (both && regime && regime === other!.regime) return { value: other!.total!, regime: other!.regime, both };
  return { value: y?.total?.available ? y.total.total ?? 0 : y?.tax_with_cess ?? 0, regime: own, both };
}
/** "Short-term gains, 20%": the rate beside the kind where the year has just one for it. */
const rated = (y: TaxYear, start: string) => { const rates = new Set((y.buckets ?? []).filter((b) => b.key.startsWith(start)).map((b) => b.rate)); return rates.size === 1 ? `, ${Number(([...rates][0] * 100).toFixed(2))}%` : ""; };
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
