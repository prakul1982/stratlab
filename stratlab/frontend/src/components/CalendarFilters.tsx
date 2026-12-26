/* What the calendars (results, corporate actions, the Calendar) share: the counts each filter comes with, the sizes by name, and which indices are a choice.
 * Their filters are the shared filter row (components/viz FilterBar), a drop-down each. */

export interface Facets {
  sizes: { id: string; label: string; count: number }[]; sectors: { name: string; count: number }[];
  indices: { id: string; name: string; count: number }[]; fo: number | null;
}
export interface CalFilters { size: string[]; sector: string; index: string; fo: boolean; on: string; sort: string }
export const SIZE_NAME: Record<string, string> = { large: "Large", mid: "Mid", small: "Small", micro: "Micro" };

/** The index choices worth offering: those with a company in these days, and the one already picked (LIVE11A-019). */
export const indexChoices = (indices: Facets["indices"], picked: string) => indices.filter((i) => i.count > 0 || i.id === picked);
