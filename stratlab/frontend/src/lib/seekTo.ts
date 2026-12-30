/** rel219: bring the part of a page a link names (#filings) under the top bar once it is drawn: the parts load after the page does, so it is looked
 * for until it is there (6 s at most, longer while the page still says parts are to come) and kept in place while the ones above it settle. A part
 * not drawn yet (components/theme/usePieces) is asked for. A scroll or a press by the reader ends it. Returns its end. */
export function seekTo(id: string, forMs = 6000): () => void {
  let start = Date.now();
  let timer = 0, asked = false;
  const first = start;
  const stop = () => { window.clearInterval(timer); for (const e of ["wheel", "touchstart", "keydown", "pointerdown"]) window.removeEventListener(e, stop); };
  for (const e of ["wheel", "touchstart", "keydown", "pointerdown"]) window.addEventListener(e, stop, { passive: true });
  let at = "";                     // where it stands and how long the page is: a page still short when it was looked for left the part low on the screen
  const look = () => {
    const el = document.getElementById(id);
    if (el?.hasAttribute("data-pending") && !asked) { asked = true; el.dispatchEvent(new Event("k-section-open")); }
    if (el && el.getClientRects().length) {
      const y = `${Math.round(el.getBoundingClientRect().top + window.scrollY)} ${document.documentElement.scrollHeight}`;
      if (y !== at) { at = y; el.scrollIntoView({ block: "start" }); }
    }
    if (document.querySelector("[data-pieces-left]") && Date.now() - first < 60_000) start = Date.now();
    if (Date.now() - start > forMs) stop();
  };
  timer = window.setInterval(look, 250);
  return stop;
}
