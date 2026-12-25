/* Which of a page's closed tables are open (Release 241, the calm rule): in the address first, then as this device kept them. */
export function openIds(address: string | null, kept: string): Set<string> {
  return new Set((address ?? kept).split(",").filter(Boolean));
}
export function toggled(open: ReadonlySet<string>, id: string): string {
  const n = new Set(open);
  if (n.has(id)) n.delete(id); else n.add(id);
  return [...n].join(",");
}
