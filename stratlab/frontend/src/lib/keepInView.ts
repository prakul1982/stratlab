/** The one rule for a menu or list opened under its button: near the right edge it moves left by what would run off the screen, 12px kept clear. */
export function keepInView(el: HTMLElement | null): void {
  if (!el) return;
  const over = el.getBoundingClientRect().right - (document.documentElement.clientWidth - 12);
  if (over > 0) el.style.left = `${-Math.ceil(over)}px`;
}
