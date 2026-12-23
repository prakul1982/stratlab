import type { Me } from "./types";

/* follow211: one company's deck for one payment (backend app/deck_pass.py). The price, the days and what is held are the server's. */

export type DeckPassOffer = { price: number; currency: "INR"; days: number };
export type HeldDeck = { region: string; symbol: string; name: string; until: string };

/** The pass this person holds for this company now, if any. */
export const heldDeck = (me: Pick<Me, "deck_passes"> | null | undefined, region: string, symbol: string): HeldDeck | undefined =>
  me?.deck_passes?.find((p) => p.region === region && p.symbol === symbol.toUpperCase());

/** Whether this plan makes company decks at all, or this company's was bought. */
export const companyDeckOpen = (me: Pick<Me, "deck_passes" | "plan_info"> | null | undefined, region: string, symbol: string): boolean =>
  (me?.plan_info?.deck_kinds ?? ["company", "theme"]).includes("company") || !!heldDeck(me, region, symbol);

/** "₹99 once (about $1), GST included": the price as every place says it; without a GSTIN on the invoices, what is shown is all there is to pay. */
export const deckPassPrice = (o: DeckPassOffer, usd: string, gst: boolean): string =>
  `₹${o.price.toLocaleString("en-IN")} once (${usd}), ${gst ? "GST included" : "with nothing added"}`;

export const deckPassLines = (name: string, days: number): string[] => [
  `${name}'s full analysis on its page, for ${days} days`,
  "The same analysis as a PDF and a PowerPoint, to download as often as you like",
  "Its Excel model: statements, ratios as live formulas, valuation and sources",
  `Made again with what ${name} files in those ${days} days`,
];

/** An error that a pass answers: the plan makes no company deck, or its decks or deep dives of the month are used up. */
export const passAnswers = (e: unknown): boolean => {
  const x = e as { status?: number; code?: string } | null;
  return x?.status === 402 && (x.code === "deck_limit" || x.code === "deepdive_limit");
};
