import { useLayoutEffect, useRef, type RefObject } from "react";

/** The column count for `n` equal tiles when `fit` columns would fit, so the last line never holds one tile alone (3 + 1, 4 + 1, 5 + 1):
 * the fullest even split when there is one (6 tiles in 5 columns become 3 + 3), else the widest count that leaves two or more on the
 * last line (5 in 4 become 3 + 2). `fit` itself when it already leaves none alone. (UI-FIX-1, R9) */
export function fillCols(n: number, fit: number): number {
  // a short last line (8 tiles in 5 columns: 5 + 3) is an even split when one is not much narrower than what fit: 4 + 4 (VR1-111)
  if (n > fit && fit >= 4 && n % fit >= 2) { for (let c = fit - 1; c >= Math.ceil(fit * 0.75); c--) if (n % c === 0) return c; }
  if (n < 2 || fit < 2 || n <= fit || n % fit !== 1) return fit;
  const tries: number[] = [];
  for (let c = Math.min(fit, n) - 1; c >= 2; c--) if (n % c !== 1) tries.push(c);
  if (!tries.length) return fit;
  // an even split is only worth taking when it is not much narrower than what fit
  return tries.find((c) => n % c === 0 && c >= fit * 0.6) ?? tries[0];
}

/** Figures under one another in `cols` columns whose last line is short (5 in 3) share that line evenly, so no empty place ends the row: how many thin columns the
 * grid takes, and how many of them a tile of a full line and of the last line spans. Null when every line is full or one tile is alone (fillCols and the seven below see to that). (31 Dec 2026: the option Summary's five figures) */
export function evenLast(n: number, cols: number): { tracks: number; full: number; last: number; left: number } | null {
  const left = n % cols;
  if (cols < 3 || n <= cols || left < 2) return null;
  const gcd = (a: number, b: number): number => (b ? gcd(b, a % b) : a), tracks = (cols * left) / gcd(cols, left);
  return { tracks, full: tracks / cols, last: tracks / left, left };
}

/** A grid of equal tiles (stats, fields, cards) that fills its row count: when the browser's own auto-fit leaves the last tile alone on
 * its line, the grid takes the column count `fillCols` picks. Re-checked when the grid's width or its items change. Put the returned ref
 * on the grid. `fill` is for grids of cards: fewer cards than fit take the whole row between them. A grid with a tile two columns wide is left as the page drew it; whole-row items do not count.
 * `even`: a short last line is shared by the tiles on it (a row of figures). */
export function useNoOrphan<T extends HTMLElement>(fill = false, even = false): RefObject<T | null> {
  const ref = useRef<T>(null);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    let width = -1;
    const fix = () => {
      el.style.removeProperty("grid-template-columns");
      for (const c of Array.from(el.children) as HTMLElement[]) if (c.dataset.noOrphan) { c.style.removeProperty("grid-column"); delete c.dataset.noOrphan; }
      const tracks = getComputedStyle(el).gridTemplateColumns;
      if (!tracks || tracks === "none") return;
      const fit = tracks.split(" ").filter(Boolean).length;
      const own = Array.from(el.children).filter((c) => getComputedStyle(c).display !== "none");
      const col = (c: Element) => { const s = getComputedStyle(c); return `${s.gridColumnStart}|${s.gridColumnEnd}`; };
      if (own.some((c) => /span/.test(col(c)))) return;                               // a tile two columns wide: leave the grid as drawn
      const kids = own.filter((c) => col(c) !== "1|-1");                              // a whole-row item (the buttons under a form) is no tile
      // `fill`: two or more cards in a row that has room for more share the row, so a two-card page does not leave its right third empty (VR3-001)
      const c = fill && kids.length >= 2 && kids.length < fit ? kids.length : fillCols(kids.length, fit);
      const last = even ? evenLast(kids.length, c) : null;
      if (last) {
        el.style.gridTemplateColumns = `repeat(${last.tracks}, minmax(0, 1fr))`;
        kids.forEach((k, i) => { const h = k as HTMLElement; h.dataset.noOrphan = "1"; h.style.gridColumn = `span ${i >= kids.length - last.left ? last.last : last.full}`; });
      } else if (c !== fit) el.style.gridTemplateColumns = `repeat(${c}, minmax(0, 1fr))`;
      // 7 (or 13) tiles three wide have no column count that leaves two on the last line: the last four take two lines of two,
      // each one and a half columns wide (3 + 2 + 2), on a grid of six half columns (Release 43: the Calendar's seven cards)
      else if (fit === 3 && kids.length > 4 && kids.length % 3 === 1) {
        el.style.gridTemplateColumns = "repeat(6, minmax(0, 1fr))";
        kids.forEach((k, i) => { const h = k as HTMLElement; h.dataset.noOrphan = "1"; h.style.gridColumn = `span ${i >= kids.length - 4 ? 3 : 2}`; });
      }
    };
    const ro = new ResizeObserver(() => { const w = el.clientWidth; if (w !== width) { width = w; fix(); } });
    const mo = new MutationObserver(fix);
    ro.observe(el);
    mo.observe(el, { childList: true });
    fix();
    return () => { ro.disconnect(); mo.disconnect(); };
  }, []);
  return ref;
}
