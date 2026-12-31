import { Children, createContext, useContext, useLayoutEffect, useRef, type ReactNode } from "react";
import { changeDir, isOneWord, longRupees, minusNode } from "../../lib/format";
import { useNoOrphan } from "../../lib/noOrphan";
import { ReportFigure } from "./ReportFigure";

/* A big figure never breaks inside its digits (LIVE1B-019: "₹6,85,30,\n01,63,68\n0" in a 125px tile). A figure that is one word
 * is kept on one line and its type shrinks, down to 62% of its size, until it fits its box (a rupee amount of ₹100 crore or more
 * is written in crore first: lib/format longRupees). */
/** The smallest the type may shrink to, as a share of its natural size. */
const FIT_MIN = 0.62;

/** Shrink `el`'s type until its text fits its box on one line. Returns true when it had to shrink by more than 15%, which a row
 * of figures reads as "this one does not fit here". Safe to call again (it starts from the natural size each time). */
function fitFigure(el: HTMLElement): boolean {
  el.style.fontSize = "";
  const box = el.clientWidth;
  if (!box) return false;
  const natural = parseFloat(getComputedStyle(el).fontSize);
  if (!Number.isFinite(natural) || el.scrollWidth <= box + 0.5) return false;
  let size = natural;
  const floor = natural * FIT_MIN;
  for (let guard = 0; el.scrollWidth > box + 0.5 && size > floor && guard < 40; guard++) {
    size = Math.max(floor, size - 1);
    el.style.fontSize = `${size}px`;
  }
  return size < natural * 0.85;
}

/** Inside a labelled StatRow (a list for screen readers), each Stat is one of its items. */
const InList = createContext(false);

/** The text a node prints (strings and numbers in it, in order), to tell whether the figure rounds to zero. */
function textOf(node: ReactNode): string {
  return Children.toArray(node).map((c) => (typeof c === "string" || typeof c === "number" ? String(c) : "")).join("");
}

/** A change as a pill: ▲ up in green, ▼ down in red, the same pill everywhere. The colour shows the direction only, never good or
 * bad news (item 39, owner 30 Oct: the grey ▲/▼ pills on Market today's FII/DII and volatility tables beside green and red ones read as
 * broken, so there is no grey "neutral" pill any more). Screen readers hear "up" or "down". `value` decides the direction, except that a change whose printed
 * figure rounds to nothing ("0.00%") is flat: no arrow, and screen readers hear "Unchanged", not "Up 0.00%" (R11P-010). */
export function Delta({ value, children, badRise = false }: { value: number | null | undefined; children: ReactNode;
  /** a count whose rise is no good news (stocks that fell, 52-week lows, down 4% or more): coloured by meaning, a rise red and a fall green,
   *  the arrow still the figure's direction (LIVE10A-024; never the grey pill, which item 39 retired) */
  badRise?: boolean }) {
  if (value == null || !Number.isFinite(value)) return null;
  const dir = changeDir(value, textOf(children));
  const tone = badRise && dir !== "flat" ? (dir === "up" ? "down" : "up") : dir;
  return (
    <span className={`k-delta ${tone}`}>
      {dir !== "flat" && <span aria-hidden="true">{dir === "up" ? "▲" : "▼"}</span>}
      {/* a figure that carries its own sign ("+0.63%") says the direction already: no "Up" before it as well (LIVE3-016) */}
      {!(dir !== "flat" && /^\s*[+\u2212-]/.test(textOf(children))) && <span className="sr-only">{dir === "up" ? "Up " : dir === "down" ? "Down " : "Unchanged "}</span>}
      {children}
    </span>
  );
}

/** One figure: a small label, a big number (the page's sans font, never mono) and a note under it. `tone` colours the
 * number up or down; `delta` puts a Delta pill in the note line. In a labelled StatRow it is a list item by itself
 * (`item` is the old way to say so). */
export function Stat({ label, value, note, delta, tone, item, testId }: { label: ReactNode; value: ReactNode; note?: ReactNode; delta?: ReactNode; tone?: "up" | "down"; item?: boolean; testId?: string }) {
  const listed = useContext(InList) || item;
  const text = typeof value === "string" ? minusNode(value) : typeof value === "number" ? minusNode(String(value)) : null;
  const short = text ? longRupees(text) : null;             // ₹100 crore and more in crore, the whole figure kept (LIVE1B-019)
  const one = text != null && isOneWord(short ?? text);     // a one-word figure is fitted to its box, never broken in its digits
  const v = useRef<HTMLSpanElement>(null);
  useLayoutEffect(() => {
    const el = v.current;
    if (!el || !one) return;
    fitFigure(el);
    const ro = new ResizeObserver(() => { fitFigure(el); });
    ro.observe(el);
    return () => ro.disconnect();
  }, [one, text]);
  return (
    <div className="k-stat" role={listed ? "listitem" : undefined} data-testid={testId}>
      <span className="k-stat-k">{label}<ReportFigure label={textOf(label)} value={text ?? textOf(value)} /></span>
      <span ref={v} className={`k-stat-v${tone ? ` k-${tone}` : ""}${one ? " one" : ""}`} title={short ? text ?? undefined : undefined}>
        {short ? <><span aria-hidden="true">{short}</span><span className="sr-only">{text}</span></> : minusNode(value)}
      </span>
      {(delta || note) && <span className="k-stat-d">{delta}{delta && note ? " " : ""}{note}</span>}
    </div>
  );
}

/** VR5-006: on a phone the figures of a row were one under another, each with the right half of its line empty (Invest's market breadth,
 * Holdings' totals). When they would be one per row, they go two across (`.duo`) if every figure still fits its half on one line; a
 * figure that would wrap ("₹1,06,50,136" in a half) keeps the row as it was. A last one alone takes the whole line (CSS). */
function useDuo(ref: { current: HTMLDivElement | null }) {
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    let width = -1;
    const fix = () => {
      el.classList.remove("duo", "tight");
      if (window.innerWidth > 640 || el.children.length < 2) return;
      const cols = getComputedStyle(el).gridTemplateColumns.split(" ").filter(Boolean).length;
      if (cols !== 1) return;
      el.classList.add("duo");
      // a one-word figure does not wrap, it shrinks: one that had to shrink a good deal counts as not fitting here
      const wrapping = () => Array.from(el.querySelectorAll<HTMLElement>(".k-stat-v")).some((v) => (v.classList.contains("one") ? fitFigure(v) : v.getBoundingClientRect().height > parseFloat(getComputedStyle(v).lineHeight) * 1.5));
      // VR6-023: "₹1,06,50,136" did not fit half a line at 28px and kept the three totals one under another: a size down (22px) is tried first
      let wraps = wrapping();
      if (wraps) { el.classList.add("tight"); wraps = wrapping(); }
      // labels of different heights in one row (one wrapping to three lines beside one of a line) are the uneven row the owner dislikes
      const rows = new Map<number, number[]>();
      el.querySelectorAll<HTMLElement>(".k-stat-k").forEach((k) => {
        const top = Math.round(k.parentElement!.getBoundingClientRect().top);
        rows.set(top, [...(rows.get(top) ?? []), Math.round(k.getBoundingClientRect().height)]);
      });
      const uneven = Array.from(rows.values()).some((hs) => Math.max(...hs) - Math.min(...hs) > 3);
      if (wraps || uneven) {
        el.classList.remove("duo", "tight");
        el.querySelectorAll<HTMLElement>(".k-stat-v.one").forEach((v) => { fitFigure(v); });      // back to the one-per-row size
      }
    };
    const ro = new ResizeObserver(() => { const w = el.clientWidth; if (w !== width) { width = w; fix(); } });
    const mo = new MutationObserver(fix);
    ro.observe(el);
    mo.observe(el, { childList: true, subtree: true, characterData: true });
    fix();
    return () => { ro.disconnect(); mo.disconnect(); };
  }, [ref]);
}

/** Stats side by side; they wrap to the width (about three across on a desktop card, one on a phone). */
export function StatRow({ children, label }: { children: ReactNode; label?: string }) {
  const ref = useNoOrphan<HTMLDivElement>(false, true);      // 4 + 1 and 5 + 1 become 3 + 2 and 3 + 3 (UI-FIX-1, R9), and a line of two fills its row
  useDuo(ref);
  return <div className="k-stats" ref={ref} role={label ? "list" : undefined} aria-label={label}><InList.Provider value={!!label}>{children}</InList.Provider></div>;
}
