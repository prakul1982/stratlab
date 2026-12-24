import { createContext, startTransition, useCallback, useContext, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { useLocation } from "react-router-dom";
import { Card, Working } from "../kit";
import { useSectionOrder } from "../kit/Section";
import { FIRST_PIECES, LONG_TABLE, ROWS_AT_ONCE, nextPieces, pieceCount, piecesLine, shownOrder } from "../../lib/pieces";
import { orders } from "../../lib/sections";
import { seekTo } from "../../lib/seekTo";
import { whenFree } from "../../lib/whenFree";

/* A long page (a theme, a company's full analysis, a comparison) drawn in pieces: its first sections with the page, the rest a few at a time
 * while the browser is free, so a phone can be scrolled and tapped meanwhile. All of them are drawn within seconds, whether or not the reader
 * goes there: find-in-page reaches every one. Until then the page ends in the one loading bar (the owner, 24 Dec: never a half-empty page
 * without it), and an unseen mark stands there for each section still to come, under its own id: a contents link or an address that names it
 * finds the mark, which has that section drawn next. Printing draws everything first. */

/** What a section's own long table (blocks/TableBlock) hears from the page and tells it: `all`: draw every row now (printing); `hold`: more rows are
 *  to come, so the bar stays, until the returned call. */
export const PiecesCtx = createContext<{ all: boolean; hold: () => () => void }>({ all: false, hold: () => () => undefined });

/** A long table's rows, a lot at a time: the first LONG_TABLE with their section, the rest while the browser is free (a theme's appendix has
 *  some 800, which alone held a phone for 8 s). */
export function useRowPieces<R>(rows: R[]): R[] {
  const { all, hold } = useContext(PiecesCtx);
  const [n, setN] = useState(LONG_TABLE);
  const more = !all && rows.length > n + LONG_TABLE / 2;
  useLayoutEffect(() => (more ? hold() : undefined), [more, hold]);
  useEffect(() => (more ? whenFree(() => startTransition(() => setN(n + ROWS_AT_ONCE))) : undefined), [more, n]);
  return useMemo(() => (more ? rows.slice(0, n) : rows), [rows, more, n]);
}

/** Does the browser itself keep what is read in place when something is added above it (Safari does not)? */
const anchors = () => typeof CSS !== "undefined" && !!CSS.supports?.("overflow-anchor", "auto");

/** `ids`: the sections, in the page's order. `later`: the ids of what the page itself draws under them once they are all in. */
export function usePieces(ids: string[], { later, onWhole }: { later?: string[]; onWhole?: (whole: boolean) => void } = {}) {
  const sig = ids.join("\n");
  const kept = useSectionOrder();
  const order = useMemo(() => shownOrder(ids, orders(ids, kept)), [sig, kept?.join("\n")]);    // eslint-disable-line react-hooks/exhaustive-deps
  const hash = useLocation().hash.slice(1);
  const [drawn, setDrawn] = useState<ReadonlySet<string>>(() => new Set(order.slice(0, FIRST_PIECES)));
  const wanted = useRef<string | null>(ids.includes(hash) ? hash : null);
  const pace = useRef({ n: 1, at: 0 });
  const held = useRef<{ el: Element; y: number } | null>(null);
  const left = order.filter((id) => !drawn.has(id));
  const [holds, setHolds] = useState(0);
  const [all, setAll] = useState(false);
  const rowsHeld = useRef(0);                  // counted as they are taken, before the page is told it is whole
  const hold = useCallback(() => {
    rowsHeld.current++; setHolds((n) => n + 1);
    return () => { rowsHeld.current--; setHolds((n) => n - 1); };
  }, []);
  const ctx = useMemo(() => ({ all, hold }), [all, hold]);
  const done = left.length === 0, whole = done && holds === 0;

  const more = useCallback((next: string[]) => {
    if (!anchors()) {
      const el = Array.from(document.querySelectorAll(".te-page > .k-card")).find((x) => x.getBoundingClientRect().bottom > 0);
      held.current = el ? { el, y: el.getBoundingClientRect().top + window.scrollY } : null;
    }
    setDrawn((d) => new Set([...d, ...next]));
  }, []);

  // what is being read stays where it is when a section comes in above it
  useLayoutEffect(() => {
    const h = held.current;
    held.current = null;
    if (!h || !h.el.isConnected) return;
    const by = h.el.getBoundingClientRect().top + window.scrollY - h.y;
    if (Math.abs(by) > 1) window.scrollBy({ top: by, behavior: "auto" });
  }, [drawn]);

  // one lot after another, each its own short piece of work
  useEffect(() => {
    if (done) return;
    if (pace.current.at) pace.current.n = pieceCount(pace.current.n, performance.now() - pace.current.at);
    return whenFree(() => {
      pace.current.at = performance.now();
      const next = nextPieces(order, drawn, pace.current.n, wanted.current);
      startTransition(() => more(next));
    });
  }, [drawn, done, order, more]);

  useLayoutEffect(() => { onWhole?.(whole && rowsHeld.current === 0); }, [whole]);    // eslint-disable-line react-hooks/exhaustive-deps

  // printing, or saving as a PDF: the whole page, now
  useEffect(() => {
    if (whole) return;
    const now = () => flushSync(() => { setAll(true); setDrawn(new Set(order)); });
    window.addEventListener("beforeprint", now);
    return () => window.removeEventListener("beforeprint", now);
  }, [whole, order]);

  /** A link to a section not drawn yet: it comes next, at once, and takes the focus the link gave its mark. */
  const want = useCallback((id: string) => {
    wanted.current = id;
    if (!order.includes(id)) return;
    const focused = document.activeElement?.id === id;
    more([id]);
    if (focused) window.requestAnimationFrame(() => {
      const el = document.getElementById(id);
      if (!el || el === document.activeElement || (document.activeElement && document.activeElement !== document.body)) return;
      el.setAttribute("tabindex", "-1");
      el.focus({ preventScroll: true });
    });
  }, [order, more]);

  // an address that names a section (…#te-peers) opens there
  const named = ids.includes(hash) || !!later?.includes(hash);
  useEffect(() => { if (named) return seekTo(hash); }, [named, hash]);

  const rest = whole ? null : (
    <div data-pieces-left={left.length} data-testid="pieces-left">
      {[...left, ...(later ?? [])].map((id) => <Mark key={id} id={id} want={want} />)}
      <Card><Working label={piecesLine(left.length)} /></Card>
    </div>
  );
  return { drawn, whole, rest, ctx };
}

/** Where a section still to be drawn will be: unseen, with its id, so a link to it has somewhere to go. */
function Mark({ id, want }: { id: string; want: (id: string) => void }) {
  const el = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const node = el.current;
    const f = () => want(id);
    node?.addEventListener("k-section-open", f);
    return () => node?.removeEventListener("k-section-open", f);
  }, [id, want]);
  return <div ref={el} id={id} data-section={id} data-pending="" />;
}
