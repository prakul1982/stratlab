import type { GroupMember, Market } from "./types";
import type { PickBox } from "../components/trade/PickBoxes";
import type { WatchList } from "./watch";

/* The markets a notebook can test on, as boxes (/n/:id/market): their plain names, their drawings, and what the last row says of a pick. */

export const PLACE: Record<string, Pick<PickBox, "name" | "icon" | "tint"> & { line?: string }> = {
  IN: { name: "Indian shares", icon: "building", tint: "blue", line: "NSE, BSE and F&O" },
  US: { name: "US shares", icon: "globe", tint: "green" },
  INDEX: { name: "Indian indices", icon: "pulse", tint: "purple", line: "NIFTY 50 and Bank" },
  CRYPTO: { name: "Crypto", icon: "bolt", tint: "orange", line: "Bitcoin and more" },
  FX: { name: "Currencies", icon: "swap", tint: "gold", line: "Dollar, euro, yen" },
  CMDTY: { name: "Gold, silver, oil", icon: "coins", tint: "gold", line: "World prices" },
  MCX: { name: "Indian commodities", icon: "layers", tint: "purple", line: "MCX futures" },
  CDS: { name: "Rupee futures", icon: "percent", tint: "teal", line: "USD/INR, on the NSE" },
  UK: { name: "UK shares", icon: "globe", tint: "green", line: "London" },
  EU: { name: "European shares", icon: "globe", tint: "green", line: "Xetra and Euronext" },
  JP: { name: "Japanese shares", icon: "globe", tint: "green", line: "Tokyo" },
  CSV: { name: "Your own candles", icon: "upload", tint: "grey", line: "Upload a CSV" },
};
const ORDER = ["IN", "US", "INDEX", "CRYPTO", "FX", "CMDTY", "MCX", "CDS", "UK", "EU", "JP", "CSV"];
const STATE: Record<Market["status"], string> = { live: "", offline: ", offline", soon: ", coming soon" };

/** Every market the server gives as a box, the best known first, and one it added since at the end; the indices are India's, so they come and go with it. */
export function marketBoxes(markets: Market[]): PickBox[] {
  const by = new Map(markets.map((m) => [m.id, m])), at = (id: string) => (ORDER.includes(id) ? ORDER.indexOf(id) : ORDER.length - 1.5);
  return [...markets.map((m) => m.id), ...(by.has("IN") ? ["INDEX"] : [])].sort((a, b) => at(a) - at(b)).map((id) => {
    const m = by.get(id === "INDEX" ? "IN" : id)!, p = PLACE[id];
    return { value: id, name: p?.name ?? m.name, icon: p?.icon ?? "globe", tint: p?.tint ?? "grey", line: `${p?.line ?? m.venues}${STATE[m.status]}` };
  });
}

/** What a box's search keeps: only the indices under "Indian indices", everything elsewhere. */
export const kindsOf = (box: string | null): string[] | undefined => (box === "INDEX" ? INDEX_ONLY : undefined);
const INDEX_ONLY = ["INDEX"];

/** How far back a market's candles go, in words: 3,650 days are 10 years. */
export function backSaid(days: number): string {
  if (days >= 364) { const y = Math.round(days / 365); return `${y} year${y === 1 ? "" : "s"}`; }
  return days >= 90 ? `${Math.round(days / 30)} months` : `${days} days`;
}

/** The shares, coins or pairs of one market in the person's first watchlist, as a group takes them (up to 50, no index). */
export function watched(lists: WatchList[], market: string): GroupMember[] {
  const own = lists.find((l) => l.default) ?? lists[0];
  return (own?.items ?? []).filter((x) => x.market === market && x.kind !== "index" && x.kind !== "future").slice(0, 50).map((x) => ({ symbol: x.symbol }));
}

/** The most of the pot one trade of a group takes, in percent: an equal share for each place, or the rules' own most in one trade where that is less (engine/core.py, _open). */
export const shareOf = (open: number, each: number): number => Math.round(Math.min(each, 100 / open) * 10) / 10;
