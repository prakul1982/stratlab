/* What stands under a page's picture (the owner, 26 Dec: "the important things are always shown and the non-important things can be interchangeable"): the important
 * parts are cards, always open; the rest share one card of tabs, one at a time; how the figures are made is a link at the foot. */
export type Open = "wide" | "main" | "side";
export interface Placed<R> { row: R; at: Open }
export interface Laid<R> { cards: Placed<R>[]; tabs: R[]; feet: R[] }
/** "How these figures are made" and its like: the page's last word, at its foot. */
export const isFoot = (id: string) => /(^|-)(made|how)$/.test(id);

/** Which rows are cards and which are tabs. A page marks its important rows with `open`; one that marks none has its first row open. Two halves that follow each other
 * stand side by side; a half left alone takes the whole width; a lone row is never a tab of one. */
export function laid<R extends { id: string; open?: Open }>(rows: readonly R[]): Laid<R> {
  const feet = rows.filter((r) => isFoot(r.id)), body = rows.filter((r) => !isFoot(r.id));
  const marked = body.some((r) => r.open);
  const kept = body.filter((r, i) => (marked ? !!r.open : i === 0)), tabs = body.filter((r) => !kept.includes(r));
  const cards = kept.map((row): Placed<R> => ({ row, at: row.open ?? "wide" }));
  for (let i = 0; i < cards.length; i += 1) {
    if (cards[i].at === "wide") continue;
    if (cards[i + 1] && cards[i + 1].at !== "wide" && cards[i + 1].at !== cards[i].at) i += 1; else cards[i] = { ...cards[i], at: "wide" };
  }
  return tabs.length === 1 ? { cards: [...cards, { row: tabs[0], at: "wide" }], tabs: [], feet } : { cards, tabs, feet };
}

/** What the reader opened: in the address first, then as this device kept it. */
export function openIds(address: string | null, kept: string): Set<string> {
  return new Set((address ?? kept).split(",").filter(Boolean));
}
/** The tab that shows: the reader's, else the first. */
export const tabOf = (open: ReadonlySet<string>, tabs: readonly string[]): string | undefined => [...open].find((id) => tabs.includes(id)) ?? tabs[0];
/** `id` picked among `tabs`; what is open elsewhere on the page stays as it was. The first tab is what a page opens on, so it needs no word in the address. */
export function picked(open: ReadonlySet<string>, id: string, tabs: readonly string[]): string {
  const others = [...open].filter((x) => x !== id && !tabs.includes(x));
  return (id === tabs[0] ? others : [id, ...others]).join(",");
}
export function toggled(open: ReadonlySet<string>, id: string): string {
  const n = new Set(open);
  if (n.has(id)) n.delete(id); else n.add(id);
  return [...n].join(",");
}

/** From how many lines a part is a long list: on a phone, where a list runs down the page, the foot's links stand over the first of these. */
export const LONG_LIST = 20;
/** The ids of the first long list among the parts shown and of what follows it. */
export function afterFoot(shown: readonly { id: string; count?: number | null }[]): string[] {
  const at = shown.findIndex((r) => (r.count ?? 0) > LONG_LIST);
  return at < 0 ? [] : shown.slice(at).map((r) => r.id);
}
