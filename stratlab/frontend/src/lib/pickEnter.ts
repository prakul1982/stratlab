/** What Enter takes in a stock box when no suggestion is marked: the row whose symbol (or BSE code) is exactly what was typed, else the
 * first match. Before (lane T, 31 Dec 2026) a name typed in full, "hdfc bank", did nothing at all on Enter, and "apple" opened a page
 * for a ticker APPLE that isn't listed. Nothing matches: undefined, and the box treats the text as a symbol. */
export function enterTakes<T extends { id: string; symbol: string }>(rows: T[], typed: string): T | undefined {
  const want = typed.trim().toUpperCase();
  return rows.find((r) => r.symbol.toUpperCase() === want || r.id.toUpperCase() === want) ?? rows[0];
}
