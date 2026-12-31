/* All movement on the site (the owner's approval, 29 Dec): one set of lengths and one curve. Something moves only because the reader pressed it, or draws once when
 * it opens; nothing loops and no figure counts up. A reader who turned movement off on their device sees the end state at once. */
import { prefersReducedMotion } from "./motion";

export const EASE = "cubic-bezier(.2,.7,.2,1)";
export const MS = { open: 260, shut: 200, swap: 240, cross: 200, hold: 300 } as const;
/** How far new contents slide in from the side they stand on. */
export const SLIDE = 14;

const can = (el: Element | null | undefined): el is HTMLElement => !!el && typeof (el as HTMLElement).animate === "function" && !prefersReducedMotion();

/** The page was scrolled by the reader (or by a link they followed), not by its own growing: what was held has gone with the scroll. Not so when the browser itself kept the
 * place (the page moved, what is held did not) or when a page grown shorter was moved up to its new foot. `gone` how far the held thing is from its place, `by` how far the page has
 * scrolled since we last looked, `atEnd` it stands at its foot. */
export const readerMoved = (gone: number, by: number, atEnd: boolean) => Math.abs(by) > 1 && !(atEnd && by < 0) && Math.sign(gone) === -Math.sign(by) && Math.abs(gone) > Math.abs(by) / 2;

let letGo: (() => void) | null = null;
/** The longest a pressed box is held for something above it that is still loading. */
export const HOLD_MOST = 15_000;
/** Something above `el` is still loading, and may come in another height than its grey lines. */
export const waitsAbove = (el: Node, waits: Iterable<Node>) => { for (const w of waits) if (w.compareDocumentPosition(el) & 4) return true; return false; };      // 4: `el` follows it
/** What stands before `el` on the page: its own earlier neighbours, and those of everything it is in. */
export function allBefore(el: HTMLElement): HTMLElement[] {
  const out: HTMLElement[] = [];
  for (let a: Element | null = el; a && a !== document.body; a = a.parentElement) for (let b = a.previousElementSibling; b; b = b.previousElementSibling) if ("style" in b) out.push(b as HTMLElement);
  return out;
}
/** Keeps what was pressed where it was on the screen while the page above it grows or shrinks: for `ms`, and for as long as something above it is still loading (30 Dec: a box opened
 * while the Trend scan was read moved 222 px down when the companies came). It never holds the reader: it ends the moment they scroll, and at the next press. */
export function hold(el: HTMLElement | null, ms: number = MS.hold) {
  letGo?.();
  if (!el || typeof requestAnimationFrame === "undefined") return;
  const y = el.getBoundingClientRect().top, from = performance.now();
  let end = from + (prefersReducedMotion() ? 0 : ms), on = true, mine = window.scrollY;
  // the browser keeps a place of its own, the first part of the page in view: everything before `el` is left out of that, so what it keeps is `el` too. (Left alone it kept a card
  // above, and its scroll was taken for the reader's.) It is off for one frame, so that it chooses anew. Safari keeps none, and Chrome's can come a frame late: `keep` does it all.
  const root = document.documentElement, was = root.style.overflowAnchor, left = allBefore(el);
  root.style.overflowAnchor = "none"; for (const x of left) x.style.overflowAnchor = "none";
  // a part that comes in while it is held (the companies in place of their grey lines) is a new one, with no such mark: the style sheet leaves it out by where it stands
  el.setAttribute("data-held", "");
  const stop = () => { if (!on) return; on = false; if (letGo === stop) letGo = null; root.style.overflowAnchor = was; for (const x of left) x.style.overflowAnchor = ""; el.removeAttribute("data-held"); ro?.disconnect(); window.removeEventListener("wheel", stop); window.removeEventListener("touchmove", stop); };
  const keep = () => {
    if (!on) return;
    if (!el.isConnected) { stop(); return; }
    const d = el.getBoundingClientRect().top - y, foot = window.scrollY + window.innerHeight >= root.scrollHeight - 1;
    if (readerMoved(d, window.scrollY - mine, foot)) { stop(); return; }
    if (Math.abs(d) > .5) window.scrollBy({ top: d, behavior: "instant" as ScrollBehavior });
    mine = window.scrollY;
  };
  // each frame, and when the page's height changes, which is told before the frame is drawn, so what came in never shows the box in another place first (31 Dec 2026: Chrome's own
  // keeping came a frame late on a slow phone; until then only Safari was told so)
  const ro = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(keep);
  for (const x of [document.body, document.querySelector("main")]) if (x) ro?.observe(x);
  letGo = stop;
  window.addEventListener("wheel", stop, { passive: true }); window.addEventListener("touchmove", stop, { passive: true });
  const step = () => {
    keep();
    if (!on) return;
    root.style.overflowAnchor = was;
    const now = performance.now();
    if (now - from < HOLD_MOST && waitsAbove(el, document.querySelectorAll("main .k-skel"))) end = Math.max(end, now + ms);
    if (now < end) requestAnimationFrame(step); else stop();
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
