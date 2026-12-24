/* The section bar's own sums (kit/PageNav.tsx), with no imports, so the unit tests run them as they are. */

export type NavItem = { id: string; label: string; group?: string };
/** One place on the bar: a group with several sections opens a menu of them, anything else is a plain link. */
export type NavTab = { key: string; label: string; items: NavItem[] };

/** The bar's tabs, in the order given. Two or more groups: a tab a group, in the order each first appears. Fewer: a tab a section. */
export function navTabs(items: NavItem[]): NavTab[] {
  const names = [...new Set(items.map((x) => x.group ?? ""))].filter(Boolean);
  if (names.length < 2) return items.map((x) => ({ key: x.id, label: x.label, items: [x] }));
  return names.map((g) => ({ key: `g:${g}`, label: g, items: items.filter((x) => x.group === g) }));
}

/** The section being read: the lowest one whose top has passed `line` (a little under the bar). Before the first, the first; at the very end
 *  of the page the last one, which is often too short to reach the line. `top` is null for a section that isn't drawn. */
export function sectionAt(tops: { id: string; top: number | null }[], line: number, atEnd = false): string | null {
  const on = tops.filter((x): x is { id: string; top: number } => x.top != null).sort((a, b) => a.top - b.top);
  if (!on.length) return null;
  if (atEnd) return on[on.length - 1].id;
  return (on.filter((x) => x.top <= line).pop() ?? on[0]).id;
}

/** How many tabs stand on one line `room` wide; when not all do, the rest go behind "More", which takes `more` of it. */
export function tabsThatFit(widths: number[], room: number, more: number): number {
  const sum = (n: number) => widths.slice(0, n).reduce((a, b) => a + b, 0);
  if (sum(widths.length) <= room) return widths.length;
  let n = widths.length - 1;
  while (n > 0 && sum(n) + more > room) n--;
  return n;
}
