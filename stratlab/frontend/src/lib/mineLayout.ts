import { cleanTiles, type TilePrefs } from "./mineTiles";

/* My space's cards, their order and which are shown (kept apart from the data so it can be tested without the app). */

/** In the order a new account sees them (Release 246): your money first, then the markets, your list and dates, your alerts and paper sessions. */
export const CARDS = [
  { id: "pnl", label: "Your holdings" },
  { id: "moved", label: "What moved your money" },
  { id: "markets", label: "Markets" },
  { id: "watch", label: "Your watchlist today" },
  { id: "coming", label: "Coming up" },
  { id: "alerts", label: "Alerts closest to going off" },
  { id: "paper", label: "Paper sessions" },
  { id: "networth", label: "Net worth" },
  { id: "funds", label: "Mutual funds" },
  { id: "saved", label: "Saved searches and reads" },
] as const;
export type CardId = (typeof CARDS)[number]["id"];
/** `wide`: cards the person gave the whole row. `tiles`: the markets they picked for the Markets card (none: the card's own twelve). */
export interface Layout { order: CardId[]; hidden: CardId[]; wide?: CardId[]; tiles?: TilePrefs }
/** Cards that start switched off: a click in Arrange shows them. */
const OFF: CardId[] = ["funds"];
export const DEFAULT_LAYOUT: Layout = { order: CARDS.map((c) => c.id), hidden: OFF, wide: [] };
/** The order before Release 246: one kept as it came (never moved by the person) takes the new one. */
const BEFORE = ["networth", "pnl", "paper", "markets", "coming", "watch", "saved"];

/** A saved layout made safe: unknown cards dropped, cards added since appended (hidden when they start off), no repeats. */
export function cleanLayout(raw: unknown): Layout {
  const ids = CARDS.map((c) => c.id) as string[];
  const r = (raw && typeof raw === "object" ? raw : {}) as Partial<Record<keyof Layout, unknown>>;
  const list = (x: unknown) => (Array.isArray(x) ? [...new Set(x.filter((v): v is CardId => typeof v === "string" && ids.includes(v)))] : []);
  const kept = list(r.order), asItCame = kept.join() === BEFORE.join() || kept.join() === BEFORE.slice(0, 6).join(), order = asItCame ? [] : [...kept];
  for (const id of ids) if (!order.includes(id as CardId)) order.push(id as CardId);
  return { order, hidden: [...new Set([...list(r.hidden), ...OFF.filter((id) => !kept.includes(id))])], wide: list(r.wide), ...(r.tiles ? { tiles: cleanTiles(r.tiles) } : {}) };
}

/** How wide each card would like to be on a wide screen, out of 12 columns. */
const WANT: Record<CardId, number> = { pnl: 6, moved: 6, markets: 12, watch: 6, coming: 6, alerts: 6, paper: 6, networth: 6, funds: 6, saved: 12 };

/** Each shown card's width (of 12) on a wide screen, from its place in the person's order: cards go into rows in that order,
 * and a row a card no longer fits in is closed and its cards widened to fill it. The grid used to fill gaps by itself and
 * moved a card the person had put second below the two after it, leaving a hole in the first row (DI-005). `alone` names cards
 * that always take a row of their own. `short` names the cards with nothing in them yet: one slim box, so it stands beside another
 * slim one or has its row to itself, never beside a full card with blank space under it. */
export function slotSpans(shown: CardId[], alone: CardId[] = [], short: CardId[] = []): Record<string, number> {
  const out: Record<string, number> = {};
  let row: CardId[] = [], used = 0;
  const close = () => {
    if (!row.length) return;
    let left = 12;
    row.forEach((id, n) => {
      const w = n === row.length - 1 ? left : Math.round((WANT[id] * 12) / used);
      out[id] = w;
      left -= w;
    });
    row = []; used = 0;
  };
  for (const id of shown) {
    // a card with nothing to list (an empty watchlist) takes a row of its own, as does one the person made larger, so it never stands beside a long list with blank space under it (VR6-010)
    if (alone.includes(id)) { close(); row = [id]; used = 12; close(); continue; }
    const w = WANT[id] ?? 12;
    if (used + w > 12 || (row.length > 0 && short.includes(row[0]) !== short.includes(id))) close();
    row.push(id); used += w;
  }
  close();
  return out;
}

/** A results day as one line whichever calendar it came from: "AAVAS results · Among your stocks", the purpose only when it
 * adds something ("Financial Results/Other business matters" said "results" twice, DI-009). */
export function resultsLine(symbol: string, purpose: string | null | undefined, when?: string | null): { title: string; detail: string } {
  const extra = String(purpose ?? "").replace(/\b(quarterly |financial |audited |unaudited )?results?\b(\s*(and|&|\/)\s*)?/gi, "").replace(/^[\s/,&-]+|[\s/,&-]+$/g, "").trim();
  return { title: `${symbol} results`, detail: ["Among your stocks", extra || null, when || null].filter(Boolean).join(" · ") };
}
