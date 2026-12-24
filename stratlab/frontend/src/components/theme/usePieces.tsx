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
  // once whole, whole it stays: newer figures that bring one more section don't take away what stands under them, nor put the bar back (the owner,
  // 7 Nov: "it was vanishing all the data for a sec and then bringing it all back")
  const was = useRef(false);
  const done = was.current || left.length === 0, whole = was.current || (done && holds === 0);
  const has = (id: string) => was.current || drawn.has(id);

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

  // a contents link gives its section the focus; given to the mark, it goes on to the section when that is drawn in the mark's place
  const focus = useRef<string | null>(null);
  const passFocus = useCallback(() => {
    const id = focus.current, el = id ? document.getElementById(id) : null, on = document.activeElement;
    if (!el || el.hasAttribute("data-pending")) return;
    focus.current = null;
    if (on && on !== document.body) return;                 // the reader has gone on to something else
    el.setAttribute("tabindex", "-1");
    el.focus({ preventScroll: true });
  }, []);
  useLayoutEffect(passFocus, [drawn, passFocus]);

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

  useLayoutEffect(() => {
    const now = whole && rowsHeld.current === 0;
    if (now) was.current = true;
    onWhole?.(now);
    if (now && focus.current) window.requestAnimationFrame(passFocus);        // what stands under the sections is drawn by the page itself, after this
  }, [whole]);    // eslint-disable-line react-hooks/exhaustive-deps

  // printing, or saving as a PDF: the whole page, now
  useEffect(() => {
    if (whole) return;
    const now = () => flushSync(() => { setAll(true); setDrawn(new Set(order)); });
    window.addEventListener("beforeprint", now);
    return () => window.removeEventListener("beforeprint", now);
  }, [whole, order]);

  /** A link to a section not drawn yet: it comes next, at once. */
  const want = useCallback((id: string) => {
    wanted.current = id;
    if (order.includes(id)) more([id]);
  }, [order, more]);

  // an address that names a section (…#te-peers) opens there
  const named = ids.includes(hash) || !!later?.includes(hash);
  useEffect(() => { if (named) return seekTo(hash); }, [named, hash]);

  const rest = whole ? null : (
    <div data-pieces-left={left.length} data-testid="pieces-left">
      {[...left, ...(later ?? [])].map((id) => <Mark key={id} id={id} want={want} onFocus={() => { focus.current = id; }} />)}
      <Card><Working label={piecesLine(left.length)} /></Card>
    </div>
  );
  return { has, whole, rest, ctx };
}

/** Where a section still to be drawn will be: unseen, with its id, so a link to it has somewhere to go. */
function Mark({ id, want, onFocus }: { id: string; want: (id: string) => void; onFocus: () => void }) {
  const el = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const node = el.current;
    const f = () => want(id);
    node?.addEventListener("k-section-open", f);
    return () => node?.removeEventListener("k-section-open", f);
  }, [id, want]);
  return <div ref={el} id={id} data-section={id} data-pending="" onFocus={onFocus} />;
}
