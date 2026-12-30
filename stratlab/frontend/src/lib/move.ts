/* All movement on the site (the owner's approval, 29 Dec): one set of lengths and one curve. Something moves only because the reader pressed it, or draws once when
 * it opens; nothing loops and no figure counts up. A reader who turned movement off on their device sees the end state at once. */
import { prefersReducedMotion } from "./motion";

export const EASE = "cubic-bezier(.2,.7,.2,1)";
export const MS = { open: 260, shut: 200, swap: 240, cross: 200, hold: 300 } as const;
/** How far new contents slide in from the side they stand on. */
export const SLIDE = 14;

const can = (el: Element | null | undefined): el is HTMLElement => !!el && typeof (el as HTMLElement).animate === "function" && !prefersReducedMotion();

/** Keeps what was pressed where it was on the screen while the page above it grows or shrinks. */
export function hold(el: HTMLElement | null, ms: number = MS.hold) {
  if (!el || typeof requestAnimationFrame === "undefined") return;
  const y = el.getBoundingClientRect().top, end = performance.now() + (prefersReducedMotion() ? 0 : ms);
  const step = () => {
    if (!el.isConnected) return;
    const d = el.getBoundingClientRect().top - y;
    if (Math.abs(d) > .5) window.scrollBy({ top: d, behavior: "instant" as ScrollBehavior });
    if (performance.now() < end) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}
/** A panel opens to its own height. */
export function open(el: HTMLElement | null) {
  if (can(el)) el.animate([{ height: 0, opacity: 0, overflow: "hidden" }, { height: `${el.offsetHeight}px`, opacity: 1, overflow: "hidden" }], { duration: MS.open, easing: EASE });
}
/** A panel closes; `done` once it has. */
export function shut(el: HTMLElement | null, done: () => void) {
  if (!can(el)) { done(); return; }
  const a = el.animate([{ height: `${el.offsetHeight}px`, opacity: 1, overflow: "hidden" }, { height: 0, opacity: 0, overflow: "hidden" }], { duration: MS.shut, easing: EASE, fill: "forwards" });
  a.onfinish = done; a.oncancel = done;
}
/** Other contents in the same place: the box's height follows from `from`, the contents slide in from the side they come from (1 the right, -1 the left). */
export function swap(box: HTMLElement | null, pane: HTMLElement | null, from: number, dir: 1 | -1) {
  if (!can(box)) return;
  const to = box.offsetHeight;
  if (from && Math.abs(to - from) > 1) box.animate([{ height: `${from}px`, overflow: "hidden" }, { height: `${to}px`, overflow: "hidden" }], { duration: MS.swap, easing: EASE });
  if (can(pane)) pane.animate([{ opacity: 0, transform: `translateX(${SLIDE * dir}px)` }, { opacity: 1, transform: "none" }], { duration: MS.cross, easing: EASE });
}
