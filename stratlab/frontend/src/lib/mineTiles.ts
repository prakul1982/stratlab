/* The markets a person can put on My space's Markets card (the owner, 29 Dec 2026: "we can add more commodities", "should we give editing options here"): what each is called,
 * where its closes come from (GET /watch/board, one read for all of them) and how its level is written. Pure, so each rule is tested on its own (unit/mine-tiles.test.mjs). */

export type Over = "day" | "week" | "month";
export type Money = "INR" | "USD";
export interface MarketTile { id: string; label: string; /** its id in the one read */ feed: string; group: string; /** a good has a price in rupees and one in dollars */ good?: boolean; /** how to write the level */ fmt: (v: number) => string }
export interface TilePrefs { ids: string[]; over: Over; money: Money }

const grouped = (loc: string, pre = "") => (v: number) => pre + Math.round(v).toLocaleString(loc);
const fixed = (dp: number, pre = "") => (v: number) => pre + v.toLocaleString("en-IN", { minimumFractionDigits: dp, maximumFractionDigits: dp });
/** A good's price: whole from a thousand up, else with its paise or cents. */
export const goodPrice = (v: number, money: string): string => { const dp = v >= 1000 ? 0 : 2; return (money === "USD" ? "$" : "₹") + v.toLocaleString(money === "USD" ? "en-US" : "en-IN", { minimumFractionDigits: dp, maximumFractionDigits: dp }); };

const IN = "Indian indices", WORLD = "World indices", FX = "Currencies and coins", METAL = "Metals and energy", FARM = "Farm goods";
const good = (id: string, label: string, group: string): MarketTile => ({ id, label, feed: `GOOD:${id.toUpperCase()}`, group, good: true, fmt: (v) => goodPrice(v, "INR") });
export const TILES: MarketTile[] = [
  { id: "nifty", label: "NIFTY 50", feed: "IN:^NSEI", group: IN, fmt: grouped("en-IN") },
  { id: "sensex", label: "SENSEX", feed: "IN:^BSESN", group: IN, fmt: grouped("en-IN") },
  { id: "banknifty", label: "NIFTY BANK", feed: "IN:^NSEBANK", group: IN, fmt: grouped("en-IN") },
  { id: "nifty500", label: "NIFTY 500", feed: "IN:^CRSLDX", group: IN, fmt: grouped("en-IN") },
  { id: "niftyit", label: "NIFTY IT", feed: "IN:^CNXIT", group: IN, fmt: grouped("en-IN") },
  { id: "indiavix", label: "India VIX", feed: "IN:^INDIAVIX", group: IN, fmt: fixed(2) },
  { id: "sp500", label: "S&P 500", feed: "US:^GSPC", group: WORLD, fmt: grouped("en-US") },
  { id: "nasdaq", label: "NASDAQ", feed: "US:^IXIC", group: WORLD, fmt: grouped("en-US") },
  { id: "dow", label: "Dow Jones", feed: "US:^DJI", group: WORLD, fmt: grouped("en-US") },
  { id: "usvix", label: "US VIX", feed: "US:^VIX", group: WORLD, fmt: fixed(2) },
  { id: "usdinr", label: "USD/INR", feed: "FX:USDINR=X", group: FX, fmt: fixed(2) },
  { id: "eurinr", label: "EUR/INR", feed: "FX:EURINR=X", group: FX, fmt: fixed(2) },
  { id: "gbpinr", label: "GBP/INR", feed: "FX:GBPINR=X", group: FX, fmt: fixed(2) },
  { id: "eurusd", label: "EUR/USD", feed: "FX:EURUSD=X", group: FX, fmt: fixed(4) },
  { id: "bitcoin", label: "Bitcoin", feed: "CRYPTO:BTC-USD", group: FX, fmt: grouped("en-US", "$") },
  { id: "ethereum", label: "Ethereum", feed: "CRYPTO:ETH-USD", group: FX, fmt: grouped("en-US", "$") },
  good("gold", "Gold", METAL), good("silver", "Silver", METAL), good("crude", "Crude oil", METAL), good("natgas", "Natural gas", METAL), good("copper", "Copper", METAL), good("aluminium", "Aluminium", METAL),
  good("zinc", "Zinc", METAL), good("lead", "Lead", METAL), good("platinum", "Platinum", METAL), good("brent", "Brent crude", METAL),
  good("wheat", "Wheat", FARM), good("corn", "Corn", FARM), good("soybean", "Soybean", FARM), good("sugar", "Sugar", FARM), good("coffee", "Coffee", FARM), good("cotton", "Cotton", FARM),
];
export const TILE_GROUPS = [IN, WORLD, FX, METAL, FARM];
export const MOST_TILES = 12;
export const DEFAULT_TILES: TilePrefs = { ids: ["nifty", "sensex", "banknifty", "sp500", "nasdaq", "usdinr", "gold", "silver", "crude", "natgas", "copper", "aluminium"], over: "day", money: "INR" };
/** The card's own twelve for a person whose market is the US (Settings, "Your market"; lib/homeMarket): American indices first and goods in dollars. My space led with NIFTY, SENSEX and gold in rupees for them. */
export const US_TILES: TilePrefs = { ids: ["sp500", "nasdaq", "dow", "usvix", "nifty", "usdinr", ...DEFAULT_TILES.ids.slice(6)], over: "day", money: "USD" };
export const tilesFor = (home: "IN" | "US"): TilePrefs => (home === "US" ? US_TILES : DEFAULT_TILES);

/** The person's saved choice made safe: only tiles there are, each once, at most twelve; none saved, or none left, is the card's own twelve. */
export function cleanTiles(raw: unknown): TilePrefs {
  const r = (raw && typeof raw === "object" ? raw : {}) as Partial<Record<keyof TilePrefs, unknown>>;
  const ids = (Array.isArray(r.ids) ? [...new Set(r.ids)] : []).filter((x): x is string => TILES.some((t) => t.id === x)).slice(0, MOST_TILES);
  return { ids: ids.length ? ids : DEFAULT_TILES.ids, over: r.over === "week" || r.over === "month" ? r.over : "day", money: r.money === "USD" ? "USD" : "INR" };
}
export const sameTiles = (a: TilePrefs, b: TilePrefs) => a.over === b.over && a.money === b.money && a.ids.join() === b.ids.join();
/** The tiles as the card draws them: the indices, pairs and coins, then the goods, each in the person's order. */
export function tileRows(p: TilePrefs): { name: string; tiles: MarketTile[] }[] {
  const all = p.ids.map((id) => TILES.find((t) => t.id === id)!), side = (g: boolean) => all.filter((t) => !!t.good === g), first = side(false), goods = side(true);
  const pairs = first.some((t) => t.group === FX), index = first.some((t) => t.group !== FX), coins = first.filter((t) => t.feed.startsWith("CRYPTO:")).length;
  const name = !pairs ? "Indices" : !index ? "Currencies and coins" : coins ? "Indices, currencies and coins" : "Indices and currency";
  return [{ name, tiles: first }, { name: p.money === "USD" ? "Commodities, in dollars" : "Commodities, in India", tiles: goods }].filter((g) => g.tiles.length);
}
/** One tile a place up or down among the tiles it is drawn with: the indices and the goods are two rows, and each keeps its own order. */
export function moveTile(p: TilePrefs, id: string, by: -1 | 1): TilePrefs {
  const kin = tileRows(p).find((g) => g.tiles.some((t) => t.id === id))!.tiles.map((t) => t.id), next = kin[kin.indexOf(id) + by];
  if (!next) return p;
  return { ...p, ids: p.ids.map((x) => (x === id ? next : x === next ? id : x)) };
}

/** What a level changed by over a day, a week or a month: against the last close before it, or the last one at least that many days back. Null when none is held. */
export function changeOver(rows: readonly { d: string; c: number }[], over: Over): number | null {
  const last = rows[rows.length - 1];
  if (!last) return null;
  const from = over === "day" ? rows[rows.length - 2] : (() => {
    const t = new Date(`${last.d}T12:00:00Z`);
    if (over === "week") t.setUTCDate(t.getUTCDate() - 7); else t.setUTCMonth(t.getUTCMonth() - 1);
    const day = t.toISOString().slice(0, 10);
    return [...rows].reverse().find((r) => r.d <= day);
  })();
  return from?.c ? (last.c / from.c - 1) * 100 : null;
}
