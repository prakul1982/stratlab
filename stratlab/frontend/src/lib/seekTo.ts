/** rel219: bring the part of a page a link names (#filings) under the top bar once it is drawn: the parts load after the page does, so it is looked
 * for until it is there (6 s at most) and kept in place while the ones above it settle. A scroll or a press by the reader ends it. Returns its end. */
export function seekTo(id: string, forMs = 6000): () => void {
  const start = Date.now();
  let timer = 0;
  const stop = () => { window.clearInterval(timer); for (const e of ["wheel", "touchstart", "keydown", "pointerdown"]) window.removeEventListener(e, stop); };
  for (const e of ["wheel", "touchstart", "keydown", "pointerdown"]) window.addEventListener(e, stop, { passive: true });
  let at = NaN;
  timer = window.setInterval(() => {
    const el = document.getElementById(id);
    if (el && el.getClientRects().length) {
      const y = el.getBoundingClientRect().top + window.scrollY;
      if (y !== at) { at = y; el.scrollIntoView({ block: "start" }); }
    }
    if (Date.now() - start > forMs) stop();
  }, 250);
  return stop;
}
