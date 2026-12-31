import { useEffect, useLayoutEffect, useRef, type RefObject } from "react";
import { useLocation, useNavigationType } from "react-router-dom";

/* Back and Forward land where the page was left. The browser's own restore runs before a page's data has come in, when
 * the page is still short, so a long page of tables (the journal, the tax report) came back at the top (R53-003). Each
 * history entry's scroll is kept; on Back or Forward it is put back as soon as the page is tall enough, for a few
 * seconds, unless the reader scrolls first. A new page still starts at the top. */

const KEY = "stratlab.scroll";
const read = (): Record<string, number> => { try { return JSON.parse(sessionStorage.getItem(KEY) || "{}") || {}; } catch { return {}; } };
const write = (m: Record<string, number>) => { try { sessionStorage.setItem(KEY, JSON.stringify(m)); } catch { /* storage off */ } };

/** Release 236: a link to a part of a page (/help#words) lands on it, on every page and for a visitor too: the page is drawn after its address is
 * read, so the browser's own jump found nothing and left the reader at the top. The part is looked for as it is drawn (lib/seekTo). Returns its end. */
export function seekPart(hash: string): () => void {
  let stop: (() => void) | null = null, over = false;
  if (/^#[A-Za-z][\w-]*$/.test(hash)) import("./seekTo").then((m) => { if (!over) stop = m.seekTo(hash.slice(1)); }).catch(() => undefined);
  return () => { over = true; stop?.(); };
}

/** Where to put the page that was left at `y`, or null to go on waiting. `room`: how far it can scroll now, `still`: how long its height has stood, `waited`: since Back was
 * pressed. A page that comes back a little shorter (a list whose box is a line lower) is put at its end, not left at its top (31 Dec 2026: Movers, 44px short, opened at the top). */
export function placeFor(y: number, room: number, still: number, waited: number, more: boolean): number | null {
  if (room >= y - 2) return y;
  if (more) return waited < 30_000 ? null : room;
  return (still >= 600 && y - room <= 240) || waited >= 4000 ? room : null;
}

const HANDS = ["wheel", "touchstart", "pointerdown", "keydown"];
const places = new Map<string, number>();
const spot = (name: string) => `${(window.history.state as { idx?: number } | null)?.idx ?? ""} ${window.location.pathname} ${name}`;

/** A table that scrolls inside its own box (lib/scrollRows) comes back at the row it was left at on Back or Forward, as its page does: the page came back to the
 * same place and the list in it stood at its first row again (31 Dec 2026: Heatmap, Movers and the trend scan). A new visit starts at the first row. */
export function useBoxPlace(ref: RefObject<HTMLElement | null>, name: string) {
  const nav = useNavigationType(), came = useRef(nav === "POP");
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const at = spot(name), y = came.current ? places.get(at) ?? 0 : 0;
    if (!came.current) places.delete(at);
    let over = !y;
    const hands = () => { over = true; }, keep = () => { if (over && spot(name) === at) places.set(at, el.scrollTop); };
    el.addEventListener("scroll", keep, { passive: true });
    for (const ev of HANDS) window.addEventListener(ev, hands, { passive: true, capture: true });
    const started = Date.now();
    let there = 0;
    const tick = () => {                        // its rows come after it: put back as soon as they are drawn that far down, and held while they settle, as the page is
      if (over || !el.isConnected) return;
      if (el.scrollHeight - el.clientHeight >= y - 2) { if (Math.abs(el.scrollTop - y) > 1) el.scrollTop = y; there ||= Date.now(); }
      if (there ? Date.now() - there < 600 : Date.now() - started < 6000) window.setTimeout(tick, 60); else over = true;
    };
    tick();
    return () => { over = true; el.removeEventListener("scroll", keep); for (const ev of HANDS) window.removeEventListener(ev, hands, { capture: true }); };
  }, [ref, name]);
}

export function useScrollMemory() {
  const loc = useLocation();
  const nav = useNavigationType();
  const lastPath = useRef(loc.pathname);
  useLayoutEffect(() => {
    try { if ("scrollRestoration" in history) history.scrollRestoration = "manual"; } catch { /* old browser */ }
  }, []);
  // keep this entry's scroll as the reader moves. A layout effect, so the listener is gone in the same commit as the
  // page it watched: the next page, shorter at first, makes the browser clamp the scroll, and that is not this entry's
  useLayoutEffect(() => {
    // a filter or a sort gives the same page a new entry: it starts where the reader is, or a row opened without another scroll came back to the top
    let t = 0, y = nav !== "POP" && lastPath.current === loc.pathname ? window.scrollY : -1;
    const keep = () => { if (y < 0) return; const m = read(); m[loc.key] = y; write(m); };
    // y is taken as it happens, so a click soon after scrolling still keeps where the page was
    const save = () => { y = window.scrollY; window.clearTimeout(t); t = window.setTimeout(keep, 120); };
    window.addEventListener("scroll", save, { passive: true });
    return () => { window.clearTimeout(t); window.removeEventListener("scroll", save); keep(); };
  }, [loc.key]);      // eslint-disable-line react-hooks/exhaustive-deps
  // put it back on Back or Forward, once the page has grown to it
  useEffect(() => {
    // a new page opens at its top; a tab or filter kept in the address (same page) stays where it is
    const moved = lastPath.current !== loc.pathname;
    lastPath.current = loc.pathname;
    if (nav !== "POP") { if (loc.hash) return seekPart(loc.hash); if (moved) window.scrollTo(0, 0); return; }
    const y = read()[loc.key];
    if (!y) return seekPart(loc.hash);
    let stopped = false;
    const stop = () => { stopped = true; };
    for (const ev of HANDS) window.addEventListener(ev, stop, { passive: true, capture: true });
    const started = Date.now();
    let at: number | null = null, tall = -1, since = started;
    const tick = () => {
      if (stopped) return;
      const high = document.documentElement.scrollHeight, now = Date.now();
      if (high !== tall) { tall = high; since = now; }
      // F5 (Release 225): a long page drawn in pieces says so (components/theme/usePieces): its place is waited for while they come
      const to = placeFor(y, high - window.innerHeight, now - since, now - started, !!document.querySelector("[data-pieces-left]"));
      if (to == null) { window.setTimeout(tick, 100); return; }
      if (Math.abs(window.scrollY - to) > 1) window.scrollTo(0, to);
      // what stands above it may still grow a little, and the browser then slides the page along with it: the place is held for half
      // a second, or the reader moves (All features on a phone came back 30px too low, 30 Dec 2026)
      at ??= Date.now();
      if (Date.now() - at < 500) requestAnimationFrame(tick);
    };
    tick();
    return () => { stopped = true; for (const ev of HANDS) window.removeEventListener(ev, stop, { capture: true }); };
  }, [loc.key, nav, loc.hash]);
}
