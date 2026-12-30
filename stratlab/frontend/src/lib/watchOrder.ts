/* The order of the Invest home's watched companies: as watched, by name, or by a figure with the ones that have none last. */
export const WATCH_ORDERS = [{ value: "listed", label: "As you added them" }, { value: "up", label: "Rose most first" }, { value: "down", label: "Fell most first" }, { value: "price", label: "Highest price first" }, { value: "name", label: "Name" }] as const;
export type WatchOrder = (typeof WATCH_ORDERS)[number]["value"];
export function watchOrder(symbols: string[], by: WatchOrder, of: { name: (s: string) => string; price: (s: string) => number | null; move: (s: string) => number | null }): string[] {
  if (by === "listed") return symbols;
  if (by === "name") return [...symbols].sort((a, b) => of.name(a).localeCompare(of.name(b)));
  const get = by === "price" ? of.price : of.move, sign = by === "down" ? 1 : -1;
  return [...symbols].sort((a, b) => { const x = get(a), y = get(b); return x == null || y == null ? Number(x == null) - Number(y == null) : sign * (x - y); });
}
