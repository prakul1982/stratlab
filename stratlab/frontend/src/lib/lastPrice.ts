import { fmtDate } from "./format";

/* What a table may call the last price it keeps of a company: a session's close, or (a page read while the market traded, with no candle of the day yet: `price_last` on the
 * screener's rows, `last_live` on a calendar's) a price read on that day. One name for a column of closes, another where every row's price is one still moving. */
type Priced = { price?: number | null; price_at?: string | null; price_last?: boolean };
const dayOf = (iso: string) => fmtDate(iso.slice(0, 10), { year: false });

/** The column's name over these rows. */
export const lastHead = (rows: Priced[]): "Last close" | "Last price" => {
  const priced = rows.filter((r) => r.price != null);
  return priced.length && priced.every((r) => r.price_last) ? "Last price" : "Last close";
};
/** What a row says under its price: that it is no close where the column says close, or the day of a close of another day than the page's. */
export function lastLine(r: Priced, head: string, asOf: string | null | undefined): string | null {
  if (r.price == null || !r.price_at) return null;
  if (r.price_last && head === "Last close") return `Price on ${dayOf(r.price_at)}, not a close`;
  return asOf && r.price_at.slice(0, 10) !== asOf.slice(0, 10) ? `${dayOf(r.price_at)} ${r.price_last ? "price" : "close"}` : null;
}
/** A calendar's words for the price it keeps: "Last close, Thu 8 Oct", or "Price read on Thu 8 Oct" (`day`: the page's own way to say a day). */
export const lastSaid = (r: { last_at?: string | null; last_live?: boolean }, day: (iso: string) => string): string =>
  r.last_live ? `Price read${r.last_at ? ` on ${day(r.last_at)}` : ""}` : r.last_at ? `Last close, ${day(r.last_at)}` : "Last close";
