/** The one rule for a menu or list opened under its button: near the right edge it moves left by what would run off the screen, 12px kept clear. */
export function keepInView(el: HTMLElement | null): void {
  if (!el) return;
  const over = el.getBoundingClientRect().right - (document.documentElement.clientWidth - 12);
  if (over > 0) el.style.left = `${-Math.ceil(over)}px`;
}

/** A box that opens leftwards from its button's right end: a wide one (a form) moves right by what would lie over the side bar. */
export function keepOnPage(el: HTMLElement | null): void {
  if (!el) return;
  el.style.right = "";
  const under = (el.closest("main")?.getBoundingClientRect().left ?? 0) + 12 - el.getBoundingClientRect().left;
  if (under > 0) el.style.right = `${Math.floor(parseFloat(getComputedStyle(el).right) - under)}px`;
}
