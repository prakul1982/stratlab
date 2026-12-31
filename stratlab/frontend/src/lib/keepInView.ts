/** The one rule for a menu or list opened under its button: near the right edge it moves left by what would run off the screen, 12px kept clear. */
export function keepInView(el: HTMLElement | null): void {
  if (!el) return;
  const over = el.getBoundingClientRect().right - (document.documentElement.clientWidth - 12);
  if (over > 0) el.style.left = `${-Math.ceil(over)}px`;
}

/** How far the page scrolls so a box opened under its button is seen whole: down by what lies under the screen's foot (`floor`: the phone's bar
 * covers its last 60px), never so far that the button (`top`) leaves the screen. 0 when it is all there. */
export function scrollFor(box: { bottom: number }, top: number, floor: number): number {
  const over = box.bottom + 8 - floor;
  return over > 0 ? Math.max(0, Math.min(over, top - 8)) : 0;
}

/** Scrolls the page by that when a popover opens (lane T: on a phone the last lines of a menu opened low down lay under the bar, 31 Dec 2026). */
export function showWhole(panel: HTMLElement, button: HTMLElement | null): void {
  const bar = document.querySelector<HTMLElement>(".phone-bar"), b = bar && getComputedStyle(bar).display !== "none" ? bar.getBoundingClientRect().top : window.innerHeight;
  const by = scrollFor(panel.getBoundingClientRect(), (button ?? panel).getBoundingClientRect().top, Math.min(b, window.innerHeight));
  if (by > 0) window.scrollBy({ top: Math.ceil(by), behavior: "instant" as ScrollBehavior });
}

/** A box that opens leftwards from its button's right end: a wide one (a form) moves right by what would lie over the side bar. */
export function keepOnPage(el: HTMLElement | null): void {
  if (!el) return;
  el.style.right = "";
  const under = (el.closest("main")?.getBoundingClientRect().left ?? 0) + 12 - el.getBoundingClientRect().left;
  if (under > 0) el.style.right = `${Math.floor(parseFloat(getComputedStyle(el).right) - under)}px`;
}
