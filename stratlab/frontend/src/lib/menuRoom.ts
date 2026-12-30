import type { NavGroup } from "./nav";

/** The menu's row heights (components/side.css), for working out which sections fit: a heading with its line, a page under it, a section's foot,
 * a notebook, and what stands above and below the list (the home and Calendar boxes, the margins and the box's own edges). */
export const HEAD = 49, PAGE = 32, FOOT = 8, NOTEBOOK = 30, AROUND = 44 + 8 + 9 + 12 + 2;

/** The sections of a space that show their pages without being asked: the one the person is in first, then in the menu's order while the
 * whole menu still fits `room` px without scrolling. A section the person opened or folded (`chosen`) is as they left it. */
export function groupsWithRoom(groups: NavGroup[], room: number, chosen: Record<string, boolean>, current: string | null, notebooks = 0): Set<string> {
  const tall = (g: NavGroup) => g.pages.length * PAGE + FOOT + (g.id === "strategies" ? notebooks * NOTEBOOK : 0);
  const many = groups.filter((g) => g.pages.length > 1), always = many.filter((g) => chosen[g.id] ?? g.id === current);
  let left = room - AROUND - groups.length * HEAD - always.reduce((t, g) => t + tall(g), 0);
  const out = new Set(always.map((g) => g.id));
  for (const g of many) if (!out.has(g.id) && chosen[g.id] === undefined && tall(g) <= left) { out.add(g.id); left -= tall(g); }
  return out;
}

/** What is open in a space that shows one section at a time (Invest): of the sections saved as open, only the one the person is in, else the
 * first in the menu's order. An older menu let several stay open, and they were remembered. */
export function firstOpenOnly(groups: NavGroup[], chosen: Record<string, boolean>, current: string | null): Record<string, boolean> {
  const open = groups.filter((g) => chosen[g.id]).map((g) => g.id);
  if (open.length < 2) return chosen;
  const stays = current && open.includes(current) ? current : open[0];
  return { ...chosen, ...Object.fromEntries(open.map((id) => [id, id === stays])) };
}
