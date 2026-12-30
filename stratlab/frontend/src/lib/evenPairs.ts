import { useEffect, useLayoutEffect, useRef } from "react";

/** Two parts side by side are a pair only while they are about as tall as each other: past 60px and a fifth of the row, the short one leaves a hole under it. */
export const paired = (a: number, b: number): boolean => { const tall = Math.max(a, b), gap = Math.abs(a - b); return gap <= 60 || gap <= tall / 5; };

const inside = (card: HTMLElement) => [...card.children].reduce((h, x) => h + (x as HTMLElement).offsetHeight, 0);

/** The pairs of one page, looked at again whenever a part's size or the parts themselves change. */
function keepEven(roots: HTMLElement[]): () => void {
  const fit = () => {
    const at = window.scrollY;
    for (const root of roots) {
      if (root.matches(".even-pair")) { delete root.dataset.alone; const [a, b] = root.children as unknown as HTMLElement[]; if (a && b && a.offsetTop === b.offsetTop && !paired(inside(a), inside(b))) root.dataset.alone = ""; continue; }
      const cards = [...root.children].filter((x): x is HTMLElement => x instanceof HTMLElement && ["main", "side"].includes(x.dataset.at ?? ""));
      for (const c of cards) { delete c.dataset.alone; delete c.dataset.even; }
      const pairs = cards.flatMap((c, i) => { const next = cards[i + 1]; return next && c.nextElementSibling === next && c.dataset.at !== next.dataset.at && c.offsetTop === next.offsetTop ? [[c, next]] : []; });
      // measured before either is stretched; a pair is then one height, the shorter one's rows sharing what is left (behind.css)
      const even = pairs.map(([a, b]) => paired(inside(a), inside(b)));
      pairs.forEach((p, i) => p.forEach((c) => { c.dataset[even[i] ? "even" : "alone"] = ""; }));
    }
    if (window.scrollY !== at) window.scrollTo({ top: at, behavior: "instant" });
  };
  const sizes = new ResizeObserver(fit);
  const watch = () => { sizes.disconnect(); for (const root of roots) { sizes.observe(root); for (const b of root.querySelectorAll(":scope > :is(.behind-card, .k-card) > *")) sizes.observe(b); } fit(); };
  const parts = new MutationObserver(watch);
  watch(); for (const root of roots) parts.observe(root, { childList: true });
  return () => { sizes.disconnect(); parts.disconnect(); };
}

/** Every pair of cards under a page's picture (viz/Behind.tsx, `open: "main"` beside `"side"`), or two cards in an `even-pair` box: the two stand side by side while their heights are alike, and each takes the
 * whole row when one is much the shorter (two lines on funds beside a year of falls). What a part holds is the reader's own, so it is measured, not guessed. */
const held = new WeakMap<HTMLElement, object>();   // a box is watched by one caller only: the page and the part inside it may both ask
export function useEvenPairs(): void {
  const on = useRef<{ roots: HTMLElement[]; stop: () => void }>({ roots: [], stop: () => undefined });
  useLayoutEffect(() => {
    const roots = [...document.querySelectorAll<HTMLElement>(".behind, .even-pair")].filter((r) => (held.get(r) ?? on) === on);
    if (typeof ResizeObserver === "undefined" || (roots.length === on.current.roots.length && roots.every((r, i) => r === on.current.roots[i]))) return;
    on.current.stop(); for (const r of on.current.roots) held.delete(r);
    for (const r of roots) held.set(r, on);
    on.current = { roots, stop: keepEven(roots) };
  });
  useEffect(() => () => { on.current.stop(); for (const r of on.current.roots) held.delete(r); on.current = { roots: [], stop: () => undefined }; }, []);
}
