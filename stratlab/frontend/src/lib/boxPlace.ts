import { useEffect, useRef, type RefObject } from "react";
import { useNavigationType } from "react-router-dom";

// (apart from lib/scrollMemory, which a visitor's first page reads: the landing page has no table that scrolls in its box)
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
