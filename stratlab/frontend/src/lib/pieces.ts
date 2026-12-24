/* A long page drawn in pieces (F5, F6: a theme's 25 sections drawn in one go held a phone for 7 to 10 s). The words of it, with no imports, so the
 * unit tests run it as it is; components/theme/usePieces.tsx is the part on the page. */

/** The parts drawn with the page itself; the rest follow a few at a time, when the browser is free. */
export const FIRST_PIECES = 2;
/** A table of more rows than this is drawn in lots too, so many at a time. */
export const LONG_TABLE = 40;
export const ROWS_AT_ONCE = 100;

/** Which parts to draw next, `n` of them: from the one the reader asked for (a contents link, a deep link) downward, so nothing above what they
 *  read is added while more is to come below it; else from the top. `order` is the order the parts are shown in. */
export function nextPieces(order: string[], drawn: ReadonlySet<string>, n: number, wanted?: string | null): string[] {
  const at = wanted ? order.indexOf(wanted) : -1;
  const left = order.filter((id) => !drawn.has(id));
  if (at < 0) return left.slice(0, n);
  const below = order.slice(at).filter((id) => !drawn.has(id));
  return (below.length ? below : left).slice(0, n);
}

/** How many to draw at once, from how long the last ones took: one at a time on a slow phone, more on a quick computer. */
export function pieceCount(last: number, tookMs: number): number {
  if (tookMs > 60) return Math.max(1, Math.floor(last / 2));
  return tookMs < 30 ? Math.min(6, last * 2) : last;
}

/** The line beside the bar while parts are still to come. */
export const piecesLine = (left: number) => left === 0 ? "Loading the rest of the page: its last tables" : `Loading the rest of the page: ${left} more section${left === 1 ? "" : "s"}`;

/** The order the parts are shown in: the page's own, or the reader's kept one (lib/sections `orders`: the place of each part). */
export function shownOrder(ids: string[], places: number[] | null): string[] {
  return places ? ids.map((id, i) => ({ id, at: places[i] })).sort((a, b) => a.at - b.at).map((x) => x.id) : ids;
}
